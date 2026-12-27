#!/usr/bin/env python3
import os
import json
import sys
import subprocess
import hmac
import hashlib
import time
import shutil
import shlex
import tempfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
import pwd

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

DEPLOY_CONFIG_FILE = "/etc/wo/mme-deploy.json"
ISOLATE_STATE_FILE = "/etc/wo/mme-isolate.json"
LOG_DIR = "/var/log/womme"
# Webhook đi qua nginx (https://domain/mme-webhook) nên daemon chỉ cần nghe trong máy.
# Cần mở thẳng cổng ra ngoài: đặt MME_WEBHOOK_HOST=0.0.0.0 trong womme-daemon.service.
WEBHOOK_HOST = os.environ.get("MME_WEBHOOK_HOST", "127.0.0.1")
MAX_WEBHOOK_BYTES = 25 * 1024 * 1024  # GitHub giới hạn payload 25MB
os.makedirs(LOG_DIR, exist_ok=True)

def log_message(domain, message):
    log_file = os.path.join(LOG_DIR, f"{domain}.log")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}\n"
    print(line.strip())
    with open(log_file, "a") as f:
        f.write(line)

def run_cmd(cmd, cwd=None):
    if cwd is None:
        cwd = '/'
    try:
        result = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return result.returncode == 0, result.stdout
    except Exception as e:
        return False, str(e)

def load_config():
    if not os.path.exists(DEPLOY_CONFIG_FILE):
        return {}
    with open(DEPLOY_CONFIG_FILE, 'r') as f:
        return json.load(f)

def get_site_owner(domain):
    """(chủ code, nhóm, user chạy PHP). Site đã 'mme site isolate' có user riêng."""
    info = {}
    if os.path.exists(ISOLATE_STATE_FILE):
        with open(ISOLATE_STATE_FILE) as f:
            info = json.load(f).get(domain, {})
    user = info.get("user")
    if user:
        return ("root" if info.get("locked") else user), user, user
    try:
        owner = pwd.getpwuid(os.stat(f"/var/www/{domain}").st_uid)[0]
    except (OSError, KeyError):
        owner = "www-data"
    # /var/www/<domain> thuộc root là để bảo vệ conf/, không phải chủ của code
    if owner == "root":
        owner = "www-data"
    return owner, "www-data", owner

def process_deploy(domain, config, trigger_type="Thủ công (mme deploy pull)"):
    log_message(domain, f"=== BẮT ĐẦU DEPLOY [{trigger_type}] ===")
    
    lock_file = f"/tmp/womme_deploy_{domain}.lock"
    import fcntl
    lock_fd = None
    try:
        lock_fd = open(lock_file, 'w')
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, OSError, IOError):
            log_message(domain, "LỖI: Tiến trình deploy khác đang chạy (Lock file is locked).")
            return False
    except Exception as e:
        log_message(domain, f"Không thể tạo deploy lock: {e}")
        return False

    try:
        repo = config.get("repo")
        branch = config.get("branch", "")
        target_path = config.get("path", "").strip("/")
        build_cmd = config.get("build", "")
        shared_files = config.get("shared_files", [])
        shared_dirs = config.get("shared_dirs", [])
        health_check = config.get("health_check", "")
        keep_releases = int(config.get("keep_releases", 5))

        if target_path in ["", ".", "htdocs"]:
            releases_dir = f"/var/www/{domain}/mme-releases/htdocs"
            symlink_target = f"/var/www/{domain}/htdocs"
            shared_base = f"/var/www/{domain}/mme-shared/htdocs"
        else:
            target_name = os.path.basename(target_path)
            if not target_name:
                log_message(domain, "LỖI: Đường dẫn path không hợp lệ.")
                return False
            releases_dir = f"/var/www/{domain}/mme-releases/{target_name}"
            symlink_target = f"/var/www/{domain}/htdocs/{target_path}"
            shared_base = f"/var/www/{domain}/mme-shared/{target_name}"

        current_release = None
        if os.path.islink(symlink_target):
            current_release = os.path.realpath(symlink_target)
        elif os.path.exists(symlink_target):
            current_release = symlink_target

        os.makedirs(releases_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        new_release_dir = f"{releases_dir}/{timestamp}"

        # 1. Clone Code
        os.environ["GIT_SSH_COMMAND"] = "ssh -o StrictHostKeyChecking=no -i /root/.ssh/id_ed25519"
        if branch:
            log_message(domain, f"Đang clone từ {repo} (branch: {branch}) vào {new_release_dir}...")
            clone_cmd = f"git clone --depth 1 --branch {branch} {repo} {new_release_dir}"
        else:
            log_message(domain, f"Đang clone từ {repo} (default branch) vào {new_release_dir}...")
            clone_cmd = f"git clone --depth 1 {repo} {new_release_dir}"
            
        success, out = run_cmd(clone_cmd)
        if not success:
            log_message(domain, f"LỖI Clone: {out}")
            return False
            
        # Lưu thông tin commit hiện tại để hiển thị cho lệnh mme deploy list
        run_cmd("git log -1 --format='%cd (%cr) - %s' --date=format:'%Y-%m-%d %H:%M:%S' > .mme_commit", cwd=new_release_dir)
        run_cmd("git rev-parse HEAD > .mme_hash", cwd=new_release_dir)
        with open(f"{new_release_dir}/.mme_trigger", "w") as tf:
            tf.write(trigger_type)
        
        run_cmd(f"rm -rf {new_release_dir}/.git")

        owner, group, php_user = get_site_owner(domain)

        # 2. Build — chạy bằng USER CỦA SITE, không phải root.
        # Lệnh build (npm/composer/make...) thực thi script nằm trong repo; chạy bằng root
        # thì một repo bị chiếm là chiếm luôn root cả VPS. Tạm cho php_user sở hữu để build
        # được, quyền cuối cùng sẽ được set lại ở bước chown bên dưới.
        if build_cmd:
            log_message(domain, f"Đang chạy lệnh Build (user: {php_user}): {build_cmd}")
            run_cmd(f"chown -R {shlex.quote(php_user)}:{shlex.quote(group)} {shlex.quote(new_release_dir)}")
            # HOME riêng, tạm: runuser giữ HOME=/root nên npm/composer sẽ lỗi quyền ghi cache.
            build_home = tempfile.mkdtemp(prefix="mme-build-")
            try:
                shutil.chown(build_home, php_user)
                build_wrapped = (
                    f"runuser -u {shlex.quote(php_user)} -- env -i HOME={shlex.quote(build_home)} "
                    f"PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 "
                    f"/bin/bash -lc {shlex.quote(build_cmd)}"
                )
                success, out = run_cmd(build_wrapped, cwd=new_release_dir)
            finally:
                shutil.rmtree(build_home, ignore_errors=True)
            if not success:
                log_message(domain, f"LỖI Build: {out}")
                return False
            log_message(domain, f"Build output: {out}")

        # 3. Setup Shared Storage
        if shared_files or shared_dirs:
            log_message(domain, "Đang thiết lập Shared Storage...")
            os.makedirs(shared_base, exist_ok=True)
            
            for item in shared_dirs + shared_files:
                shared_target = os.path.join(shared_base, item)
                release_path = os.path.join(new_release_dir, item)
                
                if current_release and not os.path.exists(shared_target):
                    old_path = os.path.join(current_release, item)
                    if os.path.exists(old_path):
                        log_message(domain, f"Copy dữ liệu lần đầu: {item} -> mme-shared")
                        os.makedirs(os.path.dirname(shared_target), exist_ok=True)
                        if os.path.isdir(old_path):
                            shutil.copytree(old_path, shared_target)
                        else:
                            shutil.copy2(old_path, shared_target)
                            
                if os.path.exists(release_path) or os.path.islink(release_path):
                    if os.path.isdir(release_path) and not os.path.islink(release_path):
                        shutil.rmtree(release_path)
                    else:
                        os.remove(release_path)
                        
                os.makedirs(os.path.dirname(release_path), exist_ok=True)
                os.makedirs(os.path.dirname(shared_target), exist_ok=True)
                
                if not os.path.exists(shared_target):
                    if item in shared_dirs:
                        os.makedirs(shared_target, exist_ok=True)
                    else:
                        open(shared_target, 'a').close()
                        
                os.symlink(shared_target, release_path)
                log_message(domain, f"Đã symlink: {item} -> mme-shared")
                
        # 4. Phân quyền
        log_message(domain, f"Đang phân quyền cho user {owner}:{group}...")
        run_cmd(f"chown -R {owner}:{group} {new_release_dir}")
        if shared_files or shared_dirs:
            run_cmd(f"chown -R {php_user}:{group} {shared_base}")
            for d in shared_dirs:
                run_cmd(f"chmod -R 775 {os.path.join(shared_base, d)}")
            for f in shared_files:
                run_cmd(f"chmod 664 {os.path.join(shared_base, f)}")
                
        # 5. Preflight check
        if not os.path.exists(new_release_dir):
            log_message(domain, "LỖI PREFLIGHT: Thư mục release không tồn tại.")
            return False
            
        # KHÓA BẢO VỆ NGUY HIỂM: Nếu symlink_target là htdocs nhưng repo là Theme/Plugin -> TỪ CHỐI DEPLOY
        if symlink_target == f"/var/www/{domain}/htdocs":
            has_wp_core = os.path.exists(f"{new_release_dir}/wp-settings.php") or os.path.exists(f"{new_release_dir}/wp-admin") or os.path.exists(f"{new_release_dir}/wp-includes")
            is_theme_or_plugin = False
            if not has_wp_core:
                if os.path.exists(f"{new_release_dir}/style.css") or os.path.exists(f"{new_release_dir}/functions.php"):
                    is_theme_or_plugin = True
                else:
                    # Kiểm tra xem có file plugin chính không
                    for f in os.listdir(new_release_dir):
                        if f.endswith(".php"):
                            try:
                                with open(os.path.join(new_release_dir, f), "r", errors="ignore") as pf:
                                    if "Plugin Name:" in pf.read(1024):
                                        is_theme_or_plugin = True
                                        break
                            except:
                                pass
            if is_theme_or_plugin:
                log_message(domain, "❌ LỖI BẢO VỆ AN TOÀN: Repo này là WordPress Theme/Plugin (không có WordPress Core). Hệ thống TỪ CHỐI đè vào thư mục htdocs gốc để tránh làm mất WordPress!")
                log_message(domain, "👉 Vui lòng cấu hình lại path dạng: wp-content/themes/<tên-theme> bằng lệnh 'mme deploy add'.")
                run_cmd(f"rm -rf {new_release_dir}")
                return False
            
        # 6. Atomic Switch htdocs
        log_message(domain, "Đang chuyển đổi Symlink (Atomic Switch)...")
        if os.path.exists(symlink_target) and not os.path.islink(symlink_target):
            backup_name = f"{releases_dir}/original_backup_{timestamp}"
            shutil.move(symlink_target, backup_name)
            log_message(domain, f"Đã backup thư mục thật sang {backup_name}")
            
        tmp_symlink = f"{symlink_target}_tmp"
        run_cmd(f"ln -sfn {new_release_dir} {tmp_symlink}")
        run_cmd(f"chown -h {owner}:{group} {tmp_symlink}")
        success, out = run_cmd(f"mv -Tf {tmp_symlink} {symlink_target}")
        if not success:
            log_message(domain, f"LỖI ATOMIC SWITCH: {out}")
            return False

        # Reload PHP-FPM NGAY sau khi đổi symlink: worker cũ còn giữ realpath cache/OPcache trỏ vào
        # release cũ (có thể đã bị xóa) -> request trong khoảng này lẫn code cũ/mới và trả 500.
        # Reload trước health check để health check kiểm tra đúng bản mới.
        run_cmd("wo clean --all")
        run_cmd("systemctl reload 'php*-fpm.service' 2>/dev/null || true")

        # 7. Post-switch Health Check
        if health_check:
            log_message(domain, f"Đang kiểm tra Health Check: {health_check}")
            curl_cmd = f"curl -s -o /dev/null -w '%{{http_code}}' https://{domain}{health_check} --insecure -m 10"
            success, out = run_cmd(curl_cmd)
            http_code = out.strip()
            if not success or http_code not in ['200', '201', '301', '302']:
                log_message(domain, f"LỖI HEALTH CHECK (Mã: {http_code}). Đang Rollback...")
                if current_release:
                    run_cmd(f"ln -sfn {current_release} {tmp_symlink}")
                    run_cmd(f"chown -h {owner}:{group} {tmp_symlink}")
                    run_cmd(f"mv -Tf {tmp_symlink} {symlink_target}")
                    run_cmd("wo clean --all")
                    run_cmd("systemctl reload 'php*-fpm.service' 2>/dev/null || true")
                    log_message(domain, f"Đã Rollback về bản {current_release}")
                return False
            else:
                log_message(domain, f"Health Check OK (Mã: {http_code})")
                
        # 8. (Cache WordOps & PHP-FPM đã được reload ngay sau Atomic Switch ở bước 6)

        # 9. Cleanup Releases
        log_message(domain, f"Đang dọn dẹp các release cũ (Giữ lại {keep_releases} bản)...")
        success, releases_out = run_cmd(f"ls -1dt {releases_dir}/*")
        if success:
            releases = [r for r in releases_out.strip().split('\n') if r and 'original_backup' not in r]
            if len(releases) > keep_releases:
                for old_release in releases[keep_releases:]:
                    if old_release and os.path.exists(old_release):
                        run_cmd(f"rm -rf {old_release}")
                        log_message(domain, f"Đã xóa release cũ: {old_release}")

        log_message(domain, "=== DEPLOY THÀNH CÔNG ===")
        return True

    except Exception as e:
        log_message(domain, f"LỖI HỆ THỐNG TRONG QUÁ TRÌNH DEPLOY: {str(e)}")
        import traceback
        log_message(domain, traceback.format_exc())
        return False
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            lock_fd.close()
            if os.path.exists(lock_file):
                os.remove(lock_file)
        except:
            pass

# ---------------------------------------------------------
# HTTP SERVER CHO WEBHOOK
# ---------------------------------------------------------
def check_signature(secret, headers, body):
    """Trả về lý do từ chối, hoặc None nếu chữ ký đúng. Thiếu chữ ký cũng là từ chối."""
    github_signature = headers.get('X-Hub-Signature-256')
    if github_signature:
        expected = "sha256=" + hmac.new(secret.encode(), msg=body, digestmod=hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected.encode(), github_signature.strip().encode('utf-8', 'replace')):
            return None
        return "sai chữ ký GitHub"
    gitlab_token = headers.get('X-Gitlab-Token')
    if gitlab_token:
        if hmac.compare_digest(secret.encode(), gitlab_token.strip().encode('utf-8', 'replace')):
            return None
        return "sai token GitLab"
    return "thiếu chữ ký"

class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"MMe Webhook is running. Please send POST requests from Github/Gitlab.")
        
    def do_POST(self):
        if not (self.path.startswith("/mme-webhook") or self.path.startswith("/hooks/")):
            self.send_response(404)
            self.end_headers()
            return

        domain = self.headers.get("X-MMe-Domain")
        if self.path.startswith("/hooks/"):
            domain = self.path.split("/hooks/")[-1].strip("/")
            
        try:
            content_length = int(self.headers.get('Content-Length', 0))
        except ValueError:
            content_length = -1
        if not 0 <= content_length <= MAX_WEBHOOK_BYTES:
            self.send_response(413 if content_length > 0 else 400)
            self.end_headers()
            return
        post_data = self.rfile.read(content_length)
        
        try:
            payload_str = post_data.decode('utf-8')
            try:
                payload = json.loads(payload_str)
            except json.JSONDecodeError:
                from urllib.parse import parse_qs
                parsed = parse_qs(payload_str)
                if 'payload' in parsed:
                    payload = json.loads(parsed['payload'][0])
                else:
                    payload = {}
        except:
            payload = {}

        if not isinstance(payload, dict):
            payload = {}
        repository = payload.get('repository')
        if not isinstance(repository, dict):
            repository = {}
        # GitLab dùng git_ssh_url / git_http_url / homepage
        repo_urls = [repository.get(k) for k in
                     ('ssh_url', 'html_url', 'clone_url', 'git_ssh_url', 'git_http_url', 'homepage')]
        repo_urls = [u for u in repo_urls if isinstance(u, str) and u]
        
        def get_repo_key(url):
            if not url: return ""
            url = url.strip().lower()
            url = url.replace("https://github.com/", "").replace("https://gitlab.com/", "")
            url = url.replace("git@github.com:", "").replace("git@gitlab.com:", "")
            url = url.rstrip("/")
            if url.endswith(".git"):
                url = url[:-4]
            return url.strip()

        webhook_repo_keys = sorted({get_repo_key(u) for u in repo_urls})
        
        all_configs = load_config()
        matched_targets = []
        
        # Quét chéo toàn bộ các domain trên VPS để tìm TẤT CẢ các site đăng ký repo này
        for dom, conf_data in all_configs.items():
            conf_list = [conf_data] if isinstance(conf_data, dict) else conf_data
            for conf in conf_list:
                conf_repo_key = get_repo_key(conf.get("repo", ""))
                if conf_repo_key and conf_repo_key in webhook_repo_keys:
                    matched_targets.append((dom, conf))
                    
        if not matched_targets:
            if post_data:
                log_message("system", f"⚠️ Đã nhận Webhook nhưng KHÔNG KHỚP repo nào! (Webhook repo: {webhook_repo_keys})")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Webhook received but no matching repository config found.")
            return

        # Xác thực trước khi làm bất cứ gì. BẮT BUỘC mỗi target phải có secret VÀ chữ ký
        # đúng thì mới deploy — không secret = từ chối (endpoint /mme-webhook là public).
        verified_targets = []
        for target_dom, target_conf in matched_targets:
            secret = target_conf.get("secret")
            if not secret:
                log_message(target_dom, f"LỖI: Từ chối Webhook — target chưa có secret. Bắt buộc tạo trước: mme deploy secret {target_dom}")
                continue
            reason = check_signature(secret, self.headers, post_data)
            if reason:
                log_message(target_dom, f"LỖI: Từ chối Webhook ({reason}). Kiểm tra ô Secret trên GitHub/GitLab: mme deploy secret {target_dom}")
                continue
            verified_targets.append((target_dom, target_conf))

        if not verified_targets:
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b"Invalid or missing webhook signature.")
            return

        # Báo OK ngay lập tức để Github không bị timeout
        self.send_response(200)
        self.end_headers()

        github_event = (self.headers.get('X-GitHub-Event') or self.headers.get('X-Github-Event') or '').lower()
        if github_event == 'ping':
            self.wfile.write(b"Pong! MMe Webhook ping successfully received.")
            log_message("system", f"🔔 Đã nhận Ping test Webhook thành công từ GitHub (Repo: {webhook_repo_keys})")
            return

        self.wfile.write(b"Webhook received. Deploying in background...")

        import threading
        for target_dom, target_conf in verified_targets:
            # Branch check
            push_branch = ''
            try:
                ref = payload.get('ref', '')
                push_branch = ref.split('/')[-1] if ref else ''
                target_branch = target_conf.get("branch", "")
                if target_branch and push_branch and push_branch != target_branch:
                    log_message(target_dom, f"Bỏ qua deploy branch {push_branch} (Yêu cầu: {target_branch})")
                    continue
            except:
                pass

            log_message(target_dom, f"⚡ Đã nhận Webhook thành công từ Github/Gitlab (Branch: {push_branch})")
            t = threading.Thread(target=process_deploy, args=(target_dom, target_conf, "Tự động (Webhook)"))
            t.daemon = True
            t.start()

def run_server(port=8989):
    server_address = (WEBHOOK_HOST, port)
    httpd = ThreadedHTTPServer(server_address, WebhookHandler)
    print(f"Bắt đầu WOMME Webhook Daemon tại {WEBHOOK_HOST}:{port}...")
    httpd.serve_forever()

def process_rollback(domain, config):
    log_message(domain, "=== BẮT ĐẦU ROLLBACK ===")
    target_path = config.get("path", "").strip("/")
    if target_path in ["", ".", "/htdocs", "htdocs"]:
        base_dir = f"/var/www/{domain}"
        releases_dir = f"{base_dir}/mme-releases/htdocs"
        symlink_target = f"{base_dir}/htdocs"
    else:
        target_name = os.path.basename(target_path)
        releases_dir = f"/var/www/{domain}/mme-releases/{target_name}"
        symlink_target = f"/var/www/{domain}/htdocs/{target_path}"

    if not os.path.exists(releases_dir):
        log_message(domain, "Không tìm thấy thư mục releases.")
        return False
        
    success, releases_out = run_cmd(f"ls -1dt {releases_dir}/*")
    releases = [r for r in releases_out.strip().split('\n') if r and os.path.isdir(r)]
    
    if len(releases) < 2:
        log_message(domain, "Không đủ release để rollback (Cần ít nhất 2 bản ghi).")
        return False
        
    previous_release = releases[1]
    log_message(domain, f"Đang Rollback về bản: {previous_release}")
    
    run_cmd(f"ln -sfn {previous_release} {symlink_target}")
    
    owner, group, _ = get_site_owner(domain)
    run_cmd(f"chown -h {owner}:{group} {symlink_target}")
    run_cmd("wo clean --all")
    run_cmd("systemctl reload 'php*-fpm.service' 2>/dev/null || true")
    
    broken_release = releases[0]
    run_cmd(f"rm -rf {broken_release}")
    log_message(domain, f"Đã xóa bản release lỗi: {broken_release}")
    
    log_message(domain, "=== ROLLBACK THÀNH CÔNG ===")
    return True

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--run":
        domain = sys.argv[2]
        config_data = load_config().get(domain)
        if config_data:
            conf_list = [config_data] if isinstance(config_data, dict) else config_data
            for conf in conf_list:
                process_deploy(domain, conf)
        else:
            print(f"Không tìm thấy cấu hình cho domain {domain}")
    elif len(sys.argv) > 1 and sys.argv[1] == "--rollback":
        domain = sys.argv[2]
        config_data = load_config().get(domain)
        if config_data:
            conf_list = [config_data] if isinstance(config_data, dict) else config_data
            for conf in conf_list:
                process_rollback(domain, conf)
        else:
            print(f"Không tìm thấy cấu hình cho domain {domain}")
    else:
        run_server()
