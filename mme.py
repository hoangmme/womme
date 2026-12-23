#!/usr/bin/env python3
import time
import os
import json
import subprocess
import argparse
import sys
import pwd
import grp
import re
import secrets
import shutil
from datetime import datetime

DEPLOY_CONFIG_FILE = "/etc/wo/mme-deploy.json"
MME_VERSION = "1.3.3"

MAINTENANCE_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Website Đang Bảo Trì</title>
    <!-- Thư viện Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <!-- Google Fonts: Inter -->
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <!-- FontAwesome cho các biểu tượng -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    
    <style>
        body {
            font-family: 'Inter', sans-serif;
        }
        
        /* Hiệu ứng trôi nổi cho các khối màu nền */
        @keyframes float {
            0% { transform: translateY(0px) scale(1); }
            33% { transform: translateY(-30px) scale(1.1); }
            66% { transform: translateY(15px) scale(0.9); }
            100% { transform: translateY(0px) scale(1); }
        }
        
        .blob {
            animation: float 8s ease-in-out infinite;
        }
        
        .blob-delayed {
            animation: float 10s ease-in-out infinite;
            animation-delay: 2s;
        }

        /* Hiệu ứng xoay cho icon bánh răng */
        @keyframes spin-slow {
            from { transform: rotate(0deg); }
            to { transform: rotate(360deg); }
        }
        .animate-spin-slow {
            animation: spin-slow 8s linear infinite;
        }

        @keyframes progress-stripes {
            from { background-position: 1rem 0; }
            to { background-position: 0 0; }
        }
        .animate-progress {
            background-image: linear-gradient(45deg, rgba(255, 255, 255, 0.15) 25%, transparent 25%, transparent 50%, rgba(255, 255, 255, 0.15) 50%, rgba(255, 255, 255, 0.15) 75%, transparent 75%, transparent);
            background-size: 1rem 1rem;
            animation: progress-stripes 1s linear infinite;
        }
    </style>
</head>

<body class="bg-gray-50 min-h-screen flex items-center justify-center p-4 relative overflow-hidden selection:bg-indigo-500 selection:text-white">

    <!-- Background Decoration (Các đốm màu mờ phía sau) -->
    <div class="absolute top-[-10%] left-[-10%] w-96 h-96 bg-indigo-300 rounded-full mix-blend-multiply filter blur-3xl opacity-50 blob"></div>
    <div class="absolute top-[20%] right-[-10%] w-96 h-96 bg-purple-300 rounded-full mix-blend-multiply filter blur-3xl opacity-50 blob-delayed"></div>
    <div class="absolute bottom-[-10%] left-[20%] w-96 h-96 bg-pink-300 rounded-full mix-blend-multiply filter blur-3xl opacity-50 blob"></div>

    <div class="relative z-10 w-full max-w-3xl bg-white/70 backdrop-blur-xl border border-white/40 shadow-2xl rounded-3xl p-8 md:p-12 text-center">
        
        <!-- Logo -->
        <div class="mb-8">
            <div class="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-indigo-600 text-white shadow-lg mb-4">
                <i class="fa-solid fa-layer-group text-2xl"></i>
            </div>
        </div>

        <!-- Biểu tượng Bảo trì -->
        <div class="relative flex justify-center items-center mb-6 text-indigo-500">
            <i class="fa-solid fa-gear text-5xl animate-spin-slow absolute opacity-20"></i>
            <i class="fa-solid fa-wrench text-3xl z-10 drop-shadow-md"></i>
        </div>

        <!-- Tiêu đề chính -->
        <h1 class="text-3xl md:text-5xl font-bold text-gray-800 mb-4 tracking-tight">
            Chúng tôi đang nâng cấp!
        </h1>
        
        <!-- Mô tả -->
        <p class="text-base md:text-lg text-gray-600 mb-8 max-w-xl mx-auto leading-relaxed">
            Hệ thống đang được bảo trì để cập nhật các tính năng mới và cải thiện trải nghiệm của bạn. Chúng tôi sẽ quay lại trong thời gian sớm nhất. Xin lỗi vì sự bất tiện này!
        </p>

        <!-- Hiệu ứng trạng thái & Thanh tiến trình giả lập -->
        <div class="mt-6 pt-8 border-t border-gray-200/50 w-full max-w-md mx-auto">
            <div class="flex items-center justify-center space-x-2 mb-4">
                <span class="relative flex h-3 w-3">
                  <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75"></span>
                  <span class="relative inline-flex rounded-full h-3 w-3 bg-amber-500"></span>
                </span>
                <span class="text-sm font-semibold text-amber-600 uppercase tracking-widest">Đang xử lý nâng cấp...</span>
            </div>
            
            <!-- Thanh Loading sọc chạy -->
            <div class="h-2 w-full bg-gray-200/80 rounded-full overflow-hidden shadow-inner">
                <div class="h-full bg-indigo-500 rounded-full animate-progress" style="width: 100%;"></div>
            </div>
        </div>

    </div>

</body>
</html>"""

def log_info(msg):
    print(f"\033[92m[INFO] {msg}\033[0m")

def log_error(msg):
    print(f"\033[91m[ERROR] {msg}\033[0m", file=sys.stderr)

def load_config():
    if not os.path.exists(DEPLOY_CONFIG_FILE):
        return {}
    try:
        with open(DEPLOY_CONFIG_FILE, 'r') as f:
            config = json.load(f)
            
        migrated = False
        for domain, val in config.items():
            if isinstance(val, dict):
                config[domain] = [val]
                migrated = True
                
        if migrated:
            save_config(config)
            
        return config
    except:
        return {}

def save_config(config):
    os.makedirs(os.path.dirname(DEPLOY_CONFIG_FILE), exist_ok=True)
    # Có secret webhook bên trong: chỉ root đọc được
    fd = os.open(DEPLOY_CONFIG_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(config, f, indent=4)

def repo_key(url):
    """git@github.com:a/b.git và https://github.com/a/b là cùng một repo."""
    url = (url or "").strip().lower().rstrip("/")
    for prefix in ("https://github.com/", "https://gitlab.com/", "git@github.com:", "git@gitlab.com:"):
        url = url.replace(prefix, "")
    return url[:-4] if url.endswith(".git") else url

def repo_entries(config, repo):
    """Mọi cấu hình deploy dùng repo này, trên mọi domain (một webhook deploy cho tất cả)."""
    key = repo_key(repo)
    return [(dom, c) for dom, confs in config.items()
            for c in ([confs] if isinstance(confs, dict) else confs) if key and repo_key(c.get("repo")) == key]

def webhook_secret_for(config, repo):
    """Secret cho cấu hình mới: dùng lại của repo nếu có. Repo cũ đang chạy webhook không secret
    thì trả về None, để không làm hỏng webhook đó (chuyển bằng 'mme deploy secret')."""
    entries = repo_entries(config, repo)
    for _, c in entries:
        if c.get("secret"):
            return c["secret"]
    return None if entries else secrets.token_hex(32)

def print_webhook_guide(domain, secret):
    print("2. Thêm Webhook URL sau vào phần:")
    print("   [Tên Repo của bạn] > Settings > Webhooks > Add webhook")
    print(f"   - Payload URL: https://{domain}/mme-webhook")
    print("   - Content type: application/json")
    if secret:
        print(f"   - Secret: {secret}")
        print("     (GitLab: dán vào ô Secret token). Webhook thiếu hoặc sai secret sẽ bị từ chối.")
    else:
        print(f"   - \033[93mWebhook của repo này chưa có secret. Nên chạy: mme deploy secret {domain}\033[0m")

def cmd_deploy_secret(args):
    config = load_config()
    if args.domain not in config:
        log_error(f"Domain {args.domain} chưa có cấu hình deploy.")
        sys.exit(1)
    changed = False
    done = set()
    for conf in list(config[args.domain]):
        key = repo_key(conf.get("repo"))
        if not key or key in done:
            continue
        done.add(key)
        entries = repo_entries(config, conf["repo"])
        secret = next((c["secret"] for _, c in entries if c.get("secret")), None)
        if args.new or not secret:
            secret = secrets.token_hex(32)
        for _, c in entries:
            if c.get("secret") != secret:
                c["secret"] = secret
                changed = True
        print(f"\nRepo:   {conf['repo']}")
        print(f"Domain: {', '.join(sorted({d for d, _ in entries}))}")
        print(f"Secret: \033[1;96m{secret}\033[0m")
    if changed:
        save_config(config)
        log_info("Đã lưu secret. Deploy tự động sẽ BỊ TỪ CHỐI cho tới khi bạn dán secret này vào webhook.")
    print("\nDán vào GitHub: [Repo] > Settings > Webhooks > Edit > Secret (GitLab: ô Secret token).")

def ensure_ssh_key(show_deploy_info=True):
    key_path = "/root/.ssh/id_ed25519"
    pub_key_path = f"{key_path}.pub"
    if not os.path.exists(key_path):
        log_info("Chưa có SSH Key. Đang tạo tự động SSH Key mới (Ed25519)...")
        subprocess.run(f'ssh-keygen -t ed25519 -f {key_path} -N "" -q', shell=True)
    
    if os.path.exists(pub_key_path):
        with open(pub_key_path, 'r') as f:
            pub_key = f.read().strip()
            if show_deploy_info:
                log_info("================================================================")
                log_info("Public Key của Server (Hãy copy và thêm vào GitHub Deploy Keys):")
                log_info(pub_key)
                log_info("================================================================")
            return pub_key
    return ""

# ==================== CÔ LẬP SITE (mỗi site một user Linux + pool PHP-FPM riêng) ====================
#
# Mặc định WordOps chạy mọi site bằng www-data: lọt vào một site là ghi/xóa được tất cả.
# Khi cô lập, PHP của site chạy bằng user riêng và chỉ ghi được trong thư mục của chính nó.
# /var/www/<domain> và conf/ luôn thuộc root: Nginx nạp conf/nginx/*.conf bằng quyền root.

ISOLATE_STATE_FILE = "/etc/wo/mme-isolate.json"
ISOLATE_LOCK_FILE = "/run/mme-isolate.lock"
NGINX_SITES_DIR = "/etc/nginx/sites-available"
NGINX_COMMON_DIR = "/etc/nginx/common"
NOT_A_SITE = {"html", "22222", "default"}
# Thư mục trong wp-content mà PHP vẫn phải ghi được khi site bị khóa (lockon)
WRITABLE_DIRS = ["uploads", "cache", "upgrade", "ewww", "wflogs", "ai1wm-backups", "wp-rocket-config"]
DISABLED_FUNCTIONS = "exec,passthru,shell_exec,system,proc_open,popen,pcntl_exec"

class IsolateError(Exception):
    pass

def load_isolate_state():
    if not os.path.exists(ISOLATE_STATE_FILE):
        return {}
    # Cố ý không nuốt lỗi JSON: coi file hỏng là "chưa cô lập" sẽ trả quyền về www-data
    with open(ISOLATE_STATE_FILE) as f:
        return json.load(f)

def save_isolate_state(state):
    os.makedirs(os.path.dirname(ISOLATE_STATE_FILE), exist_ok=True)
    tmp = f"{ISOLATE_STATE_FILE}.tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=4)
    os.replace(tmp, ISOLATE_STATE_FILE)

def isolated_site(domain):
    """Thông tin cô lập của site, None nếu site vẫn chạy bằng www-data."""
    info = load_isolate_state().get(domain)
    return info if info and info.get("user") else None

def site_owner(domain):
    """(chủ code, nhóm) đúng cho file của site."""
    info = isolated_site(domain)
    if not info:
        return "www-data", "www-data"
    return ("root" if info.get("locked") else info["user"]), info["user"]

def domain_of_path(path):
    parts = os.path.abspath(path).split("/")
    return parts[3] if len(parts) > 3 and parts[1:3] == ["var", "www"] else None

def fix_owner(domain, path):
    """Chown một đường dẫn về đúng chủ của site (thay cho www-data gán cứng)."""
    owner, group = site_owner(domain)
    subprocess.run(["chown", "-R", f"{owner}:{group}", path], check=False)

def fix_site_permissions(domain):
    """Đặt lại quyền cho toàn bộ site, kể cả các bản release và shared của mme deploy."""
    site_dir = f"/var/www/{domain}"
    info = isolated_site(domain)
    owner, group = site_owner(domain)
    writer = info["user"] if info else "www-data"

    trees = [f"{site_dir}/{d}" for d in ("htdocs", "mme-releases", "mme-shared")]
    trees = [os.path.realpath(t) if os.path.islink(t) else t for t in trees if os.path.exists(t)]
    trees = [t for t in dict.fromkeys(trees) if t.startswith(f"{site_dir}/")]
    for tree in trees:
        subprocess.run(["chown", "-R", f"{owner}:{group}", tree])
        subprocess.run(["find", tree, "-type", "d", "-exec", "chmod", "755", "{}", "+"])
        subprocess.run(["find", tree, "-type", "f", "-exec", "chmod", "644", "{}", "+"])
        # File chứa mật khẩu: site khác trên máy không được đọc
        subprocess.run(["find", tree, "-type", "f", "(", "-name", "wp-config.php", "-o", "-name", ".env", ")",
                        "-exec", "chmod", "640", "{}", "+"])

    if owner == "root":
        extra = info.get("writable", [])
        for item in [f"wp-content/{d}" for d in WRITABLE_DIRS] + extra:
            path = os.path.realpath(f"{site_dir}/htdocs/{item}")
            if os.path.exists(path) and path.startswith(f"{site_dir}/"):
                subprocess.run(["chown", "-R", f"{writer}:{group}", path])
        if os.path.isdir(f"{site_dir}/mme-shared"):
            subprocess.run(["chown", "-R", f"{writer}:{group}", f"{site_dir}/mme-shared"])

    wp_config = f"{site_dir}/wp-config.php"
    if os.path.isfile(wp_config) and not os.path.islink(wp_config):
        subprocess.run(["chown", f"{owner}:{group}", wp_config])
        subprocess.run(["chmod", "640", wp_config])

    subprocess.run(["chown", "root:root", site_dir])
    subprocess.run(["chmod", "755", site_dir])
    if os.path.isdir(f"{site_dir}/conf"):
        subprocess.run(["chown", "-R", "root:root", f"{site_dir}/conf"])

def isolate_username(domain):
    """web-<domain>, tối đa 32 ký tự. Thêm mã băm khi tên bị cắt hoặc có thể trùng (a-b.com / a.b.com)."""
    import hashlib
    slug = re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-")
    name = f"web-{slug}"
    if len(name) > 32 or "-" in domain:
        name = f"web-{slug[:19].strip('-')}-{hashlib.sha256(domain.encode()).hexdigest()[:8]}"
    return name

def fpm_pool_path(php, user):
    return f"/etc/php/{php}/fpm/pool.d/{user}.conf"

def find_fpm_pools(user):
    import glob
    return glob.glob(f"/etc/php/*/fpm/pool.d/{user}.conf")

def detect_site_php(conf_text):
    """(phiên bản PHP, user đang cô lập hoặc None) đọc từ các dòng include common/... của site."""
    m = re.search(r"include\s+common/(?:[a-z]+-)?php(\d)(\d+)\.conf;", conf_text)
    if m:
        return f"{m[1]}.{m[2]}", None
    known = {i["user"]: i["php"] for i in load_isolate_state().values() if i.get("user")}
    for name in re.findall(r"include\s+common/([a-z0-9_-]+)\.conf;", conf_text):
        for user in (name, name.partition("-")[2]):  # wpfc-<user>.conf hoặc <user>.conf
            pools = find_fpm_pools(user) if user else []
            if pools:
                return pools[0].split("/")[3], user
            if user in known:
                return known[user], user
    return None, None

def list_php_sites():
    """(các site PHP, các site có index.php nhưng không nhận ra cấu hình PHP)"""
    sites, unknown = [], []
    for name in sorted(os.listdir(NGINX_SITES_DIR)) if os.path.isdir(NGINX_SITES_DIR) else []:
        if name in NOT_A_SITE or not os.path.isdir(f"/var/www/{name}/htdocs"):
            continue
        with open(f"{NGINX_SITES_DIR}/{name}", errors="ignore") as f:
            if detect_site_php(f.read())[0]:
                sites.append(name)
            elif os.path.exists(f"/var/www/{name}/htdocs/index.php"):
                unknown.append(name)
    return sites, unknown

def render_fpm_pool(domain, info):
    user = info["user"]
    lines = [
        f"; Tạo bởi 'mme site isolate' cho {domain}. Sửa tay sẽ bị ghi đè.",
        f"[{user}]",
        f"user = {user}",
        f"group = {user}",
        f"listen = /var/run/php/{user}-fpm.sock",
        "listen.owner = www-data",
        "listen.group = www-data",
        "listen.mode = 0660",
        "pm = ondemand",
        f"pm.max_children = {info.get('children', 20)}",
        "pm.process_idle_timeout = 10s",
        "pm.max_requests = 500",
        "request_terminate_timeout = 300",
        "catch_workers_output = yes",
        f'php_admin_value[open_basedir] = "/var/www/{domain}/:/usr/share/php/:/tmp/:/dev/urandom:/dev/shm:/var/lib/php/sessions/"',
    ]
    if not info.get("allow_exec"):
        lines.append(f'php_admin_value[disable_functions] = "{DISABLED_FUNCTIONS}"')
    return "\n".join(lines) + "\n"

def render_nginx_includes(conf_text, php, user):
    """Đổi mọi include common/*-phpNN.conf sang bản riêng của user. Trả về (conf mới, {đường dẫn: nội dung})."""
    tag = "php" + php.replace(".", "")
    files = {}
    # Site đã cô lập: quy về tên gốc trước, để luôn dựng lại từ template WordOps mới nhất
    conf_text = re.sub(rf"(include\s+common/(?:[a-z]+-)?){re.escape(user)}\.conf;", rf"\g<1>{tag}.conf;", conf_text)

    def swap(m):
        with open(f"{NGINX_COMMON_DIR}/{m[2]}{tag}.conf") as f:
            body = f.read()
        files[f"{NGINX_COMMON_DIR}/{m[2]}{user}.conf"] = re.sub(
            rf"fastcgi_pass\s+{tag};", f"fastcgi_pass unix:/var/run/php/{user}-fpm.sock;", body)
        return f"{m[1]}{m[2]}{user}.conf;"

    conf_text = re.sub(rf"(include\s+common/)((?:[a-z]+-)?){tag}\.conf;", swap, conf_text)
    conf_text = re.sub(rf"fastcgi_pass\s+{tag};", f"fastcgi_pass unix:/var/run/php/{user}-fpm.sock;", conf_text)
    return conf_text, files

def reload_fpm(php):
    test = subprocess.run([f"/usr/sbin/php-fpm{php}", "-t"], capture_output=True, text=True)
    if test.returncode != 0:
        raise IsolateError(f"Cấu hình PHP-FPM {php} lỗi: {test.stderr.strip()}")
    if subprocess.run(["systemctl", "reload", f"php{php}-fpm"]).returncode != 0:
        raise IsolateError(f"Không reload được php{php}-fpm")

def nginx_workers():
    """PID các worker đang nhận request (bỏ qua worker đang tắt dần).
    Chỉ tính nginx của máy này: nginx trong container Docker cũng hiện trong ps nhưng không reload cùng."""
    try:
        with open("/run/nginx.pid") as f:
            master = f.read().strip()
    except OSError:
        return set()
    if not master:
        return set()
    res = subprocess.run(["ps", "--ppid", master, "-o", "pid=,args="], capture_output=True, text=True)
    return {line.split()[0] for line in res.stdout.splitlines()
            if "nginx: worker process" in line and "shutting down" not in line}

def reload_nginx():
    """Reload và chờ worker cũ ngừng hẳn: chúng vẫn gửi request vào pool PHP cũ một lúc sau khi reload."""
    old_workers = nginx_workers()
    test = subprocess.run(["nginx", "-t"], capture_output=True, text=True)
    if test.returncode != 0:
        raise IsolateError(f"Cấu hình Nginx lỗi: {test.stderr.strip()}")
    if subprocess.run(["systemctl", "reload", "nginx"]).returncode != 0:
        raise IsolateError("Không reload được nginx")
    for _ in range(100):
        if not old_workers & nginx_workers():
            break
        time.sleep(0.1)
    else:
        raise IsolateError("Nginx không nạp cấu hình mới sau 10 giây.")
    time.sleep(1)  # request đang dở trên worker cũ

def probe_site(domain):
    """Mã HTTP trang chủ, gọi thẳng vào máy này và bỏ qua cache. 0 nếu không kết nối được."""
    for scheme, port in (("https", 443), ("http", 80)):
        res = subprocess.run(
            ["curl", "-sk", "-o", "/dev/null", "-w", "%{http_code}", "-m", "30", "--resolve", f"{domain}:{port}:127.0.0.1",
             "-H", "Cookie: wordpress_no_cache=1", f"{scheme}://{domain}/?mme-check={time.time_ns()}"],
            capture_output=True, text=True)
        code = int(res.stdout.strip() or 0)
        if code:
            return code
    return 0

def write_if_changed(path, content):
    if os.path.exists(path):
        with open(path) as f:
            if f.read() == content:
                return False
    with open(path, "w") as f:
        f.write(content)
    return True

def remove_isolate_files(user):
    """Xóa pool và include do mme tạo cho user. Giữ lại user Linux để uid không bị cấp lại cho site khác."""
    import glob
    versions = set()
    for pool in find_fpm_pools(user):
        versions.add(pool.split("/")[3])
        os.remove(pool)
    for path in glob.glob(f"{NGINX_COMMON_DIR}/*.conf"):
        name = os.path.basename(path)[:-5]
        if name == user or re.fullmatch(rf"[a-z]+-{re.escape(user)}", name):
            os.remove(path)
    for php in versions:
        try:
            reload_fpm(php)
        except IsolateError as e:
            log_error(str(e))

def isolation_is_intact(domain, info):
    """Kiểm tra nhanh: WordOps có vừa ghi đè nginx/quyền của site không."""
    with open(f"{NGINX_SITES_DIR}/{domain}") as f:
        conf = f.read()
    php, user = detect_site_php(conf)
    if user != info["user"] or php != info.get("php"):
        return False
    if not os.path.exists(fpm_pool_path(php, user)):
        return False
    with open(fpm_pool_path(php, user)) as f:
        if f.read() != render_fpm_pool(domain, info):
            return False
    new_conf, files = render_nginx_includes(conf, php, user)
    if new_conf != conf:
        return False
    for path, body in files.items():
        if not os.path.exists(path):
            return False
        with open(path) as f:
            if f.read() != body:
                return False
    owner, group = site_owner(domain)
    expected = (pwd.getpwnam(owner).pw_uid, grp.getgrnam(group).gr_gid)
    for path in (f"/var/www/{domain}/htdocs", f"/var/www/{domain}/htdocs/wp-content", f"/var/www/{domain}/wp-config.php"):
        if os.path.exists(path):
            st = os.stat(path)
            if (st.st_uid, st.st_gid) != expected:
                return False
    return os.stat(f"/var/www/{domain}").st_uid == 0

def isolate_site(domain, **options):
    """Chuyển site sang user riêng. Tự trả về như cũ nếu site đang chạy mà sau khi chuyển lại lỗi 5xx."""
    conf_path = f"{NGINX_SITES_DIR}/{domain}"
    site_dir = f"/var/www/{domain}"
    if not os.path.isfile(conf_path) or not os.path.isdir(f"{site_dir}/htdocs"):
        raise IsolateError(f"{domain} không phải site của WordOps trên máy này.")
    with open(conf_path) as f:
        old_conf = f.read()
    php, current_user = detect_site_php(old_conf)
    if not php:
        raise IsolateError(f"{domain} không chạy PHP nên không cần cô lập.")

    state = load_isolate_state()
    old_info = state.get(domain)
    info = dict(old_info or {})
    info.pop("excluded", None)
    if not info.get("user"):
        info["user"] = current_user or isolate_username(domain)
        if current_user:
            # Site đã được cô lập bằng tay từ trước: nhận lại đúng trạng thái đang có
            info["locked"] = os.stat(f"{site_dir}/htdocs").st_uid == 0
    info.update({k: v for k, v in options.items() if v is not None})
    info["php"] = php
    user = info["user"]

    for other, data in state.items():
        if other != domain and data.get("user") == user:
            raise IsolateError(f"User {user} đang thuộc về {other}.")

    before = probe_site(domain)
    try:
        account = pwd.getpwnam(user)
        if account.pw_uid == 0 or user == "www-data":
            raise IsolateError(f"Không thể dùng user hệ thống {user}.")
    except KeyError:
        res = subprocess.run(["useradd", "--system", "--user-group", "--no-create-home", "--home-dir", site_dir,
                              "--shell", "/usr/sbin/nologin", user], capture_output=True, text=True)
        if res.returncode != 0:
            raise IsolateError(f"Không tạo được user {user}: {res.stderr.strip()}")

    try:
        # 1. Pool mới chạy trước, site vẫn đang dùng pool cũ
        stale = [p for p in find_fpm_pools(user) if p != fpm_pool_path(php, user)]
        for pool in stale:
            os.remove(pool)
        for version in {p.split("/")[3] for p in stale}:
            reload_fpm(version)
        if write_if_changed(fpm_pool_path(php, user), render_fpm_pool(domain, info)) or stale:
            reload_fpm(php)
        for _ in range(300):  # reload phải chờ request đang dở, máy bận có thể mất hơn 5 giây
            if os.path.exists(f"/var/run/php/{user}-fpm.sock"):
                break
            time.sleep(0.1)
        else:
            raise IsolateError(f"Pool PHP-FPM của {user} không khởi động.")

        # 2. Cả pool cũ lẫn mới cùng đọc được wp-config.php trong lúc chuyển, tránh lỗi 500 giữa chừng
        if not current_user:
            share_wp_config(domain, user)

        # 3. Trỏ Nginx sang pool mới rồi mới đổi chủ file
        new_conf, files = render_nginx_includes(old_conf, php, user)
        changed = [write_if_changed(path, body) for path, body in files.items()]
        if write_if_changed(conf_path, new_conf) or any(changed):
            reload_nginx()
        state[domain] = info
        save_isolate_state(state)
        fix_site_permissions(domain)
        if not current_user:
            # OPcache dùng chung giữa các pool: PHP 8.4 lỗi 500 khi pool khóa hàm (disable_functions)
            # chạy lại mã do pool cũ biên dịch. Nạp lại PHP để biên dịch lại từ đầu.
            reload_fpm(php)

        after = 0
        for _ in range(5):
            time.sleep(2)
            after = probe_site(domain)
            if 0 < after < 500 or before == 0 or before >= 500:
                break
        if after == 0 and before != 0 or after >= 500 and before < 500:
            raise IsolateError(f"Site trả mã {after} sau khi chuyển (trước đó {before}).")
    except (IsolateError, OSError) as e:
        if current_user:
            # Đã cô lập sẵn: giữ nguyên lớp bảo vệ, chỉ trả lại cấu hình cũ
            with open(conf_path, "w") as f:
                f.write(old_conf)
            state[domain] = old_info or info
            save_isolate_state(state)
            reload_nginx()
            raise IsolateError(str(e))
        release_site(domain, user, old_conf)
        state[domain] = {"excluded": True, "reason": str(e)}
        save_isolate_state(state)
        raise IsolateError(f"{e} Đã trả {domain} về www-data như cũ.")
    return info

def share_wp_config(domain, user):
    """Cho www-data và user riêng cùng đọc wp-config.php trong lúc chuyển pool."""
    for path in (f"/var/www/{domain}/wp-config.php", f"/var/www/{domain}/htdocs/wp-config.php"):
        if os.path.isfile(path) and not os.path.islink(path):
            subprocess.run(["chown", f"www-data:{user}", path])
            subprocess.run(["chmod", "640", path])

def release_site(domain, user, conf_text):
    """Trả site về www-data với cấu hình Nginx cho trước."""
    with open(f"{NGINX_SITES_DIR}/{domain}", "w") as f:
        f.write(conf_text)
    state = load_isolate_state()
    state.pop(domain, None)
    save_isolate_state(state)
    share_wp_config(domain, user)
    try:
        reload_nginx()
    finally:
        fix_site_permissions(domain)
    remove_isolate_files(user)

def forget_isolation(domain):
    """Dọn cấu hình cô lập của site đã bị xóa khỏi WordOps. Trả về tùy chọn cũ để dùng lại."""
    state = load_isolate_state()
    info = state.pop(domain, None)
    save_isolate_state(state)
    if info and info.get("user"):
        remove_isolate_files(info["user"])
    return info

def set_isolated_lock(domain, locked):
    """Ghi nhớ trạng thái khóa của site đã cô lập. Trả về False nếu site chưa cô lập."""
    state = load_isolate_state()
    if not state.get(domain, {}).get("user"):
        return False
    state[domain]["locked"] = locked
    save_isolate_state(state)
    return True

def isolate_like(source_info, domain):
    """Cô lập site mới (clone/rename) giống site nguồn. Lỗi thì báo, không làm hỏng lệnh chính."""
    if not source_info or not source_info.get("user") or not os.path.isfile(f"{NGINX_SITES_DIR}/{domain}"):
        return
    try:
        info = isolate_site(domain, **{k: source_info.get(k) for k in ("locked", "children", "allow_exec", "writable")})
        log_info(f"Đã cô lập {domain} bằng user riêng: {info['user']}")
        sync_isolated_cron(domain, info)
    except IsolateError as e:
        log_error(f"Chưa cô lập được {domain}: {e}")

CRON_SPOOL_DIR = "/var/spool/cron/crontabs"
CRON_SCHEDULE = r"\s*(?:@\w+|(?:\S+\s+){4}\S+)\s+"

def cron_files():
    """(đường dẫn, chủ crontab). Chủ là None với /etc/crontab và /etc/cron.d: user nằm ngay trong từng dòng."""
    files = [("/etc/crontab", None)]
    if os.path.isdir("/etc/cron.d"):
        files += [(f"/etc/cron.d/{n}", None) for n in sorted(os.listdir("/etc/cron.d")) if not n.startswith(".")]
    if os.path.isdir(CRON_SPOOL_DIR):
        files += [(f"{CRON_SPOOL_DIR}/{n}", n) for n in sorted(os.listdir(CRON_SPOOL_DIR)) if not n.startswith("tmp.")]
    return [(p, o) for p, o in files if os.path.isfile(p) and not os.path.islink(p)]

def read_cron(path, owner):
    # crontab -l bỏ phần đầu "DO NOT EDIT" do cron tự chèn; đọc thẳng file sẽ nhân đôi nó mỗi lần ghi
    if owner:
        res = subprocess.run(["crontab", "-u", owner, "-l"], capture_output=True, text=True, errors="surrogateescape")
        if res.returncode != 0:
            raise IsolateError(f"Không đọc được crontab của {owner}: {res.stderr.strip()}")
        return res.stdout
    with open(path, errors="surrogateescape") as f:
        return f.read()

def install_cron(path, owner, text, backup_dir):
    """Sao lưu rồi ghi file cron. Crontab của user phải ghi qua lệnh crontab để cron nạp lại."""
    if os.path.exists(path):
        os.makedirs(backup_dir, mode=0o700, exist_ok=True)
        backup = f"{backup_dir}/{path.strip('/').replace('/', '_')}"
        if not os.path.exists(backup):
            shutil.copy2(path, backup)
    if owner:
        if subprocess.run(["crontab", "-u", owner, "-"], input=text, text=True, errors="surrogateescape").returncode != 0:
            raise IsolateError(f"Không ghi được crontab của {owner}.")
        return
    with open(path, "w", errors="surrogateescape") as f:
        f.write(text)
    os.chmod(path, 0o644)

def hand_over_cron_outputs(line, old_user, new_user):
    """Cron đổi hẳn user thì file lock/log cũ cũng phải đổi chủ, nếu không shell báo Permission denied và bỏ lệnh."""
    old_uid = pwd.getpwnam(old_user).pw_uid
    account = pwd.getpwnam(new_user)
    for path in re.findall(r"(?:>>?\s*|flock\s+(?:-\S+\s+)*)(/(?:tmp|var/log)/[\w./-]+)", line):
        if os.path.isfile(path) and not os.path.islink(path) and os.stat(path).st_uid == old_uid:
            os.chown(path, account.pw_uid, account.pw_gid, follow_symlinks=False)

def switch_cron_user(domain, old_user, new_user):
    """Đổi old_user -> new_user trong các cron nhắc tới /var/www/<domain>. Trả về các dòng phải tự xem lại."""
    word = re.compile(rf"(?<![\w/.-]){re.escape(old_user)}(?![\w/.-])")
    site_ref = re.compile(r"/var/www/([^/\s'\";]+)")
    backup_dir = f"/root/backups/mme-cron-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    manual, moved, changed = [], [], 0

    for path, owner in cron_files():
        lines = read_cron(path, owner).splitlines()
        output, env, dirty = [], [], False
        for line in lines:
            if re.match(r"\s*[A-Za-z_]\w*\s*=", line):
                env.append(line)
            uses_user = owner == old_user or word.search(line)
            if line.lstrip().startswith("#") or not uses_user or domain not in site_ref.findall(line):
                output.append(line)
                continue
            if set(site_ref.findall(line)) != {domain} or "chown" in line:
                manual.append(f"{path}: {line.strip()}")
                output.append(line)
                continue
            schedule = re.match(CRON_SCHEDULE, line)
            if not schedule:
                output.append(line)
                continue
            head, command = schedule[0], line[schedule.end():]
            command = word.sub(new_user, command)
            if owner == old_user:
                # crontab riêng của old_user không đổi user được: chuyển sang /etc/cron.d
                moved.append(f"{head}{new_user} {command}")
                hand_over_cron_outputs(command, old_user, new_user)
            else:
                output.append(head + command)
                if owner is None and command.split()[0] == new_user:
                    hand_over_cron_outputs(command, old_user, new_user)
            changed += 1
            dirty = True
        if dirty:
            if owner == old_user:
                target = f"/etc/cron.d/mme-{new_user}"
                if os.path.exists(target):
                    with open(target, errors="surrogateescape") as f:
                        current = f.read().splitlines()
                else:
                    current = [f"# mme site isolate: chuyển từ crontab của {old_user} cho {domain}"] + env
                # Ghi nơi mới trước: hỏng giữa chừng thì cron chạy thừa chứ không mất
                install_cron(target, None, "\n".join(current + moved) + "\n", backup_dir)
                moved = []
            install_cron(path, owner, "\n".join(output) + "\n" if output else "", backup_dir)
    if changed:
        log_info(f"{domain}: đã đổi {changed} cron từ {old_user} sang {new_user} (bản cũ ở {backup_dir})")
    return manual

def cron_scripts_using(user):
    """Script được cron gọi có nhắc tới user: không tự sửa vì không chắc nó phục vụ site nào."""
    found = []
    for path, _ in cron_files():
        with open(path, errors="ignore") as f:
            text = "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith("#"))
        for script in re.findall(r"(?<![\w.-])(/(?:usr/local|root|opt|home)/[\w./-]+)", text):
            if script in found or not os.path.isfile(script) or os.path.getsize(script) > 1_000_000:
                continue
            with open(script, errors="ignore") as f:
                body = f.read()
            if body.startswith("#!") and script not in ("/usr/local/bin/mme", "/usr/local/bin/wp", "/usr/local/bin/wo") \
                    and re.search(rf"(?<![\w/.-]){re.escape(user)}(?![\w/.-])", body):
                found.append(script)
    return found

def sync_isolated_cron(domain, info, quiet=False):
    try:
        manual = switch_cron_user(domain, "www-data", info["user"])
    except (IsolateError, OSError) as e:
        log_error(f"{domain}: chưa sửa được cron: {e}")
        return
    if manual and not quiet:
        log_error(f"{domain}: các cron sau cần tự xem lại (site giờ chạy bằng {info['user']}):")
        for line in manual:
            print(f"    {line}")

def warn_cron_scripts():
    scripts = cron_scripts_using("www-data")
    if scripts:
        log_error(f"Script do cron gọi còn dùng www-data, cần tự xem lại: {', '.join(scripts)}")

def isolate_lock():
    """Tránh hẹn giờ tự động và lệnh gõ tay cùng sửa cấu hình một lúc."""
    import fcntl
    handle = open(ISOLATE_LOCK_FILE, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return handle

def cmd_site_isolate(args):
    if os.geteuid() != 0:
        log_error("Vui lòng chạy bằng quyền root.")
        sys.exit(1)
    lock = isolate_lock()
    if not lock:
        if not args.auto:
            log_error("Một tiến trình cô lập khác đang chạy, vui lòng thử lại sau.")
            sys.exit(1)
        return

    options = {
        "locked": True if args.lock else None,
        "allow_exec": True if args.allow_exec else None,
        "children": args.children,
    }
    if args.writable:
        options["writable"] = validate_paths(args.writable)

    if args.domain != "all":
        try:
            info = isolate_site(args.domain, **options)
        except IsolateError as e:
            log_error(str(e))
            sys.exit(1)
        log_info(f"✅ {args.domain} chạy bằng user riêng '{info['user']}' (PHP {info['php']}).")
        sync_isolated_cron(args.domain, info)
        warn_cron_scripts()
        return

    state = load_isolate_state()
    failed = 0
    for domain in [d for d in state if not os.path.isdir(f"/var/www/{d}")]:
        forget_isolation(domain)
        log_info(f"{domain}: site không còn trên máy, đã dọn cấu hình cô lập.")
    sites, unknown = list_php_sites()
    for domain in sites:
        info = state.get(domain, {})
        if info.get("excluded"):
            print(f"  - {domain}: bỏ qua ({info.get('reason', 'đã tắt cô lập')})")
            continue
        try:
            if info.get("user"):
                if not any(v is not None for v in options.values()) and isolation_is_intact(domain, info):
                    sync_isolated_cron(domain, info, quiet=args.auto)
                    continue
            elif args.auto and time.time() - os.path.getmtime(f"{NGINX_SITES_DIR}/{domain}") < 600:
                continue  # 'wo site create' có thể còn đang chạy, để lượt sau
            result = isolate_site(domain, **options)
            log_info(f"✅ {domain} -> user '{result['user']}'")
            sync_isolated_cron(domain, result, quiet=args.auto)
        except (IsolateError, OSError) as e:
            failed += 1
            log_error(f"{domain}: {e}")
    if not args.auto:
        warn_cron_scripts()
    if unknown and not args.auto:
        log_error(f"Không nhận ra phiên bản PHP, chưa cô lập: {', '.join(unknown)}")
    if failed:
        sys.exit(1)
    if not args.auto:
        log_info("Xong. Xem lại từng site bằng: mme status")
        if not isolate_timer_active():
            print("👉 Bật tự động cho cả site tạo sau này: \033[96mmme site isolate-auto on\033[0m")

def cmd_site_unisolate(args):
    domain = args.domain
    lock = isolate_lock()
    if not lock:
        log_error("Một tiến trình cô lập khác đang chạy, vui lòng thử lại sau.")
        sys.exit(1)
    info = isolated_site(domain)
    if not info:
        log_error(f"{domain} chưa được cô lập bằng mme.")
        sys.exit(1)
    with open(f"{NGINX_SITES_DIR}/{domain}") as f:
        conf = f.read()
    tag = "php" + info["php"].replace(".", "")
    user = re.escape(info["user"])
    conf = re.sub(rf"(include\s+common/(?:[a-z]+-)?){user}\.conf;", rf"\g<1>{tag}.conf;", conf)
    conf = re.sub(rf"fastcgi_pass\s+unix:/var/run/php/{user}-fpm\.sock;", f"fastcgi_pass {tag};", conf)
    release_site(domain, info["user"], conf)
    state = load_isolate_state()
    state[domain] = {"excluded": True, "reason": "đã tắt bằng mme site unisolate"}
    save_isolate_state(state)
    try:
        for line in switch_cron_user(domain, info["user"], "www-data"):
            log_error(f"Cron cần tự xem lại: {line}")
    except (IsolateError, OSError) as e:
        log_error(f"Chưa đổi lại được cron: {e}")
    log_info(f"{domain} đã trở lại chạy bằng www-data. Site khác trên máy bị hack có thể xóa được site này.")

def isolate_timer_active():
    return subprocess.run(["systemctl", "is-active", "--quiet", "mme-isolate.timer"]).returncode == 0

def cmd_site_isolate_auto(args):
    if args.mode == "off":
        subprocess.run(["systemctl", "disable", "--now", "mme-isolate.timer"])
        log_info("Đã tắt tự động cô lập. Các site đã cô lập vẫn giữ nguyên.")
        return
    with open("/etc/systemd/system/mme-isolate.service", "w") as f:
        f.write("[Unit]\nDescription=MMe: mỗi site một user Linux riêng\n\n"
                "[Service]\nType=oneshot\nExecStart=/usr/bin/python3 /usr/local/bin/mme site isolate all --auto\n")
    with open("/etc/systemd/system/mme-isolate.timer", "w") as f:
        f.write("[Unit]\nDescription=MMe: tự cô lập site mới và sửa quyền bị WordOps ghi đè\n\n"
                "[Timer]\nOnActiveSec=1min\nOnBootSec=3min\nOnUnitInactiveSec=5min\n\n[Install]\nWantedBy=timers.target\n")
    subprocess.run(["systemctl", "daemon-reload"])
    if subprocess.run(["systemctl", "enable", "--now", "mme-isolate.timer"]).returncode != 0:
        log_error("Không bật được mme-isolate.timer")
        sys.exit(1)
    log_info("✅ Đã bật: mỗi 5 phút tự cô lập site mới và sửa lại nếu WordOps ghi đè.")
    log_info("Xem nhật ký: journalctl -u mme-isolate")

# ==================== COMMAND HANDLERS ====================

def setup_nginx_webhook(domain):
    nginx_conf_dir = f"/var/www/{domain}/conf/nginx"
    try:
        if os.path.exists(f"/var/www/{domain}"):
            os.makedirs(nginx_conf_dir, exist_ok=True)
            webhook_conf = f"{nginx_conf_dir}/mme-webhook.conf"
            with open(webhook_conf, "w") as f:
                f.write(f"""location ^~ /mme-webhook {{
    proxy_pass http://127.0.0.1:8989;
    proxy_set_header X-MMe-Domain $host;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Hub-Signature-256 $http_x_hub_signature_256;
    proxy_set_header X-GitHub-Event $http_x_github_event;
    proxy_set_header X-GitHub-Delivery $http_x_github_delivery;
    proxy_set_header Content-Type $http_content_type;
}}
""")
            subprocess.run(["nginx", "-t"], capture_output=True)
            subprocess.run(["systemctl", "reload", "nginx"], capture_output=True)
            log_info(f"Đã tự động nạp cấu hình Webhook vào Nginx cho domain: {domain}")
    except Exception as e:
        log_error(f"Lỗi khi tạo cấu hình Nginx Webhook cho {domain}: {e}")

def cmd_role(args):
    cwd = os.getcwd()
    domain = domain_of_path(cwd)
    if domain and isolated_site(domain):
        log_info(f"{domain} đang chạy bằng user riêng, đặt lại quyền cho toàn bộ site...")
        fix_site_permissions(domain)
        log_info("Hoàn tất cấp quyền!")
        return
    if not domain and any(i.get("user") for i in load_isolate_state().values()) and "/var/www/".startswith(cwd.rstrip("/") + "/"):
        log_error("Có site đang chạy bằng user riêng. Hãy vào đúng thư mục một site, ví dụ: cd /var/www/domain.com")
        return

    log_info(f"Đang cấp lại quyền cho toàn bộ file và thư mục tại: {cwd}")
    
    log_info("Đang đổi chủ sở hữu (chown -R www-data:www-data)...")
    subprocess.run(["chown", "-R", "www-data:www-data", cwd])
    
    log_info("Đang phân quyền thư mục (chmod 755)...")
    subprocess.run(["find", cwd, "-type", "d", "-exec", "chmod", "755", "{}", "+"])
    
    log_info("Đang phân quyền file (chmod 644)...")
    subprocess.run(["find", cwd, "-type", "f", "-exec", "chmod", "644", "{}", "+"])
    
    log_info("Hoàn tất cấp quyền!")


def validate_paths(path_str):
    if not path_str: return []
    paths = [p.strip() for p in path_str.split(',')]
    valid_paths = []
    for p in paths:
        if not p: continue
        if p.startswith("/") or ".." in p:
            log_error(f"Đường dẫn không hợp lệ (không được dùng tuyệt đối hoặc chứa '../'): {p}")
            continue
        valid_paths.append(p)
    return valid_paths

def cmd_deploy_add(args):
    repo = args.repo
    branch = args.branch
    path = args.path
    build = args.build
    # Mặc định khi truyền --repo (không hỏi từng mục)
    shared_files, shared_dirs, health_check, keep_releases = [], [], "", 5

    if not repo:
        print(f"\n--- Cấu hình Git Auto Deploy cho domain: {args.domain} ---")
        repo = input("1. Nhập Git Repo URL (vd: git@github.com:user/repo.git): ").strip()
        while not repo:
            repo = input("   -> Git Repo URL bắt buộc phải nhập: ").strip()
            
        branch_input = input(f"2. Nhập Branch (Nhấn Enter để tự động lấy branch mặc định của repo): ").strip()
        if branch_input:
            branch = branch_input
            
        repo_clean = repo.rstrip("/")
        repo_name = repo_clean.split("/")[-1].replace(".git", "") if repo_clean else ""
        repo_name_lower = repo_name.lower()
        
        # Kiểm tra xem site trên VPS có phải là WordPress không
        is_wp_site = False
        wp_check_dir = f"/var/www/{args.domain}/htdocs"
        if os.path.exists(f"{wp_check_dir}/wp-config.php") or os.path.exists(f"{wp_check_dir}/wp-content") or os.path.exists(f"/var/www/{args.domain}/wp-config.php"):
            is_wp_site = True
        
        # Tự động nhận diện loại dự án từ tên Repo & trạng thái website
        detected_type = "2" if is_wp_site else "1"
        detected_hint = f"Tự nhận diện Theme: Enter mặc định là 2 ({repo_name})" if is_wp_site else "Enter mặc định là 1 (Toàn bộ web)"
        
        if repo_name_lower.startswith("plugin-") or "plugin" in repo_name_lower:
            detected_type = "3"
            detected_hint = f"Tự nhận diện Plugin: Enter mặc định là 3 ({repo_name})"
        elif is_wp_site or repo_name_lower.startswith("web-") or repo_name_lower.startswith("theme-") or "theme" in repo_name_lower or "web" in repo_name_lower:
            detected_type = "2"
            detected_hint = f"Tự nhận diện Theme: Enter mặc định là 2 ({repo_name})"
            
        print("3. Bạn muốn deploy loại dự án nào?")
        print("   [1] Toàn bộ website (Thả code thẳng vào htdocs gốc)")
        print("   [2] Theme WordPress (wp-content/themes/...)")
        print("   [3] Plugin WordPress (wp-content/plugins/...)")
        print("   [4] Tùy chỉnh đường dẫn riêng (Custom path)")
        type_choice = input(f"   -> Chọn (1/2/3/4) hoặc gõ trực tiếp tên Theme [{detected_hint}]: ").strip()
        if not type_choice:
            type_choice = detected_type
            
        # Cảnh báo an toàn nếu chọn thả đè htdocs trên website WordPress
        if type_choice == "1":
            if is_wp_site:
                print("\n\033[91m⚠️ CẢNH BÁO NGUY HIỂM:\033[0m")
                print(f"Domain \033[96m{args.domain}\033[0m là website WordPress! Nếu chọn [1], toàn bộ file WordPress Core (wp-admin, wp-includes, wp-config.php) sẽ bị thay thế bằng repo này.")
                confirm = input("Bạn có THỰC SỰ muốn đè toàn bộ htdocs gốc không? (Nhập 'yes' để xác nhận, hoặc Enter để chuyển sang Theme): ").strip()
                if confirm.lower() != "yes":
                    print("-> Đã tự động chuyển về [2] Theme WordPress để bảo vệ an toàn cho WordPress.")
                    type_choice = "2"
                else:
                    path = ""
                    print(f"   => Đã cấu hình đường dẫn gốc: \033[96mhtdocs\033[0m")
            else:
                path = ""
                print(f"   => Đã cấu hình đường dẫn gốc: \033[96mhtdocs\033[0m")
            
        if type_choice in ["2", "theme", "t"]:
            default_theme = repo_name if repo_name else "my-theme"
            theme_input = input(f"   -> Nhập tên thư mục Theme [Nhấn Enter mặc định: {default_theme}]: ").strip()
            theme_name = theme_input if theme_input else default_theme
            path = f"wp-content/themes/{theme_name}"
            print(f"   => Đã cấu hình đường dẫn Theme: \033[96m{path}\033[0m")
        elif type_choice in ["3", "plugin", "p"]:
            default_plugin = repo_name if repo_name else "my-plugin"
            plugin_input = input(f"   -> Nhập tên thư mục Plugin [Nhấn Enter mặc định: {default_plugin}]: ").strip()
            plugin_name = plugin_input if plugin_input else default_plugin
            path = f"wp-content/plugins/{plugin_name}"
            print(f"   => Đã cấu hình đường dẫn Plugin: \033[96m{path}\033[0m")
        elif type_choice in ["4", "custom", "c"]:
            path_input = input(f"   -> Nhập đường dẫn con lưu code (Ví dụ: app/frontend): ").strip()
            path = path_input
        elif type_choice != "1":
            # Người dùng gõ trực tiếp tên theme/plugin (VD: thememme-ezio, wp-content/themes/xyz, ...)
            custom_val = type_choice.strip("/")
            if custom_val.startswith("wp-content/themes/") or custom_val.startswith("wp-content/plugins/"):
                path = custom_val
            elif custom_val.startswith("themes/"):
                path = f"wp-content/{custom_val}"
            elif custom_val.startswith("plugins/"):
                path = f"wp-content/{custom_val}"
            elif custom_val.startswith("plugin-") or "plugin" in custom_val.lower():
                path = f"wp-content/plugins/{custom_val}"
            else:
                # Mặc định coi là tên Theme WordPress
                path = f"wp-content/themes/{custom_val}"
            print(f"   => Đã nhận diện đường dẫn: \033[96m{path}\033[0m")
            
        build_input = input(f"4. Nhập lệnh build - ví dụ: npm install (Nhấn Enter nếu không cần): ").strip()
        if build_input:
            build = build_input
            
        shared_files_input = input("5. Shared Files (Các file giữ lại vĩnh viễn, cách nhau dấu phẩy): ").strip()
        shared_files = validate_paths(shared_files_input)
        
        shared_dirs_input = input("6. Shared Dirs (Các thư mục giữ lại vĩnh viễn, cách nhau dấu phẩy): ").strip()
        shared_dirs = validate_paths(shared_dirs_input)
        
        health_check = input("7. Health Check Path (Nhấn Enter bỏ qua, hoặc nhập ví dụ: /api/health): ").strip()
        if health_check and not health_check.startswith("/"): health_check = "/" + health_check
        
        keep_releases = input("8. Số lượng release giữ lại (Keep Releases) [Mặc định 5]: ").strip()
        try:
            keep_releases = int(keep_releases) if keep_releases else 5
        except:
            keep_releases = 5
            
        print("-" * 50)

    import re
    # Chuẩn hóa Repo URL: Chuyển https:// thành git@ để dùng được với Deploy Key
    if repo.startswith("https://github.com/"):
        repo = repo.replace("https://github.com/", "git@github.com:")
    elif repo.startswith("https://gitlab.com/"):
        repo = repo.replace("https://gitlab.com/", "git@gitlab.com:")
        
    if repo.startswith("git@") and not repo.endswith(".git"):
        repo += ".git"
        
    # Chuẩn hóa Path: Bỏ qua thư mục htdocs nếu user lỡ nhập
    if path:
        path = path.strip("/")
        if path.startswith("htdocs/"):
            path = path[7:]
        path = path.strip("/")
        
        # Tự động thêm tên folder cho theme/plugin nếu user chỉ gõ tới wp-content/themes
        if path.endswith("themes") or path.endswith("plugins"):
            repo_name = repo.split("/")[-1].replace(".git", "")
            path = f"{path}/{repo_name}"
            print(f"[INFO] Tự động bổ sung tên thư mục vào Path: {path}")

    config = load_config()
    
    new_entry = {
        "repo": repo,
        "branch": branch,
        "path": path,
        "build": build,
        "shared_files": shared_files,
        "shared_dirs": shared_dirs,
        "health_check": health_check,
        "keep_releases": keep_releases
    }
    secret = webhook_secret_for(config, repo)
    if secret:
        new_entry["secret"] = secret
    
    if args.domain in config:
        print(f"\nDomain \033[96m{args.domain}\033[0m đã có sẵn cấu hình deploy.")
        ans = input("Bạn muốn (1) Thêm cấu hình mới này bên cạnh cấu hình cũ, hay (2) Ghi đè toàn bộ cấu hình cũ? [1/2, Mặc định: 1]: ").strip()
        if ans == "2":
            config[args.domain] = [new_entry]
            log_info(f"Đã ghi đè cấu hình Deploy cho domain: {args.domain}")
        else:
            config[args.domain].append(new_entry)
            log_info(f"Đã thêm cấu hình Deploy mới cho domain: {args.domain}")
    else:
        config[args.domain] = [new_entry]
        log_info(f"Đã tạo cấu hình Deploy đầu tiên cho domain: {args.domain}")
    save_config(config)

    log_info(f"Đã lưu cấu hình Deploy cho domain: {args.domain}")
    
    # Thiết lập Nginx Webhook tự động ngay khi thêm cấu hình deploy
    setup_nginx_webhook(args.domain)
    
    ensure_ssh_key()
    
    print("\n" + "="*64)
    print(" HƯỚNG DẪN CÀI ĐẶT GITHUB WEBHOOK & DEPLOY KEY")
    print("="*64)
    print("1. Copy toàn bộ Public Key (ở trên) và thêm vào phần:")
    print("   [Tên Repo của bạn] > Settings > Deploy Keys > Add deploy key")
    print_webhook_guide(args.domain, new_entry.get("secret"))
    print("="*64 + "\n")
    
    log_info(f"Để chạy thử deploy lần đầu thủ công, hãy gõ lệnh: mme deploy pull {args.domain}")

# Alias cho backward compatibility
cmd_deploy_setup = cmd_deploy_add
cmd_deploy_push = cmd_deploy_add

def cmd_deploy_edit(args):
    config = load_config()
    if args.domain not in config:
        log_error(f"Domain {args.domain} chưa có cấu hình deploy. Vui lòng dùng lệnh 'mme deploy add' trước.")
        return
        
    conf_list = config[args.domain]
    if isinstance(conf_list, dict):
        conf_list = [conf_list]
        
    idx = 0
    if len(conf_list) > 1:
        print(f"\nDomain \033[96m{args.domain}\033[0m đang có {len(conf_list)} cấu hình:")
        for i, conf in enumerate(conf_list):
            print(f"  [{i+1}] Repo: {conf.get('repo', '')} -> Path: {conf.get('path', 'htdocs')}")
        while True:
            try:
                choice = int(input(f"Nhập số thứ tự cấu hình muốn sửa (1-{len(conf_list)}): ").strip())
                if 1 <= choice <= len(conf_list):
                    idx = choice - 1
                    break
            except:
                pass
                
    old_conf = conf_list[idx]
    
    print(f"\n--- Sửa cấu hình Git Auto Deploy cho domain: {args.domain} ---")
    print("Nhấn Enter nếu bạn muốn giữ nguyên giá trị cũ.")
    
    repo = input(f"1. Git Repo URL [{old_conf.get('repo')}]: ").strip()
    if not repo: repo = old_conf.get('repo', '')
    
    branch = input(f"2. Branch [{old_conf.get('branch')}]: ").strip()
    if not branch: branch = old_conf.get('branch', '')
    
    old_path = old_conf.get('path', '')
    
    print(f"3. Chọn Loại Code Mới (Nhấn Enter để giữ nguyên: \033[36m{old_path if old_path else 'Toàn bộ mã nguồn'}\033[0m):")
    print("   [1] Toàn bộ mã nguồn (Full Source / htdocs)")
    print("   [2] Theme WordPress (wp-content/themes/...)")
    print("   [3] Plugin WordPress (wp-content/plugins/...)")
    print("   [4] Tùy chỉnh đường dẫn riêng (Custom path)")
    type_choice = input("   -> Chọn (1/2/3/4) hoặc gõ trực tiếp tên Theme [Nhấn Enter giữ nguyên]: ").strip()
    
    if not type_choice:
        path = old_path
    elif type_choice == "1":
        path = ""
    elif type_choice in ["2", "theme", "t"]:
        repo_clean = repo.rstrip("/")
        default_theme = repo_clean.split("/")[-1].replace(".git", "") if repo_clean else "my-theme"
        theme_input = input(f"   -> Nhập tên thư mục Theme [Nhấn Enter mặc định: {default_theme}]: ").strip()
        theme_name = theme_input if theme_input else default_theme
        path = f"wp-content/themes/{theme_name}"
        print(f"   => Đã cấu hình đường dẫn Theme: \033[96m{path}\033[0m")
    elif type_choice in ["3", "plugin", "p"]:
        repo_clean = repo.rstrip("/")
        default_plugin = repo_clean.split("/")[-1].replace(".git", "") if repo_clean else "my-plugin"
        plugin_input = input(f"   -> Nhập tên thư mục Plugin [Nhấn Enter mặc định: {default_plugin}]: ").strip()
        plugin_name = plugin_input if plugin_input else default_plugin
        path = f"wp-content/plugins/{plugin_name}"
        print(f"   => Đã cấu hình đường dẫn Plugin: \033[96m{path}\033[0m")
    elif type_choice in ["4", "custom", "c"]:
        path_input = input(f"   -> Nhập đường dẫn con lưu code (Ví dụ: app/frontend): ").strip()
        path = path_input
    else:
        custom_val = type_choice.strip("/")
        if custom_val.startswith("wp-content/themes/") or custom_val.startswith("wp-content/plugins/"):
            path = custom_val
        elif custom_val.startswith("themes/"):
            path = f"wp-content/{custom_val}"
        elif custom_val.startswith("plugins/"):
            path = f"wp-content/{custom_val}"
        elif custom_val.startswith("plugin-") or "plugin" in custom_val.lower():
            path = f"wp-content/plugins/{custom_val}"
        else:
            path = f"wp-content/themes/{custom_val}"
        print(f"   => Đã nhận diện đường dẫn: \033[96m{path}\033[0m")
        
    build = input(f"4. Build Command [{old_conf.get('build')}]: ").strip()
    if not build and old_conf.get('build'):
        build = old_conf.get('build', '')
        
    sf_default = ",".join(old_conf.get("shared_files", []))
    sf_input = input(f"5. Shared Files (Các file giữ lại vĩnh viễn) [{sf_default}]: ").strip()
    if not sf_input and "shared_files" in old_conf:
        shared_files = old_conf["shared_files"]
    else:
        shared_files = validate_paths(sf_input)
        
    sd_default = ",".join(old_conf.get("shared_dirs", []))
    sd_input = input(f"6. Shared Dirs (Các thư mục giữ lại vĩnh viễn) [{sd_default}]: ").strip()
    if not sd_input and "shared_dirs" in old_conf:
        shared_dirs = old_conf["shared_dirs"]
    else:
        shared_dirs = validate_paths(sd_input)
        
    hc_default = old_conf.get("health_check", "")
    health_check = input(f"7. Health Check Path [{hc_default}]: ").strip()
    if not health_check: health_check = hc_default
    if health_check and not health_check.startswith("/"): health_check = "/" + health_check
    
    kr_default = old_conf.get("keep_releases", 5)
    keep_releases = input(f"8. Số lượng release giữ lại [{kr_default}]: ").strip()
    if not keep_releases: keep_releases = kr_default
    try:
        keep_releases = int(keep_releases)
    except:
        keep_releases = 5
        
    import re
    if repo.startswith("https://github.com/"): repo = repo.replace("https://github.com/", "git@github.com:")
    elif repo.startswith("https://gitlab.com/"): repo = repo.replace("https://gitlab.com/", "git@gitlab.com:")
    if repo.startswith("git@") and not repo.endswith(".git"): repo += ".git"
    
    if path:
        path = path.strip("/")
        if path.startswith("htdocs/"): path = path[7:]
        path = path.strip("/")
        
    conf_list[idx] = {
        "repo": repo,
        "branch": branch,
        "path": path,
        "build": build,
        "shared_files": shared_files,
        "shared_dirs": shared_dirs,
        "health_check": health_check,
        "keep_releases": keep_releases
    }
    # Giữ secret khi sửa cấu hình; đổi sang repo khác thì lấy secret của repo đó
    same_repo = repo_key(old_conf.get("repo")) == repo_key(repo)
    others = {d: [c for c in cl if c is not conf_list[idx]] for d, cl in config.items() if isinstance(cl, list)}
    secret = old_conf.get("secret") if same_repo else webhook_secret_for(others, repo)
    if secret:
        conf_list[idx]["secret"] = secret
    
    config[args.domain] = conf_list
    save_config(config)
    log_info(f"Đã cập nhật cấu hình Deploy cho domain: {args.domain}")
    
    # Thiết lập Nginx Webhook tự động
    setup_nginx_webhook(args.domain)
    
    ensure_ssh_key()
    
    print("\\n" + "="*64)
    print(" HƯỚNG DẪN CÀI ĐẶT GITHUB WEBHOOK & DEPLOY KEY")
    print("="*64)
    print("1. Copy toàn bộ Public Key (ở trên) và thêm vào phần:")
    print("   [Tên Repo của bạn] > Settings > Deploy Keys > Add deploy key")
    print_webhook_guide(args.domain, conf_list[idx].get("secret"))
    print("="*64 + "\\n")

def cleanup_deploy_symlink_and_releases(domain, conf=None):
    try:
        site_root = f"/var/www/{domain}"
        if not os.path.exists(site_root):
            return
            
        target_path = conf.get("path", "").strip("/") if conf else ""
        if target_path in ["", ".", "htdocs"]:
            symlink_target = f"{site_root}/htdocs"
            releases_dir = f"{site_root}/mme-releases/htdocs"
        else:
            target_name = os.path.basename(target_path)
            symlink_target = f"{site_root}/htdocs/{target_path}"
            releases_dir = f"{site_root}/mme-releases/{target_name}"

        # 1. Nếu symlink_target đang là Symlink -> chuyển thành thư mục thực với nội dung hiện tại
        if os.path.islink(symlink_target):
            real_path = os.path.realpath(symlink_target)
            if os.path.exists(real_path):
                log_info(f"Đang chuyển đổi Symlink {symlink_target} thành thư mục thực...")
                tmp_dir = f"{symlink_target}_tmp_extract"
                if os.path.exists(tmp_dir):
                    shutil.rmtree(tmp_dir, ignore_errors=True)
                shutil.copytree(real_path, tmp_dir, symlinks=False)
                os.remove(symlink_target)
                os.rename(tmp_dir, symlink_target)
                fix_owner(domain, symlink_target)
                log_info(f"✅ Đã giữ lại source code hiện tại thành thư mục thực: {symlink_target}")

        # 2. Dọn dẹp thư mục releases tương ứng
        if os.path.exists(releases_dir):
            shutil.rmtree(releases_dir, ignore_errors=True)
            log_info(f"✅ Đã dọn dẹp thư mục releases: {releases_dir}")
            
        # Nếu thư mục mme-releases trống thì xóa luôn
        main_releases_dir = f"{site_root}/mme-releases"
        if os.path.exists(main_releases_dir) and not os.listdir(main_releases_dir):
            shutil.rmtree(main_releases_dir, ignore_errors=True)
    except Exception as e:
        log_error(f"Lỗi khi dọn dẹp symlink/releases: {e}")

def cmd_deploy_delete(args):
    config = load_config()
    if not config:
        log_info("Hiện tại không có cấu hình deploy nào trên hệ thống.")
        return
        
    domain = getattr(args, "domain", None)
    
    # Nếu không nhập domain -> hiển thị menu chọn domain
    if not domain:
        print("\n\033[96mDanh sách các domain đang cấu hình Auto Deploy:\033[0m")
        domain_list = list(config.keys())
        for i, dom in enumerate(domain_list):
            conf = config[dom]
            count = len(conf) if isinstance(conf, list) else 1
            print(f"  [{i+1}] \033[1m{dom}\033[0m ({count} cấu hình)")
        print(f"  [{len(domain_list)+1}] \033[91mXóa TOÀN BỘ cấu hình deploy của TẤT CẢ domain\033[0m")
        print("  [0] Hủy bỏ")
        
        while True:
            try:
                choice = input(f"\nNhập số thứ tự domain muốn xóa (0-{len(domain_list)+1}): ").strip()
                if not choice:
                    continue
                choice = int(choice)
                if choice == 0:
                    print("Đã hủy bỏ.")
                    return
                elif choice == len(domain_list) + 1:
                    domain = "all"
                    break
                elif 1 <= choice <= len(domain_list):
                    domain = domain_list[choice - 1]
                    break
                else:
                    print("Lựa chọn không hợp lệ. Vui lòng nhập lại.")
            except ValueError:
                print("Vui lòng chỉ nhập số.")

    if domain in ["all", "--all", "-a"]:
        ans = input("⚠️ Bạn có chắc muốn xóa TOÀN BỘ cấu hình deploy của TẤT CẢ domain? [y/N]: ").strip().lower()
        if ans == 'y':
            ans_clean = input("Bạn có muốn gỡ Symlink (chuyển code hiện tại thành thư mục thực) và dọn dẹp releases cho tất cả các site? [y/N]: ").strip().lower()
            for dom, conf_item in list(config.items()):
                if ans_clean == 'y':
                    conf_arr = conf_item if isinstance(conf_item, list) else [conf_item]
                    for c in conf_arr:
                        cleanup_deploy_symlink_and_releases(dom, c)
            save_config({})
            log_info("✅ Đã xóa toàn bộ cấu hình deploy của tất cả domain.")
        return

    if domain not in config:
        log_error(f"Domain {domain} chưa có cấu hình deploy nào.")
        return
        
    conf_list = config[domain]
    if isinstance(conf_list, dict):
        conf_list = [conf_list]
        
    if len(conf_list) == 1:
        c = conf_list[0]
        print(f"\nThông tin deploy của \033[96m{domain}\033[0m:")
        print(f"  - Repo: {c.get('repo', '')}")
        print(f"  - Branch: {c.get('branch', 'main')}")
        print(f"  - Path: {c.get('path', 'htdocs')}")
        ans = input(f"\nBạn có chắc muốn xóa cấu hình deploy của {domain}? [y/N]: ").strip().lower()
        if ans == 'y':
            ans_clean = input("Bạn có muốn gỡ Symlink (chuyển code hiện tại thành thư mục thực) và dọn dẹp releases cũ? [y/N]: ").strip().lower()
            if ans_clean == 'y':
                cleanup_deploy_symlink_and_releases(domain, c)
            del config[domain]
            save_config(config)
            log_info(f"✅ Đã xóa toàn bộ cấu hình deploy của {domain}.")
    else:
        print(f"\nDomain \033[96m{domain}\033[0m đang có {len(conf_list)} cấu hình deploy:")
        for i, conf in enumerate(conf_list):
            print(f"  [{i+1}] Repo: {conf.get('repo', '')} -> Path: {conf.get('path', 'htdocs')} (Branch: {conf.get('branch', 'main')})")
        print(f"  [{len(conf_list)+1}] \033[91mXóa toàn bộ cấu hình của domain này\033[0m")
        print("  [0] Hủy bỏ")
        
        while True:
            try:
                choice = input(f"\nNhập số thứ tự cấu hình muốn xóa (0-{len(conf_list)+1}): ").strip()
                if not choice:
                    continue
                choice = int(choice)
                if choice == 0:
                    print("Đã hủy bỏ.")
                    return
                elif choice == len(conf_list) + 1:
                    ans = input(f"Bạn có chắc muốn xóa TOÀN BỘ {len(conf_list)} cấu hình của {domain}? [y/N]: ").strip().lower()
                    if ans == 'y':
                        ans_clean = input("Bạn có muốn gỡ Symlink (chuyển code hiện tại thành thư mục thực) và dọn dẹp releases cũ? [y/N]: ").strip().lower()
                        if ans_clean == 'y':
                            for c in conf_list:
                                cleanup_deploy_symlink_and_releases(domain, c)
                        del config[domain]
                        save_config(config)
                        log_info(f"✅ Đã xóa toàn bộ cấu hình deploy của {domain}.")
                    return
                elif 1 <= choice <= len(conf_list):
                    idx = choice - 1
                    deleted_conf = conf_list[idx]
                    deleted_repo = deleted_conf.get('repo', '')
                    ans = input(f"Xác nhận xóa cấu hình [{choice}] ({deleted_repo})? [y/N]: ").strip().lower()
                    if ans == 'y':
                        ans_clean = input("Bạn có muốn gỡ Symlink (chuyển code hiện tại thành thư mục thực) và dọn dẹp releases cũ của mục này? [y/N]: ").strip().lower()
                        if ans_clean == 'y':
                            cleanup_deploy_symlink_and_releases(domain, deleted_conf)
                        conf_list.pop(idx)
                        if len(conf_list) == 0:
                            del config[domain]
                        else:
                            config[domain] = conf_list
                        save_config(config)
                        log_info(f"✅ Đã xóa cấu hình [{choice}] của {domain}.")
                    return
                else:
                    print("Lựa chọn không hợp lệ. Vui lòng nhập lại.")
            except ValueError:
                print("Vui lòng chỉ nhập số.")

def cmd_deploy_list(args):
    config = load_config()
    if not config:
        log_info("Chưa có cấu hình deploy nào.")
        return
        
    log_info("Đang kiểm tra kết nối Webhook & SSH (Vui lòng đợi vài giây)...")
    
    # 1. Kiểm tra kết nối SSH chung (1 lần duy nhất)
    ssh_status = "\033[91m❌ LỖI (Chưa thêm Public Key vào Github/Gitlab)\033[0m"
    os.environ["GIT_SSH_COMMAND"] = "ssh -o StrictHostKeyChecking=no -i /root/.ssh/id_ed25519 -o ConnectTimeout=5 -o BatchMode=yes"
    
    # Check nhanh với github
    res = subprocess.run(["ssh", "-T", "-o", "StrictHostKeyChecking=no", "-i", "/root/.ssh/id_ed25519", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "git@github.com"], capture_output=True, text=True)
    if "successfully authenticated" in res.stdout or "successfully authenticated" in res.stderr:
        ssh_status = "\033[92m✅ OK\033[0m"
    else:
        # Dự phòng check repo đầu tiên nếu xài gitlab
        for domain, conf in config.items():
            repo = conf.get('repo', '')
            if repo:
                res2 = subprocess.run(["git", "ls-remote", repo], capture_output=True)
                if res2.returncode == 0:
                    ssh_status = "\033[92m✅ OK\033[0m"
                break
                
        # 2. Kiểm tra trạng thái Webhook
        webhook_status = "\033[91m❌ LỖI (Webhook Endpoint không hoạt động)\033[0m"
        # Test new Nginx endpoint first
        curl_cmd_new = ["curl", "-L", "-X", "POST", "-s", "-o", "/dev/null", "-w", "%{http_code}", f"https://{domain}/mme-webhook"]
        res_new = subprocess.run(curl_cmd_new, capture_output=True, text=True)
        if res_new.stdout.strip() in ['200', '201']:
            webhook_status = "\033[92m✅ OK\033[0m (Nginx Endpoint)"
        else:
            # Fallback test old WPMMe endpoint
            curl_cmd_old = ["curl", "-L", "-X", "POST", "-s", "-o", "/dev/null", "-w", "%{http_code}", f"https://{domain}/wp-json/wpmme/v1/deploy"]
            res_old = subprocess.run(curl_cmd_old, capture_output=True, text=True)
            if res_old.stdout.strip() in ['200', '201']:
                webhook_status = "\033[92m✅ OK\033[0m (WPMMe Endpoint)"
                
        # 3. Lấy thời gian nhận webhook gần nhất
    if "❌ LỖI" in ssh_status:
        try:
            with open("/root/.ssh/id_ed25519.pub", "r") as f:
                pub_key = f.read().strip()
            ssh_status += f"\n                              \033[93m👉 Hãy copy đoạn Public Key dưới đây và thêm vào Github:\033[0m\n                              \033[36m{pub_key}\033[0m"
        except:
            pass
                
    print("\n\033[96m" + "="*60 + "\033[0m")
    print("\033[1;92m TRẠNG THÁI HỆ THỐNG\033[0m")
    print("\033[96m" + "="*60 + "\033[0m")
    print(f" Kết nối Github/Gitlab (SSH): {ssh_status}")
    print("\033[96m" + "="*60 + "\033[0m")
    
    print("\n\033[1;93m DANH SÁCH CẤU HÌNH GIT AUTO DEPLOY\033[0m")
    print("\033[96m" + "="*60 + "\033[0m")
    
    for domain, conf_list in config.items():
        if isinstance(conf_list, dict):
            conf_list = [conf_list]
            
        print(f"- Domain:  \033[1;96m{domain}\033[0m")
        print(f"  Webhook: \033[1;36mhttps://{domain}/mme-webhook\033[0m")
        
        # Self-heal Nginx webhook if missing
        nginx_conf = f"/var/www/{domain}/conf/nginx/mme-webhook.conf"
        if os.path.exists(f"/var/www/{domain}/conf/nginx") and not os.path.exists(nginx_conf):
            setup_nginx_webhook(domain)
            
        # Test webhook endpoint
        curl_cmd = ["curl", "-k", "-L", "-X", "GET", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "5", f"https://{domain}/mme-webhook"]
        res = subprocess.run(curl_cmd, capture_output=True, text=True)
        http_code = res.stdout.strip()
        is_webhook_ok = http_code in ['200', '201']
        if is_webhook_ok:
            print("           \033[92m✅ Trạng thái Webhook: OK (Đang lắng nghe)\033[0m")
        else:
            if http_code == "502":
                print("           \033[91m❌ Trạng thái Webhook: LỖI (502 Bad Gateway - Webhook Daemon đang tắt, hãy gõ: systemctl restart womme-daemon)\033[0m")
            elif http_code == "404":
                print("           \033[91m❌ Trạng thái Webhook: LỖI (404 Not Found - Chưa nạp Nginx webhook, hãy gõ: wo stack reload --nginx)\033[0m")
            elif http_code == "403":
                print("           \033[91m❌ Trạng thái Webhook: LỖI (403 Forbidden - Bị chặn bởi Cloudflare WAF hoặc tường lửa)\033[0m")
            elif http_code == "000":
                print("           \033[91m❌ Trạng thái Webhook: LỖI (000 - Không kết nối được domain / lỗi DNS / Timeout)\033[0m")
            else:
                print(f"           \033[91m❌ Trạng thái Webhook: LỖI (Mã HTTP: {http_code}, hãy kiểm tra Nginx)\033[0m")
        
        for idx, conf in enumerate(conf_list):
            prefix = "  "
            if len(conf_list) > 1:
                print(f"  [{idx+1}] Repo: {conf.get('repo', '')}")
                prefix = "      "
            else:
                print(f"  Repo:    {conf.get('repo', '')}")
                
            branch_val = conf.get('branch', '')
            if branch_val:
                print(f"{prefix}Branch:  {branch_val}")
                
            path_val = conf.get('path', '')
            full_path = f"/var/www/{domain}/htdocs"
            if path_val and path_val not in [".", "htdocs"]:
                full_path = f"/var/www/{domain}/htdocs/{path_val}"
            
            # --- Check Real-time Remote Status ---
            repo_val = conf.get('repo', '')
            remote_hash = ""
            remote_status_msg = ""
            if repo_val:
                os.environ["GIT_SSH_COMMAND"] = "ssh -o StrictHostKeyChecking=no -o BatchMode=yes -i /root/.ssh/id_ed25519"
                ls_cmd = ["git", "ls-remote", repo_val]
                if branch_val:
                    ls_cmd.append(branch_val)
                else:
                    ls_cmd.append("HEAD")
                    
                ls_res = subprocess.run(ls_cmd, capture_output=True, text=True, timeout=15)
                if ls_res.returncode == 0 and ls_res.stdout:
                    lines = ls_res.stdout.strip().split('\n')
                    if lines:
                        remote_hash = lines[0].split('\t')[0]
                        remote_status_msg = f"\033[92m✅ Kết nối Git thành công\033[0m"
                else:
                    err = ls_res.stderr.strip()
                    if len(err) > 80: err = err[:77] + "..."
                    remote_status_msg = f"\033[91m❌ Lỗi kết nối Repo:\033[0m {err}"
            
            # --- Check Local Status ---
            local_hash = ""
            local_commit_msg = ""
            local_trigger = ""
            if os.path.exists(full_path):
                # Try reading .mme_commit and .mme_hash
                if os.path.exists(f"{full_path}/.mme_commit"):
                    with open(f"{full_path}/.mme_commit", "r") as f:
                        local_commit_msg = f.read().strip()
                if os.path.exists(f"{full_path}/.mme_hash"):
                    with open(f"{full_path}/.mme_hash", "r") as f:
                        local_hash = f.read().strip()
                if os.path.exists(f"{full_path}/.mme_trigger"):
                    with open(f"{full_path}/.mme_trigger", "r") as f:
                        local_trigger = f.read().strip()
            
            print(f"{prefix}Path:    {path_val} (-> {full_path})")
            print(f"{prefix}Ping:    {remote_status_msg}")
            
            if local_hash:
                print(f"{prefix}Version: {local_commit_msg}")
                if local_trigger:
                    print(f"{prefix}Trigger: {local_trigger}")
                else:
                    print(f"{prefix}Trigger: \033[93m⚠️ Chưa nhận tín hiệu Webhook mới (Nếu đang dùng URL /wp-json/... cũ, hãy đổi sang /mme-webhook)\033[0m")
                if remote_hash:
                    if local_hash == remote_hash:
                        print(f"{prefix}Sync:    \033[92m✅ Code đã đồng bộ mới nhất\033[0m")
                    else:
                        print(f"{prefix}Sync:    \033[93m⚠️ Đang chạy bản cũ. Có cập nhật mới trên Github! (Chưa pull)\033[0m")
            else:
                print(f"{prefix}Trigger: \033[93m⚠️ Chưa có dữ liệu deploy mới (Vui lòng kiểm tra lại URL Webhook trên Github)\033[0m")
                print(f"{prefix}Sync:    \033[90m(Chưa có thông tin deploy hoặc thư mục chưa tồn tại)\033[0m")
                
            if conf.get('build'):
                print(f"{prefix}Build:   {conf.get('build')}")
        print("\033[90m" + "-" * 60 + "\033[0m")

def run_daemon(action, domain):
    daemon_path = "/usr/local/bin/womme-daemon.py"
    if not os.path.exists(daemon_path):
        daemon_path = "/var/lib/wo/plugins/womme-daemon.py"
        if not os.path.exists(daemon_path):
            daemon_path = os.path.join(os.path.dirname(__file__), "womme-daemon.py")
    
    if os.path.exists(daemon_path):
        subprocess.run([sys.executable, daemon_path, action, domain])
    else:
        log_error(f"Không tìm thấy womme-daemon.py tại {daemon_path}")

def cmd_deploy_pull(args):
    log_info(f"Đang kích hoạt deploy thủ công cho {args.domain}...")
    run_daemon("--run", args.domain)

def cmd_deploy_rollback(args):
    domain = args.domain
    config = load_config()
    
    # 1. Tìm cấu hình deploy của domain
    conf_list = config.get(domain, [])
    if isinstance(conf_list, dict):
        conf_list = [conf_list]
        
    selected_conf = None
    if not conf_list:
        default_releases_dir = f"/var/www/{domain}/mme-releases/htdocs"
        if not os.path.exists(default_releases_dir):
            default_releases_dir = f"/var/www/{domain}/mme-releases"
        if not os.path.exists(default_releases_dir):
            log_error(f"Domain {domain} chưa có cấu hình deploy và không tìm thấy thư mục mme-releases.")
            return
        selected_conf = {"path": ""}
    elif len(conf_list) == 1:
        selected_conf = conf_list[0]
    else:
        print(f"\nDomain \033[96m{domain}\033[0m đang có {len(conf_list)} cấu hình deploy:")
        for i, c in enumerate(conf_list):
            p = c.get('path') or 'htdocs (gốc)'
            print(f"   [{i+1}] Path: {p} (Repo: {c.get('repo')})")
        ans = input(f"   -> Chọn cấu hình muốn rollback (1-{len(conf_list)}) [Mặc định: 1]: ").strip()
        idx = int(ans) - 1 if (ans.isdigit() and 1 <= int(ans) <= len(conf_list)) else 0
        selected_conf = conf_list[idx]

    target_path = selected_conf.get("path", "").strip("/")
    if target_path in ["", ".", "htdocs", "/htdocs"]:
        releases_dir = f"/var/www/{domain}/mme-releases/htdocs"
        symlink_target = f"/var/www/{domain}/htdocs"
    else:
        target_name = os.path.basename(target_path)
        releases_dir = f"/var/www/{domain}/mme-releases/{target_name}"
        symlink_target = f"/var/www/{domain}/htdocs/{target_path}"

    if not os.path.exists(releases_dir):
        legacy_dir = f"/var/www/{domain}/releases"
        if os.path.exists(legacy_dir):
            releases_dir = legacy_dir
        else:
            log_error(f"Không tìm thấy thư mục lưu trữ releases tại: {releases_dir}")
            return

    # 2. Quét toàn bộ các bản release
    all_entries = os.listdir(releases_dir)
    releases = []
    for entry in sorted(all_entries, reverse=True):
        full_p = os.path.join(releases_dir, entry)
        if os.path.isdir(full_p):
            releases.append((entry, full_p))

    if not releases:
        log_error(f"Không có bản release nào trong {releases_dir}")
        return

    # 3. Xác định bản hiện tại đang chạy
    current_active = ""
    if os.path.islink(symlink_target):
        try:
            current_active = os.path.realpath(symlink_target)
        except:
            current_active = ""

    # 4. Hiển thị danh sách cho người dùng chọn
    target_arg = getattr(args, "target", None)
    chosen_item = None
    
    if target_arg:
        for r_name, r_path in releases:
            if target_arg in r_name:
                chosen_item = (r_name, r_path)
                break
        if not chosen_item:
            log_error(f"Không tìm thấy bản release khớp với: {target_arg}")
            return
    else:
        print("\n" + "\033[96m="*72 + "\033[0m")
        print(f" \033[1;93mDANH SÁCH BẢN RELEASE CỦA DOMAIN: {domain}\033[0m")
        print("\033[96m="*72 + "\033[0m")
        
        default_choice = 1
        for idx, (r_name, r_path) in enumerate(releases):
            is_active = (r_path == current_active)
            if is_active:
                status = " \033[1;92m👉 [ĐANG CHẠY / ACTIVE]\033[0m"
            else:
                status = ""
                
            commit_file = os.path.join(r_path, ".mme_commit")
            commit_info = ""
            if os.path.exists(commit_file):
                try:
                    with open(commit_file, "r") as cf:
                        commit_info = cf.read().strip()
                except:
                    pass
                    
            if r_name.isdigit() and len(r_name) == 14:
                fmt_name = f"{r_name[:4]}-{r_name[4:6]}-{r_name[6:8]} {r_name[8:10]}:{r_name[10:12]}:{r_name[12:]}"
            elif r_name.startswith("original_backup_"):
                ts = r_name.replace("original_backup_", "")
                if len(ts) == 14 and ts.isdigit():
                    fmt_name = f"{r_name} ({ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[8:10]}:{ts[10:12]}:{ts[12:]} - Bản gốc)"
                else:
                    fmt_name = f"{r_name} (Bản gốc ban đầu)"
            else:
                fmt_name = r_name

            print(f" [{idx+1}] \033[96m{fmt_name}\033[0m{status}")
            if commit_info:
                print(f"     └─ Commit: \033[90m{commit_info}\033[0m")

        print("\033[96m="*72 + "\033[0m")
        
        # Mặc định gợi ý bản liền trước bản active
        default_choice = 2 if len(releases) >= 2 else 1
        for idx, (r_name, r_path) in enumerate(releases):
            if r_path != current_active:
                default_choice = idx + 1
                break
                
        ans = input(f"👉 Chọn số thứ tự bản release muốn quay về (1-{len(releases)}) [Mặc định: {default_choice}]: ").strip()
        choice_idx = int(ans) - 1 if (ans.isdigit() and 1 <= int(ans) <= len(releases)) else (default_choice - 1)
        chosen_item = releases[choice_idx]

    chosen_name, chosen_path = chosen_item
    
    if chosen_path == current_active:
        log_info(f"Bản release '{chosen_name}' đang là bản chạy hiện tại, không cần rollback.")
        return

    # 5. Tiến hành Rollback
    log_info(f"Đang Rollback {domain} về bản: \033[1;92m{chosen_name}\033[0m...")
    subprocess.run(f"ln -sfn {chosen_path} {symlink_target}", shell=True)
    
    owner, group = site_owner(domain)
    subprocess.run(["chown", "-h", f"{owner}:{group}", symlink_target])
    subprocess.run("wo clean --all", shell=True)
    subprocess.run("systemctl reload 'php*-fpm.service' 2>/dev/null || true", shell=True)
    
    # Ghi log
    log_file = f"/var/log/womme/{domain}.log"
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file, "a") as lf:
        lf.write(f"[{timestamp}] === ROLLBACK THÀNH CÔNG VỀ BẢN: {chosen_name} ===\n")
        
    # Hỏi người dùng có muốn xóa bản bị lỗi vừa rồi không
    if current_active and not os.path.basename(current_active).startswith("original_backup"):
        del_name = os.path.basename(current_active)
        del_ans = input(f"\nBạn có muốn XÓA bản release bị lỗi ({del_name}) không? [y/N]: ").strip().lower()
        if del_ans == 'y':
            shutil.rmtree(current_active, ignore_errors=True)
            log_info(f"Đã xóa bản release: {del_name}")

    print(f"\n\033[1;92m🎉 ROLLBACK HOÀN TẤT! Website {domain} đã chuyển sang bản: {chosen_name}\033[0m\n")

def cmd_deploy_logs(args):
    log_file = f"/var/log/womme/{args.domain}.log"
    if os.path.exists(log_file):
        subprocess.run(["tail", "-n", "50", log_file])
    else:
        log_info(f"Chưa có nhật ký deploy nào cho {args.domain}.")

def cmd_site_pause(args):
    domain = args.domain
    site_dir = f"/var/www/{domain}"
    if not os.path.exists(site_dir):
        log_error(f"Site {domain} không tồn tại trong /var/www/")
        return

    log_info(f"Đang bật chế độ bảo trì cho {domain}...")

    html_path = f"{site_dir}/htdocs/mme-maintenance.html"
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(MAINTENANCE_HTML)

    nginx_conf_dir = f"{site_dir}/conf/nginx"
    os.makedirs(nginx_conf_dir, exist_ok=True)
    conf_path = f"{nginx_conf_dir}/mme-maintenance.conf"
    
    nginx_rules = """set $maintenance 0;
if (-f $document_root/mme-maintenance.html) {
    set $maintenance 1;
}
if ($request_uri ~* "^/(wp-admin|wp-login\\.php|zogin)") {
    set $maintenance 0;
}
if ($maintenance = 1) {
    return 503;
}
error_page 503 @mme_maintenance;
location @mme_maintenance {
    rewrite ^(.*)$ /mme-maintenance.html break;
}"""
    with open(conf_path, 'w', encoding='utf-8') as f:
        f.write(nginx_rules)

    check = subprocess.run(["nginx", "-t"], capture_output=True, text=True)
    if check.returncode == 0:
        subprocess.run(["bash", "-lc", "wo stack reload --nginx"], check=False)
        log_info(f"Đã BẬT bảo trì thành công cho {domain}. Trạng thái HTTP 503 sẽ được trả về.")
    else:
        log_error(f"Lỗi cấu hình Nginx. Đang tự động rollback...\n{check.stderr}")
        if os.path.exists(conf_path):
            os.remove(conf_path)

def cmd_site_start(args):
    domain = args.domain
    site_dir = f"/var/www/{domain}"
    if not os.path.exists(site_dir):
        log_error(f"Site {domain} không tồn tại.")
        return

    log_info(f"Đang tắt chế độ bảo trì cho {domain}...")

    html_path = f"{site_dir}/htdocs/mme-maintenance.html"
    conf_path = f"{site_dir}/conf/nginx/mme-maintenance.conf"

    if os.path.exists(html_path):
        os.remove(html_path)
    
    if os.path.exists(conf_path):
        os.remove(conf_path)

    subprocess.run(["bash", "-lc", "wo stack reload --nginx"], check=False)
    log_info(f"Đã TẮT bảo trì thành công cho {domain}. Website hoạt động bình thường.")

def cmd_site_clone(args):
    source = args.old_domain
    dest = args.new_domain
    force = args.force

    if dest.startswith("/var/www/"):
        dest = dest.replace("/var/www/", "")
    if dest.endswith("/htdocs"):
        dest = dest.replace("/htdocs", "")
    dest = dest.strip("/")
    
    # Determine destination paths
    if dest.startswith("/"):
        dest_path = dest.rstrip("/")
        dest_domain = dest_path.split("/")[-1]
        dest_base = "/".join(dest_path.split("/")[:-1])
    else:
        dest_path = f"/var/www/{dest}/htdocs"
        dest_domain = dest
        dest_base = f"/var/www/{dest}" 

    log_info(f"Bắt đầu quá trình clone dữ liệu từ {source} sang {dest}...")

    if source.startswith("/"):
        source_path = source.rstrip("/")
        source_domain = source_path.split("/")[-1]
    else:
        source_path = f"/var/www/{source}/htdocs"
        source_domain = source

    if not os.path.exists(source_path):
        log_error(f"Thư mục site gốc {source_path} không tồn tại!")
        return

    if not os.path.exists(dest_path):
        log_info(f"Thư mục đích {dest_path} chưa tồn tại. Sẽ tự động tạo thư mục rỗng...")
        os.makedirs(dest_path, exist_ok=True)

    if not force:
        log_info(f"CẢNH BÁO: Thao tác này sẽ GHI ĐÈ toàn bộ Source và Database của {dest_domain}.")
        log_error("Vui lòng chạy lại lệnh và thêm cờ --force để xác nhận!")
        return

    log_info("Đang sao chép tệp tin từ site gốc sang site đích...")
    
    has_config = os.path.exists(f"{dest_path}/wp-config.php")
    if has_config:
        subprocess.run(f"cp {dest_path}/wp-config.php /tmp/wp-config-{dest_domain}.php", shell=True)
    has_root_config = os.path.exists(f"{dest_base}/wp-config.php")
    if has_root_config:
        subprocess.run(f"cp {dest_base}/wp-config.php /tmp/wp-config-root-{dest_domain}.php", shell=True)
        
    subprocess.run(f"rm -rf {dest_path}/*", shell=True)
    
    if not has_config and not has_root_config:
        # Đích ko có wp-config (có thể do tự tạo folder thủ công), copy luon wp-config của source
        subprocess.run(f"rsync -a {source_path}/ {dest_path}/", shell=True)
    else:
        subprocess.run(f"rsync -a --exclude='wp-config.php' {source_path}/ {dest_path}/", shell=True)
    
    if has_config:
        subprocess.run(f"mv /tmp/wp-config-{dest_domain}.php {dest_path}/wp-config.php", shell=True)
    if has_root_config:
        subprocess.run(f"mv /tmp/wp-config-root-{dest_domain}.php {dest_base}/wp-config.php", shell=True)

    log_info("Đang chuyển đổi cơ sở dữ liệu (Database)...")
    # Đồng bộ Prefix trước khi import
    source_prefix_cmd = ["bash", "-lc", f"wp config get table_prefix --path={source_path} --allow-root"]
    source_prefix = subprocess.run(source_prefix_cmd, capture_output=True, text=True).stdout.strip()
    if source_prefix:
        subprocess.run(['bash', '-lc', f"wp config set table_prefix {source_prefix} --type=variable --path={dest_path} --allow-root"])
        
    # Làm sạch database đích trước khi import để không lẫn bảng cũ
    subprocess.run(['bash', '-lc', f"wp db reset --yes --path={dest_path} --allow-root 2>/dev/null || true"])
    subprocess.run(['bash', '-lc', f"wp db export /tmp/mme_clone_db.sql --path={source_path} --allow-root"])
    subprocess.run(['bash', '-lc', f"wp db import /tmp/mme_clone_db.sql --path={dest_path} --allow-root"])
    if os.path.exists(f"/tmp/mme_clone_db.sql"):
        os.remove(f"/tmp/mme_clone_db.sql")

    log_info("Đang cập nhật URL tên miền trong Database...")
    subprocess.run(['bash', '-lc', f"wp search-replace '//{source_domain}' '//{dest_domain}' --all-tables --path={dest_path} --allow-root"])
    subprocess.run(['bash', '-lc', f"wp search-replace '{source_domain}' '{dest_domain}' --all-tables --path={dest_path} --allow-root"])

    log_info("Đang phân quyền thư mục và dọn dẹp cache...")
    if isolated_site(dest_domain):
        fix_site_permissions(dest_domain)
    else:
        subprocess.run(["chown", "-R", "www-data:www-data", dest_path])
        isolate_like(isolated_site(source_domain), dest_domain)
    subprocess.run(['bash', '-lc', "wo clean --all"])

    log_info(f"Thành công! Site {source} đã được nhân bản hoàn chỉnh sang {dest}.")

def cmd_site_rename(args):
    old_domain = args.old
    new_domain = args.new
    
    if old_domain == new_domain:
        log_error("Tên miền mới phải khác tên miền cũ!")
        return

    site_dir = f"/var/www/{old_domain}"
    if not os.path.exists(site_dir):
        log_error(f"Site gốc {old_domain} không tồn tại trong /var/www/")
        return

    # 1. Đọc DB cũ
    old_wp_config = f"{site_dir}/wp-config.php"
    if not os.path.exists(old_wp_config):
        log_error(f"Không tìm thấy {old_wp_config}")
        return
        
    with open(old_wp_config, "r") as f:
        content = f.read()
    match = re.search(r"define\(\s*'DB_NAME',\s*'([^']+)'\s*\);", content)
    if not match:
        log_error("Không tìm thấy DB_NAME trong wp-config.php cũ.")
        return
    old_db = match.group(1)

    # 2. Tạo site mới
    log_info(f"Đang tạo site mới {new_domain} (0 bytes dung lượng data)...")
    if os.path.exists(f"/var/www/{new_domain}"):
        if args.force:
            log_info(f"Site {new_domain} đã tồn tại, tiếp tục do có cờ --force...")
        else:
            log_error(f"Site mới {new_domain} đã tồn tại. Thêm --force để ghi đè.")
            return
    else:
        create_cmd = ["wo", "site", "create", new_domain, "--wp"]
        if args.le: create_cmd.append("--le")
        if args.force: create_cmd.append("--force")
        
        subprocess.run(create_cmd)
        if not os.path.exists(f"/var/www/{new_domain}/htdocs"):
            log_error(f"Quá trình tạo site mới {new_domain} thất bại.")
            return

    # 3. Đọc DB mới
    new_wp_config = f"/var/www/{new_domain}/wp-config.php"
    with open(new_wp_config, "r") as f:
        content = f.read()
    new_db = re.search(r"define\(\s*'DB_NAME',\s*'([^']+)'\s*\);", content).group(1)

    # 4. Di chuyển dữ liệu DB cực nhanh (0 bytes)
    log_info("Đang chuyển đổi cơ sở dữ liệu siêu tốc...")
    mysql_cmd = ["mysql", "-e", f"SHOW TABLES IN `{old_db}`;", "-s", "--skip-column-names"]
    res = subprocess.run(mysql_cmd, capture_output=True, text=True)
    tables = [t.strip() for t in res.stdout.splitlines() if t.strip()]
    if res.returncode != 0 or not tables:
        log_error(f"Không đọc được bảng nào trong DB {old_db}. Dừng lại, site cũ được giữ nguyên.")
        return
    
    if tables:
        subprocess.run(["wp", "db", "reset", "--yes", "--allow-root", f"--path=/var/www/{new_domain}/htdocs"])
        rename_queries = [f"`{old_db}`.`{t}` TO `{new_db}`.`{t}`" for t in tables]
        rename_sql = "RENAME TABLE " + ", ".join(rename_queries) + ";"
        if subprocess.run(["mysql", "-e", rename_sql]).returncode != 0:
            log_error("Chuyển bảng sang DB mới thất bại. Dừng lại, KHÔNG xóa site cũ.")
            return

    # 5. Di chuyển Files (0 bytes disk)
    log_info("Đang di chuyển tệp tin (Instant, 0 bytes disk)...")
    subprocess.run(["rm", "-rf", f"/var/www/{new_domain}/htdocs"])
    subprocess.run(["mv", f"/var/www/{old_domain}/htdocs", f"/var/www/{new_domain}/htdocs"])
    
    # Kéo theo releases nếu có
    if os.path.exists(f"/var/www/{old_domain}/mme-releases"):
        subprocess.run(["mv", f"/var/www/{old_domain}/mme-releases", f"/var/www/{new_domain}/mme-releases"])

    old_isolation = isolated_site(old_domain)
    if isolated_site(new_domain):
        fix_site_permissions(new_domain)
    elif old_isolation:
        # File chuyển sang vẫn mang uid của user cũ
        fix_owner(new_domain, f"/var/www/{new_domain}/htdocs")

    # 6. Search Replace DB
    log_info("Đang cập nhật tên miền mới trong Database...")
    subprocess.run(f"wp search-replace '//{old_domain}' '//{new_domain}' --all-tables --path=/var/www/{new_domain}/htdocs --allow-root", shell=True)
    subprocess.run(f"wp search-replace '{old_domain}' '{new_domain}' --all-tables --path=/var/www/{new_domain}/htdocs --allow-root", shell=True)

    # 7. Xóa site cũ khỏi WordOps (File và DB đã rỗng nên an toàn)
    log_info("Đang dọn dẹp site cũ...")
    subprocess.run(["bash", "-lc", f"wo site delete {old_domain} --no-prompt"])
    forget_isolation(old_domain)
    isolate_like(old_isolation, new_domain)

    # Cập nhật config deploy mme nếu có
    config = load_config()
    if old_domain in config:
        config[new_domain] = config[old_domain]
        del config[old_domain]
        save_config(config)

    log_info(f"✅ Đã đổi tên miền từ {old_domain} sang {new_domain} thành công (Dung lượng không đổi)!")


def toggle_wp_config_constant(domain, constant_name, value):
    config_path = f"/var/www/{domain}/wp-config.php"
    if not os.path.exists(config_path):
        config_path = f"/var/www/{domain}/htdocs/wp-config.php"
        if not os.path.exists(config_path):
            log_error(f"Không tìm thấy wp-config.php cho {domain}")
            return False

    with open(config_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Xóa định nghĩa cũ nếu có
    pattern = rf"(?i)\s*define\s*\(\s*['\"]{constant_name}['\"]\s*,[^;]+;\s*"
    content = re.sub(pattern, "\n", content)

    # Chèn định nghĩa mới vào trước dòng /* That's all, stop editing! */
    insert_str = f"\ndefine('{constant_name}', {value});\n"
    if "/* That's all, stop editing!" in content:
        content = content.replace("/* That's all, stop editing!", insert_str + "/* That's all, stop editing!")
    else:
        # Fallback chèn vào cuối
        content += insert_str

    with open(config_path, 'w', encoding='utf-8') as f:
        f.write(content)
    return True

def cmd_site_lockon(args):
    domain = args.domain
    site_dir = f"/var/www/{domain}"
    htdocs = f"{site_dir}/htdocs"
    
    if not os.path.exists(htdocs):
        log_error(f"Site {domain} không tồn tại.")
        return

    log_info(f"Đang BẬT khóa bảo mật (Lock ON) cho {domain}...")

    # 1. Tắt sửa theme/plugin & Cài đặt theme/plugin
    log_info("Đang cập nhật wp-config.php (DISALLOW_FILE_EDIT, DISALLOW_FILE_MODS)...")
    toggle_wp_config_constant(domain, "DISALLOW_FILE_EDIT", "true")
    toggle_wp_config_constant(domain, "DISALLOW_FILE_MODS", "true")

    # 2. Chặn PHP execution trong uploads và cache
    log_info("Đang tạo rule Nginx chặn thực thi PHP trong uploads/cache...")
    nginx_conf_dir = f"{site_dir}/conf/nginx"
    os.makedirs(nginx_conf_dir, exist_ok=True)
    conf_path = f"{nginx_conf_dir}/mme-lock.conf"
    
    nginx_rules = """# MMe Lock: Chặn thực thi PHP trong thư mục nguy hiểm
location ~* /wp-content/(?:uploads|cache)/.*\\.php$ {
    deny all;
    access_log off;
    log_not_found off;
}"""
    with open(conf_path, 'w', encoding='utf-8') as f:
        f.write(nginx_rules)
    
    # Reload Nginx
    subprocess.run(["bash", "-lc", "wo stack reload --nginx"], check=False)

    # 3. Chạy role cho domain
    log_info("Đang chuẩn hóa quyền thư mục (mme role)...")
    if set_isolated_lock(domain, True):
        log_info("Code đã thuộc về root: PHP chỉ còn ghi được uploads, cache...")
    fix_site_permissions(domain)

    log_info(f"✅ Đã BẬT khóa bảo mật thành công cho {domain}!")

def cmd_site_lockoff(args):
    domain = args.domain
    site_dir = f"/var/www/{domain}"
    htdocs = f"{site_dir}/htdocs"
    
    if not os.path.exists(htdocs):
        log_error(f"Site {domain} không tồn tại.")
        return

    log_info(f"Đang TẮT khóa bảo mật (Lock OFF) cho {domain}...")

    # 1. Bật lại sửa theme/plugin
    log_info("Đang cập nhật wp-config.php (Cho phép sửa file)...")
    toggle_wp_config_constant(domain, "DISALLOW_FILE_EDIT", "false")
    toggle_wp_config_constant(domain, "DISALLOW_FILE_MODS", "false")

    # 2. Xóa rule Nginx
    conf_path = f"{site_dir}/conf/nginx/mme-lock.conf"
    if os.path.exists(conf_path):
        log_info("Đang gỡ bỏ rule chặn PHP Nginx...")
        os.remove(conf_path)
        subprocess.run(["bash", "-lc", "wo stack reload --nginx"], check=False)

    log_info("Đang chuẩn hóa quyền thư mục (mme role)...")
    set_isolated_lock(domain, False)
    fix_site_permissions(domain)

    log_info(f"✅ Đã TẮT khóa bảo mật thành công cho {domain}! Có thể cài đặt/sửa file bình thường.")

# ==================== MAIN PARSER ====================

CUSTOM_HELP = """
\033[96m==================================================\033[0m
\033[1;92m WordOps MMe CLI Tool - Trợ lý vận hành siêu tốc\033[0m
\033[96m==================================================\033[0m

 \033[93mCác lệnh có thể dùng:\033[0m
 \033[96mmme deploy add <domain>\033[0m        (Thêm cấu hình Auto Deploy)
 \033[96mmme deploy edit <domain>\033[0m     (Sửa cấu hình Auto Deploy)
 \033[96mmme deploy list\033[0m              (Xem danh sách Auto Deploy)
 \033[96mmme deploy pull <domain>\033[0m     (Chạy Deploy thủ công)
 \033[96mmme deploy rollback <domain>\033[0m (Khôi phục bản cũ)
 \033[96mmme deploy logs <domain>\033[0m     (Xem nhật ký Deploy)
 \033[96mmme deploy secret <domain>\033[0m   (Xem / tạo secret cho webhook)
 \033[96mmme deploy delete [domain]\033[0m   (Xóa cấu hình Auto Deploy)
 \033[96mmme site pause <domain>\033[0m      (Bật chế độ bảo trì)
 \033[96mmme site start <domain>\033[0m      (Tắt chế độ bảo trì)
 \033[96mmme site lockon <domain>\033[0m     (Bật khóa bảo mật site)
 \033[96mmme site lockoff <domain>\033[0m    (Tắt khóa bảo mật site)
 \033[96mmme site isolate <domain|all>\033[0m  (Mỗi site một user Linux riêng, tránh lây mã độc)
 \033[96mmme site unisolate <domain>\033[0m (Trả site về www-data)
 \033[96mmme site isolate-auto on|off\033[0m (Tự cô lập cả site tạo sau này)
 \033[96mmme role\033[0m                     (Fix quyền 644/755 đúng user của site)
 \033[96mmme copy <nguồn> <đích>\033[0m      (Sao chép thư mục sang VPS khác)
 \033[96mmme site clone <old> <new>\033[0m   (Nhân bản website)
 \033[96mmme site rename <old> <new>\033[0m  (Đổi tên miền website)
 \033[96mmme db\033[0m                       (Sửa cấu hình MySQL/MariaDB)
 \033[96mmme core [domain]\033[0m              (Cài WPMMe & MMeForm cho 1 hoặc tất cả web)
 \033[96mmme status\033[0m                   (Kiểm tra trạng thái MMe & Daemon)
 \033[96mmme update\033[0m                   (Cập nhật MMe CLI lên bản mới nhất)
 
 \033[90mGõ `mme <lệnh> --help` để xem chi tiết cách dùng của một nhóm lệnh.\033[0m
\033[96m==================================================\033[0m
"""


def cmd_site_copy(args):
    source_dir = args.source.rstrip("/")
    dest_dir = args.dest.rstrip("/")
    
    if not os.path.exists(source_dir):
        log_error(f"Đường dẫn nguồn {source_dir} không tồn tại!")
        return
        
    print("\n" + "="*64)
    print(f" BẠN ĐANG CHUẨN BỊ COPY WEBSITE SANG VPS MỚI")
    print(f" Nguồn (VPS hiện tại): {source_dir}")
    print(f" Đích (VPS mới):       {dest_dir}")
    print("="*64)
    
    conn_str = ""
    while not conn_str:
        conn_str = input("Nhập thông tin VPS đích (VD: root@103.110.87.69:22 hoặc chỉ nhập IP): ").strip()
        if not conn_str:
            print("  Vui lòng không để trống!")
        
    user = "root"
    port = "22"
    ip = conn_str
    
    if "@" in ip:
        user, ip = ip.split("@", 1)
    if ":" in ip:
        ip, port = ip.split(":", 1)

    # Hỏi xem có đổi domain không
    old_domain = ""
    new_domain = ""
    do_sr = input("\nBạn có muốn đổi tên miền sau khi copy không? (y/N): ").strip().lower()
    if do_sr == 'y':
        old_domain = input("  Tên miền cũ (VD: old.com): ").strip()
        new_domain = input("  Tên miền mới (VD: new.com): ").strip()

    # Đảm bảo có SSH key
    ensure_ssh_key(show_deploy_info=False)
    
    pub_key_path = "/root/.ssh/id_ed25519.pub"
    if not os.path.exists(pub_key_path):
        pub_key_path = "/root/.ssh/id_rsa.pub"
        
    with open(pub_key_path, "r") as f:
        pub_key = f.read().strip()
        
    # Kiểm tra xem có SSH được luôn chưa
    test_ssh = ["ssh", "-p", port, "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-i", "/root/.ssh/id_ed25519", f"{user}@{ip}", "echo SSH_OK"]
    res_test = subprocess.run(test_ssh, capture_output=True, text=True)
    
    if "SSH_OK" not in res_test.stdout:
        print("\\n" + "="*64)
        print(" BƯỚC 1: CẤP QUYỀN Ở VPS ĐÍCH")
        print("="*64)
        print(f"Bạn hãy mở một phần mềm SSH mới, đăng nhập vào VPS đích ({ip})")
        print("sau đó copy và dán đoạn lệnh dưới đây vào rồi nhấn Enter:")
        print(f"\\n\\nmkdir -p ~/.ssh && chmod 700 ~/.ssh && echo '{pub_key}' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys\\n\\n")
        print("="*64)
        
        input("BƯỚC 2: Sau khi đã chạy lệnh trên ở VPS đích, hãy nhấn Enter tại đây để tiếp tục...")
    else:
        log_info(f"Đã kết nối được SSH tới {ip} (bỏ qua bước cấp quyền).")
    
    log_info(f"Đang kiểm tra kết nối và tạo thư mục đích tại {user}@{ip}...")
    mkdir_cmd = ["ssh", "-p", port, "-o", "StrictHostKeyChecking=no", "-i", "/root/.ssh/id_ed25519", f"{user}@{ip}", f"mkdir -p {dest_dir}"]
    res = subprocess.run(mkdir_cmd)
    if res.returncode != 0:
        log_error("Lỗi kết nối SSH đến VPS đích. Bạn đã chạy lệnh cấp quyền ở VPS đích chưa?")
        return

    # Export DB local
    log_info("Đang xuất cơ sở dữ liệu trên VPS hiện tại...")
    source_prefix_cmd = ["bash", "-lc", f"wp config get table_prefix --path={source_dir} --allow-root"]
    source_prefix = subprocess.run(source_prefix_cmd, capture_output=True, text=True).stdout.strip()
    if source_prefix:
        log_info(f"Đã phát hiện Table Prefix nguồn: {source_prefix}")
        
    tmp_sql = f"/tmp/mme_site_copy_{int(time.time())}.sql"
    # wp-config ở trước 1 bậc, wp-cli tự động nhận diện
    export_cmd = ["bash", "-lc", f"wp db export {tmp_sql} --path={source_dir} --allow-root"]
    res = subprocess.run(export_cmd)
    if res.returncode != 0:
        log_error("Không thể export database bằng WP-CLI! Đảm bảo wp-cli có sẵn trên máy.")
        return

    log_info(f"Đang đồng bộ thư mục web và Database (Tốc độ phụ thuộc mạng)...")
    rsync_cmd = [
        "rsync", "-avzL", "--progress",
        "-e", f"ssh -p {port} -o StrictHostKeyChecking=no -i /root/.ssh/id_ed25519",
        source_dir + "/",
        f"{user}@{ip}:{dest_dir}/"
    ]
    subprocess.run(rsync_cmd)
    
    # Sync DB file
    rsync_sql = [
        "rsync", "-avz", "--progress",
        "-e", f"ssh -p {port} -o StrictHostKeyChecking=no -i /root/.ssh/id_ed25519",
        tmp_sql,
        f"{user}@{ip}:{tmp_sql}"
    ]
    subprocess.run(rsync_sql)
    
    log_info("Đang import cơ sở dữ liệu trên VPS đích...")
    import_sh = ""
    if source_prefix:
        import_sh += f"wp config set table_prefix {source_prefix} --type=variable --path={dest_dir} --allow-root && "
    import_sh += f"wp db reset --yes --path={dest_dir} --allow-root 2>/dev/null || true; "
    import_sh += f"wp db import {tmp_sql} --path={dest_dir} --allow-root"
    if old_domain and new_domain:
        import_sh += f" && wp search-replace '//{old_domain}' '//{new_domain}' --all-tables --path={dest_dir} --allow-root"
        import_sh += f" && wp search-replace '{old_domain}' '{new_domain}' --all-tables --path={dest_dir} --allow-root"
    import_sh += f" && rm {tmp_sql}"
    
    import_cmd = ["ssh", "-p", port, "-o", "StrictHostKeyChecking=no", "-i", "/root/.ssh/id_ed25519", f"{user}@{ip}", f"bash -lc \"{import_sh}\""]
    res = subprocess.run(import_cmd)
    if res.returncode == 0:
        log_info("Import Database thành công!")
    else:
        log_error("Lỗi khi import Database trên VPS đích. Hãy chắc chắn VPS đích đã cài wp-cli và wp-config.php hợp lệ.")

    # Clean up local
    if os.path.exists(tmp_sql):
        os.remove(tmp_sql)

    log_info(f"✅ Đã copy xong website sang VPS {ip}!")

def prepare_migration_targets(old_domain, new_domain, action_title="MIGRATE WEBSITE"):
    if "/" in old_domain or "/" in new_domain:
        log_error("Tên miền không hợp lệ! Vui lòng chỉ nhập tên miền (VD: old.com new.com). Không nhập đường dẫn thư mục.")
        return None
        
    print(f"\n--- {action_title}: {old_domain} -> {new_domain} ---")
    
    # 1. Source Detection
    print("\n[1] Bắt đầu kiểm tra VPS Nguồn...")
    wp_root = None
    wp_config = None
    
    # 1.1 Tìm WP Root
    potential_roots = [
        f"/var/www/{old_domain}/htdocs",
        f"/var/www/{old_domain}",
        f"/var/www/html/{old_domain}",
        f"/var/www/html"
    ]
    for r in potential_roots:
        if os.path.isdir(r):
            wp_root = r
            break
            
    # 1.2 Tìm wp-config.php (Ưu tiên số 1 tuyệt đối là chuẩn WordOps: /var/www/<domain>/wp-config.php)
    parent_dir = os.path.dirname(wp_root.rstrip("/")) if wp_root else f"/var/www/{old_domain}"
    potential_configs = [
        f"/var/www/{old_domain}/wp-config.php",
        f"{parent_dir}/wp-config.php",
        f"{wp_root}/wp-config.php" if wp_root else "",
        f"/var/www/{old_domain}/htdocs/wp-config.php"
    ]
    for c in potential_configs:
        if c and os.path.isfile(c):
            wp_config = c
            break

    if wp_root and wp_config:
        print(f"✅ Đã nhận diện chuẩn WordOps trên VPS nguồn:")
        print(f"   - WP root:   \033[96m{wp_root}\033[0m")
        if wp_config == f"/var/www/{old_domain}/wp-config.php":
            print(f"   - WP config: \033[96m{wp_config}\033[0m")
        else:
            print(f"   - WP config: \033[96m{wp_config}\033[0m \033[93m(Lưu ý: Không tìm thấy file ở ngoài /var/www/{old_domain}/wp-config.php nên đang dùng file bên trong htdocs)\033[0m")
    else:
        print(f"⚠️ Không nhận diện được đầy đủ chuẩn WordOps cho domain: {old_domain}")
        default_root = wp_root if wp_root else f"/var/www/{old_domain}/htdocs"
        input_root = input(f"   -> Nhập đường dẫn WP Root [Nhấn Enter lấy: {default_root}]: ").strip()
        wp_root = input_root if input_root else default_root
        while not os.path.isdir(wp_root):
            wp_root = input("   -> Thư mục không tồn tại. Nhập lại WP Root: ").strip()
            
        default_config = wp_config if wp_config else (f"{wp_root}/wp-config.php" if os.path.isfile(f"{wp_root}/wp-config.php") else f"/var/www/{old_domain}/wp-config.php")
        input_config = input(f"   -> Nhập đường dẫn file wp-config.php [Nhấn Enter lấy: {default_config}]: ").strip()
        wp_config = input_config if input_config else default_config
        while not os.path.isfile(wp_config):
            wp_config = input("   -> File không tồn tại (phải trỏ trực tiếp file wp-config.php, không nhập thư mục). Nhập lại: ").strip()
            
    # 2. Target SSH Prompt
    print("\n[2] Thông tin VPS Đích (Target VPS)")
    ssh_input = input("   -> Nhập kết nối SSH (VD: root@157.10.201.240:22 hoặc ssh://root@157.10.201.240:22): ").strip()
    
    ssh_user = "root"
    ssh_host = ""
    ssh_port = "22"
    
    # Parse logic
    if ssh_input.startswith("ssh://"):
        ssh_input = ssh_input[6:]
        
    if "@" in ssh_input:
        ssh_user, rest = ssh_input.split("@", 1)
    else:
        rest = ssh_input
        
    if ":" in rest:
        ssh_host, ssh_port = rest.split(":", 1)
    else:
        ssh_host = rest
        
    if not ssh_host:
        log_error("Không thể phân tích địa chỉ VPS đích.")
        return None
        
    # 3. SSH Key Management
    ensure_ssh_key(show_deploy_info=False)
    ssh_key = "/root/.ssh/id_ed25519"
    pub_key_path = f"{ssh_key}.pub"
    if not os.path.exists(pub_key_path):
        ssh_key = "/root/.ssh/id_rsa"
        pub_key_path = f"{ssh_key}.pub"
        
    with open(pub_key_path, "r") as f:
        pub_key = f.read().strip()
        
    # 4. SSH Preflight Check
    ssh_cmd_base = ["ssh", "-i", ssh_key, "-p", ssh_port, "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", f"{ssh_user}@{ssh_host}"]
    
    print(f"\n[3] Đang kiểm tra kết nối SSH tới {ssh_host}...")
    while True:
        res = subprocess.run(ssh_cmd_base + ["echo", "SSH_OK"], capture_output=True, text=True)
        if "SSH_OK" in res.stdout:
            print(f"✅ SSH kết nối thành công tới {ssh_host}")
            break
        else:
            print("\n" + "="*68)
            print(" 🔑 BƯỚC CẤP QUYỀN SSH SANG VPS ĐÍCH")
            print("="*68)
            print(f"Để VPS này có thể chuyển dữ liệu sang VPS đích ({ssh_host}),")
            print("bạn hãy mở terminal của VPS đích, copy và dán duy nhất dòng lệnh sau rồi Enter:")
            print("\n\033[1;92m" + f"mkdir -p ~/.ssh && chmod 700 ~/.ssh && echo '{pub_key}' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys" + "\033[0m\n")
            print("="*68)
            input("👉 Sau khi đã chạy lệnh trên ở VPS đích, nhấn ENTER tại đây để tiếp tục... (hoặc Ctrl+C để thoát)")

    # 5. Target Preflight check (WordOps, htdocs, wp-cli)
    print("\n[4] Kiểm tra nền tảng trên VPS đích...")
    
    # Check WordOps
    res = subprocess.run(ssh_cmd_base + ["command -v wo"], capture_output=True, text=True)
    if not res.stdout.strip():
        log_error("VPS đích chưa cài đặt WordOps. Vui lòng cài WordOps trước khi migrate.")
        return None
    print("   ✅ WordOps: Đã cài đặt")
    
    # Check Domain
    target_wp_root = f"/var/www/{new_domain}/htdocs"
    res = subprocess.run(ssh_cmd_base + [f"[ -d {target_wp_root} ] && echo YES"], capture_output=True, text=True)
    if "YES" not in res.stdout:
        log_error(f"Website đích chưa được tạo trên VPS. Vui lòng chạy lệnh sau trên VPS đích trước:")
        print(f"   wo site create {new_domain} --wp --php82 --le")
        return None
    print(f"   ✅ Website: Đã tồn tại thư mục {target_wp_root}")
    
    # Check WP-CLI
    res = subprocess.run(ssh_cmd_base + ["command -v wp"], capture_output=True, text=True)
    if not res.stdout.strip():
        log_error("VPS đích chưa cài đặt WP-CLI.")
        return None

    return {
        "wp_root": wp_root,
        "wp_config": wp_config,
        "target_wp_root": target_wp_root,
        "ssh_cmd_base": ssh_cmd_base,
        "ssh_key": ssh_key,
        "ssh_port": ssh_port,
        "ssh_user": ssh_user,
        "ssh_host": ssh_host
    }


def perform_db_sync(wp_root, wp_config, target_wp_root, old_domain, new_domain, ssh_cmd_base, ssh_key, ssh_port, ssh_user, ssh_host):
    print("\n" + "="*68)
    print(" 🔄 TIẾN HÀNH ĐỒNG BỘ VÀ XỬ LÝ DATABASE SANG VPS ĐÍCH")
    print("="*68)
    
    # 1. Phát hiện table_prefix nguồn bằng WP-CLI (chuẩn xác nhất), fallback regex
    print("\n[DB-1] Kiểm tra Table Prefix nguồn...")
    source_prefix = ""
    try:
        source_prefix_cmd = ["bash", "-lc", f"wp config get table_prefix --path={wp_root} --allow-root"]
        r = subprocess.run(source_prefix_cmd, capture_output=True, text=True)
        source_prefix = r.stdout.strip()
    except:
        source_prefix = ""
        
    if not source_prefix and wp_config and os.path.isfile(wp_config):
        try:
            import re
            with open(wp_config, "r") as f:
                content = f.read()
                m = re.search(r"\$table_prefix\s*=\s*['\"]([^'\"]+)['\"];", content)
                if m:
                    source_prefix = m.group(1).strip()
        except:
            pass
            
    if not source_prefix:
        source_prefix = "wp_"
        
    print(f"   -> Table prefix nguồn phát hiện: \033[1;92m{source_prefix}\033[0m")
    
    # 2. Đồng bộ table_prefix sang wp-config.php trên VPS đích
    print("\n[DB-2] Đồng bộ Table Prefix sang wp-config.php đích...")
    set_prefix_cmd = f"cd {target_wp_root} && wp config set table_prefix '{source_prefix}' --type=variable --allow-root"
    subprocess.run(ssh_cmd_base + [set_prefix_cmd])
    
    # 3. DỌN SẠCH DATABASE ĐÍCH (RESET) để không bị trộn lẫn bảng cũ (wp_) với bảng mới (wp76_)
    print("\n[DB-3] Dọn sạch Database đích (Tránh xung đột/trộn lẫn 2 tiền tố bảng)...")
    reset_db_cmd = f"cd {target_wp_root} && wp db reset --yes --allow-root"
    subprocess.run(ssh_cmd_base + [reset_db_cmd])
    
    # 3.5 Tự động sửa chữa bảng lỗi (REPAIR) trên VPS nguồn trước khi xuất
    print("\n[DB-3.5] Kiểm tra và tự động sửa chữa (REPAIR) bảng dữ liệu nguồn...")
    subprocess.run(["bash", "-lc", f"wp db repair --path={wp_root} --allow-root 2>/dev/null || true"])
    
    # 4. Xuất và nạp luồng GZIP Database (thêm --force để không bị đứt đoạn giữa chừng nếu có bảng log bị crash)
    print(f"\n[DB-4] Đang nén & chuyển luồng Database sang {new_domain}...")
    export_cmd = f"wp db export - --allow-root --path={wp_root} --force | gzip"
    import_cmd = f"cd {target_wp_root} && gunzip | wp db import - --allow-root"
    ssh_full_cmd = f"ssh -i {ssh_key} -p {ssh_port} -o StrictHostKeyChecking=no -o BatchMode=yes {ssh_user}@{ssh_host} '{import_cmd}'"
    full_db_cmd = f"{export_cmd} | {ssh_full_cmd}"
    res_code = subprocess.call(full_db_cmd, shell=True)
    if res_code != 0:
        log_error("Lỗi trong quá trình nạp Database sang VPS đích!")
        return False
    print("   ✅ Đã import Database thành công vào VPS đích.")
    
    # 5. Tự động phát hiện và đồng bộ tiền tố bảng thực tế trong Database sau import
    print("\n[DB-5] Kiểm tra và đối chiếu tiền tố bảng thực tế trong Database đích...")
    detect_tables_sql = "SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name LIKE '%users';"
    res_detect = subprocess.run(ssh_cmd_base + [f"cd {target_wp_root} && wp db query \"{detect_tables_sql}\" --allow-root 2>/dev/null"], capture_output=True, text=True)
    
    users_tables = [line.strip() for line in res_detect.stdout.strip().split("\n") if line.strip() and line.strip() != "table_name"]
    
    real_prefix = source_prefix
    if users_tables:
        found_prefixes = []
        for ut in users_tables:
            if ut.endswith("users"):
                p = ut[:-5]  # Bỏ đuôi 'users' để lấy tiền tố
                found_prefixes.append(p)
                
        if len(found_prefixes) == 1:
            real_prefix = found_prefixes[0]
        elif len(found_prefixes) > 1:
            best_prefix = found_prefixes[0]
            max_posts = -1
            for p in found_prefixes:
                cnt_sql = f"SELECT count(*) FROM {p}posts;"
                r_cnt = subprocess.run(ssh_cmd_base + [f"cd {target_wp_root} && wp db query \"{cnt_sql}\" --allow-root 2>/dev/null"], capture_output=True, text=True)
                lines = [l.strip() for l in r_cnt.stdout.strip().split("\n") if l.strip() and not l.strip().startswith("count")]
                cnt = int(lines[0]) if lines and lines[0].isdigit() else 0
                if cnt > max_posts:
                    max_posts = cnt
                    best_prefix = p
            real_prefix = best_prefix
            
        print(f"   -> Tiền tố bảng thực tế trong Database: \033[1;92m{real_prefix}\033[0m")
        if real_prefix != source_prefix:
            print(f"   ⚠️ Tiền tố trong Database ({real_prefix}) khác với cấu hình ({source_prefix}). Đang tự động đồng bộ lại wp-config.php...")
            set_real_prefix_cmd = f"cd {target_wp_root} && wp config set table_prefix '{real_prefix}' --type=variable --allow-root"
            subprocess.run(ssh_cmd_base + [set_real_prefix_cmd])
            source_prefix = real_prefix
    else:
        print(f"   ℹ️ Giữ nguyên tiền tố: {source_prefix}")
    
    # 6. Fix phân quyền usermeta capabilities (Nếu tiền tố khác wp_)
    if source_prefix != "wp_":
        print(f"\n[DB-6] Kiểm tra và đồng bộ meta_key capabilities cho tiền tố '{source_prefix}'...")
        fix_meta_sql = (
            f"UPDATE {source_prefix}usermeta SET meta_key = '{source_prefix}capabilities' WHERE meta_key LIKE '%capabilities'; "
            f"UPDATE {source_prefix}usermeta SET meta_key = '{source_prefix}user_level' WHERE meta_key LIKE '%user_level'; "
            f"UPDATE {source_prefix}options SET option_name = '{source_prefix}user_roles' WHERE option_name LIKE '%user_roles';"
        )
        subprocess.run(ssh_cmd_base + [f"cd {target_wp_root} && wp db query \"{fix_meta_sql}\" --allow-root 2>/dev/null || true"])
        
    # 7. Search & Replace domain
    print("\n[DB-7] Đang thực hiện Search & Replace URL tên miền...")
    source_db_domains = set([old_domain])
    try:
        from urllib.parse import urlparse
        r1 = subprocess.run(["bash", "-lc", f"wp option get siteurl --path={wp_root} --allow-root"], capture_output=True, text=True)
        if r1.stdout.strip():
            d1 = urlparse(r1.stdout.strip()).netloc
            if d1: source_db_domains.add(d1)
        r2 = subprocess.run(["bash", "-lc", f"wp option get home --path={wp_root} --allow-root"], capture_output=True, text=True)
        if r2.stdout.strip():
            d2 = urlparse(r2.stdout.strip()).netloc
            if d2: source_db_domains.add(d2)
    except:
        pass

    replacements = []
    for d in source_db_domains:
        if d and d != new_domain:
            replacements.extend([
                (f"https://{d}", f"https://{new_domain}"),
                (f"http://{d}", f"https://{new_domain}"),
                (f"www.{d}", f"{new_domain}"),
                (d, new_domain)
            ])
    
    for old_str, new_str in replacements:
        sr_cmd = f"cd {target_wp_root} && wp search-replace '{old_str}' '{new_str}' --all-tables --allow-root"
        subprocess.run(ssh_cmd_base + [sr_cmd])
        
    # 8. Vô hiệu hóa các plugin bảo mật/2FA có thể chặn login trên IP/domain mới
    print("\n[DB-8] Tự động tạm tắt các plugin bảo mật/2FA tránh bị khóa đăng nhập...")
    deactivate_cmd = f"cd {target_wp_root} && wp plugin deactivate wordfence wordfence-login-security wps-hide-login two-factor 2fa-secret --allow-root 2>/dev/null || true"
    subprocess.run(ssh_cmd_base + [deactivate_cmd])
    print("   ℹ️ Đã tạm tắt Wordfence/2FA/WPS-Hide-Login (nếu có). Bạn có thể kích hoạt lại sau khi đăng nhập thành công.")
    
    # 9. Flush Cache & Permissions
    print("\n[DB-9] Dọn dẹp cache và phân quyền...")
    subprocess.run(ssh_cmd_base + [f"cd {target_wp_root} && wp elementor flush-css --allow-root 2>/dev/null || true"])
    subprocess.run(ssh_cmd_base + [f"cd {target_wp_root} && wp cache flush --allow-root 2>/dev/null || true"])
    subprocess.run(ssh_cmd_base + ["wo clean --all 2>/dev/null || true"])
    subprocess.run(ssh_cmd_base + ["systemctl reload 'php*-fpm.service' 2>/dev/null || true"])
    
    fix_perm = f"chown -R www-data:www-data /var/www/{new_domain} && " \
               f"find /var/www/{new_domain} -type d -exec chmod 755 {{}} \\; && " \
               f"find /var/www/{new_domain} -type f -exec chmod 644 {{}} \\; && " \
               f"(chmod 640 /var/www/{new_domain}/wp-config.php 2>/dev/null || chmod 640 {target_wp_root}/wp-config.php 2>/dev/null || true)"
    # VPS đích đã cô lập site này thì để mme ở đó đặt quyền, không trả về www-data
    fix_perm = f"if [ -f {ISOLATE_STATE_FILE} ] && grep -q '\"{new_domain}\"' {ISOLATE_STATE_FILE}; " \
               f"then cd /var/www/{new_domain} && mme role; else {fix_perm}; fi"
    subprocess.run(ssh_cmd_base + [fix_perm])
    
    # 10. Danh sách Admin & Đổi mật khẩu tương tác (skip plugins để tránh bị plugin lỗi can thiệp)
    print("\n" + "="*68)
    print(" 👤 DANH SÁCH TÀI KHOẢN QUẢN TRỊ (ADMIN) CỦA WEBSITE ĐÍCH:")
    print("="*68)
    user_list_cmd = f"cd {target_wp_root} && wp user list --role=administrator --fields=ID,user_login,user_email,roles --skip-plugins --skip-themes --allow-root 2>/dev/null"
    res_users = subprocess.run(ssh_cmd_base + [user_list_cmd], capture_output=True, text=True)
    if res_users.stdout.strip():
        print(res_users.stdout.strip())
    else:
        fallback_user_cmd = f"cd {target_wp_root} && wp user list --fields=ID,user_login,user_email --skip-plugins --skip-themes --allow-root 2>/dev/null"
        res_fb = subprocess.run(ssh_cmd_base + [fallback_user_cmd], capture_output=True, text=True)
        print(res_fb.stdout.strip() if res_fb.stdout.strip() else "Không tìm thấy user nào.")

    print("\n💡 Lưu ý: Khi migrate xong, bạn cần đăng nhập bằng tài khoản Admin của website gốc.")
    ans_pass = input("👉 Bạn có muốn đặt lại mật khẩu cho tài khoản Admin ngay tại đây không? [y/N]: ").strip().lower()
    if ans_pass == 'y':
        admin_id = input("   -> Nhập User ID hoặc Username cần đổi mật khẩu [Mặc định: 1]: ").strip()
        if not admin_id:
            admin_id = "1"
        new_password = input("   -> Nhập mật khẩu mới muốn đặt: ").strip()
        if new_password:
            set_pass_cmd = f"cd {target_wp_root} && wp user update {admin_id} --user_pass='{new_password}' --skip-plugins --skip-themes --allow-root"
            res_pass = subprocess.run(ssh_cmd_base + [set_pass_cmd], capture_output=True, text=True)
            if "Success" in res_pass.stdout:
                print(f"   ✅ Đã cập nhật mật khẩu mới cho User {admin_id} thành công!")
            else:
                print(f"   ⚠️ Kết quả: {res_pass.stdout.strip()} {res_pass.stderr.strip()}")
                
    return True


def cmd_site_migrate(args):
    old_domain = args.old.strip()
    new_domain = args.new.strip()
    db_only = getattr(args, "db_only", False)
    
    if db_only:
        cmd_site_migrate_db(args)
        return
        
    targets = prepare_migration_targets(old_domain, new_domain, action_title="MIGRATE WEBSITE (FULL CODE + DB)")
    if not targets:
        return
        
    print("\n   🚀 MỌI THỨ ĐÃ SẴN SÀNG ĐỂ BẮT ĐẦU MIGRATE TOÀN DIỆN!")
    ans = input("   Bạn có muốn tiến hành ngay bây giờ? [Y/n]: ").strip().lower()
    if ans == 'n':
        return
        
    wp_root = targets["wp_root"]
    wp_config = targets["wp_config"]
    target_wp_root = targets["target_wp_root"]
    ssh_cmd_base = targets["ssh_cmd_base"]
    ssh_key = targets["ssh_key"]
    ssh_port = targets["ssh_port"]
    ssh_user = targets["ssh_user"]
    ssh_host = targets["ssh_host"]

    # 1. Backup target site
    print("\n[5] Đang thực hiện backup thư mục đích...")
    backup_folder = f"/var/www/{new_domain}/htdocs_backup_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    subprocess.run(ssh_cmd_base + [f"mv {target_wp_root} {backup_folder} && mkdir -p {target_wp_root}"])
    
    # 2. Rsync Source Code
    print("\n[6] Đang đồng bộ Source Code (Rsync)...")
    rsync_cmd = [
        "rsync", "-avzL",
        "--exclude=wp-content/cache/",
        "--exclude=*.log",
        "--exclude=wp-config.php",
        "--exclude=.user.ini",
        "-e", f"ssh -i {ssh_key} -p {ssh_port} -o StrictHostKeyChecking=no -o BatchMode=yes",
        f"{wp_root}/",
        f"{ssh_user}@{ssh_host}:{target_wp_root}/"
    ]
    subprocess.call(rsync_cmd)
    
    # 3. Synchronize Database
    sync_ok = perform_db_sync(wp_root, wp_config, target_wp_root, old_domain, new_domain, ssh_cmd_base, ssh_key, ssh_port, ssh_user, ssh_host)
    if not sync_ok:
        return
        
    # 4. Health check
    print("\n[11] Health Check sau Migrate...")
    res = subprocess.run(ssh_cmd_base + ["nginx -t"], capture_output=True, text=True)
    if "successful" in res.stderr or "successful" in res.stdout:
        print("   ✅ Nginx syntax: OK")
    else:
        print("   ⚠️ Lỗi cú pháp Nginx. Hãy kiểm tra lại.")
        
    res = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", f"https://{new_domain}"], capture_output=True, text=True)
    print(f"   ✅ HTTP Status Code ({new_domain}): {res.stdout.strip()}")
    
    print(f"\n🎉 HOÀN TẤT MIGRATE: \033[96m{old_domain}\033[0m -> \033[1;92m{new_domain}\033[0m")
    print(f"👉 Website mới đã sẵn sàng hoạt động tại: \033[1;92mhttps://{new_domain}\033[0m")
    print("   (Nếu domain đã trỏ DNS và cài SSL trước đó, website đã hoạt động ngay lập tức!)")


def cmd_site_migrate_db(args):
    old_domain = args.old.strip()
    new_domain = args.new.strip()
    
    targets = prepare_migration_targets(old_domain, new_domain, action_title="ĐỒNG BỘ LẠI DATABASE (CHỈ DB)")
    if not targets:
        return
        
    print("\n   ⚠️ CẢNH BÁO: Lệnh này sẽ xuất Database từ website nguồn, XÓA SẠCH Database hiện tại trên VPS đích và nạp bản mới vào.")
    print("   👉 Dữ liệu mã nguồn, theme, plugin và thư mục uploads ở VPS đích sẽ được GIỮ NGUYÊN.")
    ans = input("   Bạn có chắc chắn muốn tiến hành đồng bộ lại Database? [Y/n]: ").strip().lower()
    if ans == 'n':
        return
        
    wp_root = targets["wp_root"]
    wp_config = targets["wp_config"]
    target_wp_root = targets["target_wp_root"]
    ssh_cmd_base = targets["ssh_cmd_base"]
    ssh_key = targets["ssh_key"]
    ssh_port = targets["ssh_port"]
    ssh_user = targets["ssh_user"]
    ssh_host = targets["ssh_host"]

    sync_ok = perform_db_sync(wp_root, wp_config, target_wp_root, old_domain, new_domain, ssh_cmd_base, ssh_key, ssh_port, ssh_user, ssh_host)
    if not sync_ok:
        return

    # Health check
    res = subprocess.run(ssh_cmd_base + ["nginx -t"], capture_output=True, text=True)
    if "successful" in res.stderr or "successful" in res.stdout:
        print("   ✅ Nginx syntax: OK")
    else:
        print("   ⚠️ Lỗi cú pháp Nginx. Hãy kiểm tra lại.")
        
    res = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", f"https://{new_domain}"], capture_output=True, text=True)
    print(f"   ✅ HTTP Status Code ({new_domain}): {res.stdout.strip()}")

    print(f"\n🎉 HOÀN TẤT ĐỒNG BỘ DATABASE: \033[96m{old_domain}\033[0m -> \033[1;92m{new_domain}\033[0m")
    print(f"👉 Dữ liệu Database đã được cập nhật thành công, sạch sẽ và sẵn sàng hoạt động tại: \033[1;92mhttps://{new_domain}\033[0m")


def cmd_site_webp(args):
    domain = args.domain
    quality = getattr(args, 'quality', 82)
    
    wp_path = f"/var/www/{domain}/htdocs"
    if not os.path.exists(wp_path):
        log_error(f"Thư mục website {wp_path} không tồn tại trong /var/www/!")
        return
        
    print(f"\n--- BẮT ĐẦU CHUYỂN ĐỔI WEBP CHO WEBSITE: {domain} (Quality: {quality}) ---")
    
    # 1. Thử gọi lệnh WP-CLI của plugin MMe Core nếu đã cài đặt
    res = subprocess.run(["wp", "mme", "webp", f"--quality={quality}", f"--path={wp_path}", "--allow-root"])
    if res.returncode == 0:
        return
        
    log_info("Không tìm thấy lệnh 'wp mme webp' (plugin chưa bật hoặc chưa cập nhật), đang chạy tiến trình chuyển đổi độc lập qua wp eval-file...")
    
    php_code = """<?php
if (!function_exists('imagewebp')) {
    WP_CLI::error("Thư viện GD/imagewebp chưa được bật trên PHP server này.");
    return;
}
global $wpdb;
$quality = """ + str(quality) + """;
WP_CLI::log("Đang quét các ảnh JPEG/PNG trong Media Library...");
$attachments = $wpdb->get_results("SELECT ID, guid FROM {$wpdb->posts} WHERE post_type = 'attachment' AND post_mime_type IN ('image/jpeg', 'image/png')");
if (empty($attachments)) {
    WP_CLI::success("Không tìm thấy ảnh JPEG/PNG nào cần chuyển đổi!");
    return;
}
$total = count($attachments);
WP_CLI::log("Tìm thấy {$total} ảnh. Bắt đầu nén sang WebP...");
$progress = \\WP_CLI\\Utils\\make_progress_bar('Chuyển đổi WebP', $total);
$converted_count = 0;
$url_replacements = array();
$upload_dir = wp_upload_dir();
$base_dir = $upload_dir['basedir'];
foreach ($attachments as $att) {
    $file_path = get_attached_file($att->ID);
    if (empty($file_path) || !file_exists($file_path)) {
        $progress->tick();
        continue;
    }
    $mime = get_post_mime_type($att->ID);
    $img = null;
    if ($mime === 'image/jpeg') $img = @imagecreatefromjpeg($file_path);
    elseif ($mime === 'image/png') {
        $img = @imagecreatefrompng($file_path);
        if ($img) {
            imagepalettetotruecolor($img);
            imagealphablending($img, true);
            imagesavealpha($img, true);
        }
    }
    if (!$img) { $progress->tick(); continue; }
    $webp_path = preg_replace('/\\.(jpg|jpeg|png)$/i', '.webp', $file_path);
    if (imagewebp($img, $webp_path, $quality)) {
        imagedestroy($img);
        $new_rel = str_replace($base_dir . '/', '', $webp_path);
        $old_basename = wp_basename($file_path);
        $new_basename = wp_basename($webp_path);
        if ($old_basename !== $new_basename) $url_replacements[$old_basename] = $new_basename;
        @unlink($file_path);
        $meta = wp_get_attachment_metadata($att->ID);
        if (!empty($meta) && is_array($meta)) {
            if (!empty($meta['file'])) $meta['file'] = preg_replace('/\\.(jpg|jpeg|png)$/i', '.webp', $meta['file']);
            if (!empty($meta['sizes']) && is_array($meta['sizes'])) {
                $dir_path = dirname($file_path);
                foreach ($meta['sizes'] as $size => $sdata) {
                    if (!empty($sdata['file'])) {
                        $thumb_file = $dir_path . '/' . $sdata['file'];
                        if (file_exists($thumb_file)) {
                            $thumb_mime = isset($sdata['mime-type']) ? $sdata['mime-type'] : $mime;
                            $t_img = null;
                            if ($thumb_mime === 'image/jpeg' || preg_replace('/^.*\\./', '', $thumb_file) === 'jpg') $t_img = @imagecreatefromjpeg($thumb_file);
                            elseif ($thumb_mime === 'image/png' || preg_replace('/^.*\\./', '', $thumb_file) === 'png') {
                                $t_img = @imagecreatefrompng($thumb_file);
                                if ($t_img) { imagepalettetotruecolor($t_img); imagealphablending($t_img, true); imagesavealpha($t_img, true); }
                            }
                            if ($t_img) {
                                $t_webp = preg_replace('/\\.(jpg|jpeg|png)$/i', '.webp', $thumb_file);
                                if (imagewebp($t_img, $t_webp, $quality)) {
                                    imagedestroy($t_img);
                                    @unlink($thumb_file);
                                    $old_t_name = $sdata['file'];
                                    $new_t_name = wp_basename($t_webp);
                                    $meta['sizes'][$size]['file'] = $new_t_name;
                                    $meta['sizes'][$size]['mime-type'] = 'image/webp';
                                    if ($old_t_name !== $new_t_name) $url_replacements[$old_t_name] = $new_t_name;
                                } else imagedestroy($t_img);
                            }
                        }
                    }
                }
            }
            wp_update_attachment_metadata($att->ID, $meta);
        }
        $new_guid = preg_replace('/\\.(jpg|jpeg|png)$/i', '.webp', $att->guid);
        $wpdb->update($wpdb->posts, array('post_mime_type' => 'image/webp', 'guid' => $new_guid), array('ID' => $att->ID));
        update_post_meta($att->ID, '_wp_attached_file', $new_rel);
        $converted_count++;
    } else imagedestroy($img);
    $progress->tick();
}
$progress->finish();
WP_CLI::success("Đã nén thành công {$converted_count}/{$total} ảnh sang định dạng WebP!");
if (!empty($url_replacements)) {
    WP_CLI::log("Đang đồng bộ link ảnh (Search & Replace) trong Database bài viết và Elementor...");
    $sr_progress = \\WP_CLI\\Utils\\make_progress_bar('Đồng bộ link DB', count($url_replacements));
    $target_tables = "{$wpdb->posts} {$wpdb->postmeta} {$wpdb->options}";
    foreach ($url_replacements as $old_name => $new_name) {
        try { \\WP_CLI::runcommand("search-replace '{$old_name}' '{$new_name}' {$target_tables} --quiet", array('return' => true)); } catch (\\Exception $e) {}
        $sr_progress->tick();
    }
    $sr_progress->finish();
    WP_CLI::success("Đã cập nhật toàn bộ link ảnh trong Database!");
}
"""
    tmp_php = "/tmp/mme_convert_webp.php"
    with open(tmp_php, "w") as f:
        f.write(php_code)
    try:
        subprocess.run(["wp", "eval-file", tmp_php, f"--path={wp_path}", "--allow-root"])
    finally:
        if os.path.exists(tmp_php):
            os.remove(tmp_php)


def cmd_core(args):
    target_domain = getattr(args, "domain", None)
    
    if target_domain:
        log_info(f"Đang cài đặt WPMMe và MMeForm cho website {target_domain}...")
        domains = [target_domain]
    else:
        log_info("Đang cài đặt WPMMe và MMeForm cho tất cả các website trong /var/www/...")
        if not os.path.exists("/var/www"):
            log_error("Không tìm thấy thư mục /var/www/")
            return
            
        ignored_dirs = ["html", "22222", "default"]
        domains = [d for d in os.listdir("/var/www") if os.path.isdir(os.path.join("/var/www", d)) and d not in ignored_dirs]
    
    # Plugin URLs
    wpmme_url = "https://github.com/hoangmme/wpmme/archive/refs/heads/main.zip"
    mmeform_url = "https://github.com/hoangmme/mmeform/archive/refs/heads/main.zip"
    
    if not domains:
        log_info("Không tìm thấy website nào trong /var/www/")
        return
        
    success_count = 0
    
    for domain in domains:
        site_dir = f"/var/www/{domain}"
        htdocs_dir = f"{site_dir}/htdocs"
        
        if not os.path.exists(f"{htdocs_dir}/wp-config.php") and not os.path.exists(f"{site_dir}/wp-config.php"):
            print(f"[{domain}] Bỏ qua vì không phải mã nguồn WordPress.")
            continue
            
        print(f"\n--- ĐANG XỬ LÝ: {domain} ---")
        
        # Cài WPMMe
        print(f"[{domain}] Đang cài plugin WPMMe...")
        res_wpmme = subprocess.run([
            "wp", "plugin", "install", wpmme_url, "--activate", "--force",
            f"--path={htdocs_dir}", "--allow-root"
        ], capture_output=True, text=True)
        if res_wpmme.returncode != 0:
            print(f"[{domain}] ❌ Lỗi cài WPMMe: {res_wpmme.stderr.strip()}")
            
        # Cài MMeForm
        print(f"[{domain}] Đang cài plugin MMeForm...")
        res_mmeform = subprocess.run([
            "wp", "plugin", "install", mmeform_url, "--activate", "--force",
            f"--path={htdocs_dir}", "--allow-root"
        ], capture_output=True, text=True)
        if res_mmeform.returncode != 0:
            print(f"[{domain}] ❌ Lỗi cài MMeForm: {res_mmeform.stderr.strip()}")
            
        # Phân quyền
        print(f"[{domain}] Đang phân quyền (mme role) cho các plugin...")
        for p in ["wpmme", "mmeform"]:
            p_dir = f"{htdocs_dir}/wp-content/plugins/{p}"
            if os.path.exists(p_dir):
                fix_owner(domain, p_dir)
                subprocess.run(["find", p_dir, "-type", "d", "-exec", "chmod", "755", "{}", "+"])
                subprocess.run(["find", p_dir, "-type", "f", "-exec", "chmod", "644", "{}", "+"])
                
        print(f"[{domain}] ✅ Hoàn tất.")
        success_count += 1
        
    print("\n" + "="*50)
    log_info(f"Đã xử lý xong {success_count} website WordPress.")
    
    log_info("Đang dọn dẹp cache toàn máy chủ (wo clean --all)...")
    subprocess.run(["bash", "-lc", "wo clean --all"], capture_output=True)
    log_info("Hoàn tất lệnh mme core!")

def cmd_status(args):
    print("\n" + "\033[96m="*55 + "\033[0m")
    print("\033[1;92m   🔍 KIỂM TRA TRẠNG THÁI HỆ THỐNG MME TOOL & VPS\033[0m")
    print("\033[96m="*55 + "\033[0m\n")

    # 1. Phiên bản MMe Tool
    print("\033[1;33m[1] Phiên bản MMe CLI:\033[0m")
    print(f"  - Phiên bản hiện tại: \033[1;36mv{MME_VERSION}\033[0m")
    try:
        res = subprocess.run(["git", "ls-remote", "https://github.com/hoangmme/womme.git", "HEAD"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0 and res.stdout:
            remote_commit = res.stdout.strip().split()[0][:7]
            print(f"  - GitHub Remote HEAD: \033[90m{remote_commit}\033[0m")
            print("  - Trạng thái kết nối: \033[92m✅ Đã kết nối kho mã nguồn GitHub\033[0m")
        else:
            print("  - Trạng thái kết nối: \033[93m⚠️ Không thể kiểm tra Git Remote (Timeout hoặc mất mạng)\033[0m")
    except Exception:
        print("  - Trạng thái kết nối: \033[93m⚠️ Không thể kiểm tra Git Remote\033[0m")

    # 2. Trạng thái Webhook Daemon (womme-daemon.service)
    print("\n\033[1;33m[2] Trạng thái Dịch vụ Webhook Daemon (womme-daemon):\033[0m")
    daemon_active = False
    try:
        res = subprocess.run(["systemctl", "is-active", "womme-daemon"], capture_output=True, text=True)
        status_text = res.stdout.strip()
        if status_text == "active":
            daemon_active = True
            print("  - Dịch vụ: \033[92m● Đang chạy (Active / Lắng nghe port 8989)\033[0m")
        else:
            print(f"  - Dịch vụ: \033[91m● ĐÃ DỪNG ({status_text if status_text else 'inactive'})\033[0m")
    except FileNotFoundError:
        print("  - Dịch vụ: \033[90m(Không tìm thấy systemctl trên môi trường này)\033[0m")
    except Exception as e:
        print(f"  - Dịch vụ: \033[91m● Lỗi kiểm tra: {e}\033[0m")

    if not daemon_active:
        print("  \033[91m⚠️ CẢNH BÁO: Webhook Daemon chưa chạy! Webhook GitHub sẽ không kích hoạt tự động được.\033[0m")
        print("  \033[96m👉 Cách khởi động lại:\033[0m")
        print("     \033[1;37msystemctl restart womme-daemon\033[0m")
        print("     \033[1;37msystemctl status womme-daemon\033[0m  (xem log chi tiết)")
        print("     \033[1;37msystemctl enable womme-daemon\033[0m  (bật tự khởi động cùng VPS)")

    # 3. Trạng thái Nginx & WordOps
    print("\n\033[1;33m[3] Trạng thái Máy chủ Web (Nginx):\033[0m")
    try:
        res = subprocess.run(["systemctl", "is-active", "nginx"], capture_output=True, text=True)
        if res.stdout.strip() == "active":
            print("  - Nginx:   \033[92m● Đang hoạt động (Active)\033[0m")
        else:
            print(f"  - Nginx:   \033[91m● ĐÃ DỪNG ({res.stdout.strip()})\033[0m -> Gõ `wo stack restart --nginx`")
    except Exception:
        print("  - Nginx:   \033[90m(Không thể kiểm tra)\033[0m")

    # 4. Trạng thái SSH Key Deploy
    print("\n\033[1;33m[4] Trạng thái SSH Key Deploy (GitHub/GitLab):\033[0m")
    pub_key_path = "/root/.ssh/id_ed25519.pub"
    if os.path.exists(pub_key_path):
        print("  - SSH Key: \033[92m✅ Đã khởi tạo (/root/.ssh/id_ed25519.pub)\033[0m")
        try:
            res = subprocess.run(["ssh", "-T", "-o", "StrictHostKeyChecking=no", "-i", "/root/.ssh/id_ed25519", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", "git@github.com"], capture_output=True, text=True)
            if "successfully authenticated" in res.stdout or "successfully authenticated" in res.stderr:
                print("  - GitHub Auth: \033[92m✅ Kết nối & xác thực thành công\033[0m")
            else:
                print("  - GitHub Auth: \033[93m⚠️ Chưa add Deploy Key lên GitHub hoặc chưa có repo cấp quyền\033[0m")
        except Exception:
            pass
    else:
        print("  - SSH Key: \033[91m❌ Chưa tạo SSH Key\033[0m (Gõ `mme deploy add <domain>` để tự tạo)")

    # 5. Tổng quan Auto Deploy
    config = load_config()
    print("\n\033[1;33m[5] Tổng quan Auto Deploy:\033[0m")
    if config:
        total_domains = len(config)
        total_jobs = sum(len(v) if isinstance(v, list) else 1 for v in config.values())
        print(f"  - Đang quản lý: \033[1;36m{total_domains}\033[0m domain (\033[1;36m{total_jobs}\033[0m job auto deploy)")
        print("  - Gõ \033[96mmme deploy list\033[0m để xem chi tiết từng website.")
    else:
        print("  - Chưa có domain nào được cấu hình deploy. Gõ \033[96mmme deploy add <domain>\033[0m để thêm mới.")

    # 6. Mỗi site một user
    print("\n\033[1;33m[6] Cô lập site (mỗi site một user Linux):\033[0m")
    sites, unknown = list_php_sites()
    shared = []
    for d in sites:
        info = isolated_site(d)
        if info:
            print(f"  - {d}: \033[92m✅ {info['user']}\033[0m{' (code đã khóa)' if info.get('locked') else ''}")
        else:
            shared.append(d)
            print(f"  - {d}: \033[91m❌ www-data (dùng chung)\033[0m")
    for d in unknown:
        print(f"  - {d}: \033[93m⚠️ không nhận ra phiên bản PHP\033[0m")
    if shared:
        print("  \033[91m⚠️ Một site dùng chung bị hack thì các site dùng chung khác cũng bị ghi/xóa được.\033[0m")
        print("  👉 Khắc phục: \033[96mmme site isolate all\033[0m")
    print(f"  - Tự động cô lập site mới: {'✅ đang bật' if isolate_timer_active() else 'đang tắt (mme site isolate-auto on)'}")

    print("\n" + "\033[96m="*55 + "\033[0m")
    print(" \033[90mGõ `mme update` để nâng cấp tool lên phiên bản mới nhất từ GitHub.\033[0m")
    print("\033[96m="*55 + "\033[0m\n")

def cmd_update(args):
    log_info("Đang cập nhật MMe CLI Tool lên phiên bản mới nhất từ GitHub...")
    cmd = "curl -sL -H 'Cache-Control: no-cache' \"https://raw.githubusercontent.com/hoangmme/womme/main/install.sh?v=$(date +%s%N)\" | bash"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0:
        log_info("Đã cập nhật thành công!")
        print(result.stdout)
    else:
        log_error(f"Lỗi khi cập nhật:\n{result.stderr}")

def cmd_db(args):
    log_info("Đang mở file cấu hình MySQL (/etc/mysql/conf.d/my.cnf)...")
    subprocess.run(["nano", "/etc/mysql/conf.d/my.cnf"])
    log_info("Ghi nhớ chạy lệnh `wo stack reload --mysql` hoặc `systemctl restart mariadb` để áp dụng cấu hình mới.")


def cmd_port(args):
    port = args.port
    if not port.isdigit() or not (1 <= int(port) <= 65535):
        log_error("Port không hợp lệ. Vui lòng nhập số từ 1 - 65535.")
        return
        
    print(f"\n--- THAY ĐỔI PORT SSH SANG {port} ---")
    
    sshd_config = "/etc/ssh/sshd_config"
    if not os.path.exists(sshd_config):
        log_error(f"Không tìm thấy file cấu hình {sshd_config}")
        return
        
    # Sửa cấu hình
    log_info("Đang cập nhật /etc/ssh/sshd_config...")
    with open(sshd_config, "r") as f:
        lines = f.readlines()
        
    port_updated = False
    for i, line in enumerate(lines):
        if line.strip().startswith("Port ") or line.strip().startswith("#Port "):
            lines[i] = f"Port {port}\n"
            port_updated = True
            
    if not port_updated:
        lines.append(f"\nPort {port}\n")
        
    with open(sshd_config, "w") as f:
        f.writelines(lines)
        
    import subprocess
    # Mở port UFW
    log_info(f"Đang mở port {port}/tcp trên UFW firewall...")
    subprocess.run(["ufw", "allow", f"{port}/tcp"], capture_output=True)
    subprocess.run(["ufw", "reload"], capture_output=True)
    
    # Restart SSH
    log_info("Đang khởi động lại dịch vụ SSH...")
    subprocess.run(["systemctl", "restart", "ssh"], capture_output=True)
    subprocess.run(["systemctl", "restart", "sshd"], capture_output=True)
    
    print("\n✅ Đã thay đổi port SSH thành công!")
    print("\033[93m⚠️ QUAN TRỌNG: KHÔNG ĐƯỢC ĐÓNG TERMINAL NÀY!\033[0m")
    print(f"1. Hãy mở một tab terminal MỚI và thử kết nối lại với port mới:")
    print(f"   \033[96mssh -p {port} root@<IP_VPS_CỦA_BẠN>\033[0m")
    print(f"2. NẾU BẠN VÀO ĐƯỢC THÀNH CÔNG ở tab mới, bạn có thể xóa port 22 cũ bằng lệnh:")
    print(f"   \033[96mufw delete allow 22/tcp\033[0m")

def cmd_copy(args):
    source_dir = args.source.rstrip("/")
    dest_dir = args.dest
    
    if not os.path.exists(source_dir):
        log_error(f"Đường dẫn nguồn {source_dir} không tồn tại!")
        return
        
    print("\\n" + "="*64)
    print(f" BẠN ĐANG CHUẨN BỊ COPY THƯ MỤC SANG VPS MỚI")
    print(f" Nguồn: {source_dir}")
    print(f" Đích:  {dest_dir}")
    print("="*64)
    
    conn_str = ""
    while not conn_str:
        conn_str = input("Nhập thông tin VPS đích (VD: root@103.110.87.69:22 hoặc chỉ nhập IP): ").strip()
        if not conn_str:
            print("  Vui lòng không để trống!")
        
    user = "root"
    port = "22"
    ip = conn_str
    
    if "@" in ip:
        user, ip = ip.split("@", 1)
    if ":" in ip:
        ip, port = ip.split(":", 1)

    # Đảm bảo có SSH key
    ensure_ssh_key(show_deploy_info=False)
    
    pub_key_path = "/root/.ssh/id_ed25519.pub"
    if not os.path.exists(pub_key_path):
        pub_key_path = "/root/.ssh/id_rsa.pub"
        
    with open(pub_key_path, "r") as f:
        pub_key = f.read().strip()
        
    # Kiểm tra xem có SSH được luôn chưa
    test_ssh = ["ssh", "-p", port, "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-i", "/root/.ssh/id_ed25519", f"{user}@{ip}", "echo SSH_OK"]
    res_test = subprocess.run(test_ssh, capture_output=True, text=True)
    
    if "SSH_OK" not in res_test.stdout:
        print("\\n" + "="*64)
        print(" BƯỚC 1: CẤP QUYỀN Ở VPS ĐÍCH")
        print("="*64)
        print(f"Bạn hãy mở một phần mềm SSH mới, đăng nhập vào VPS đích ({ip})")
        print("sau đó copy và dán đoạn lệnh dưới đây vào rồi nhấn Enter:")
        print(f"\\n\\nmkdir -p ~/.ssh && chmod 700 ~/.ssh && echo '{pub_key}' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys\\n\\n")
        print("="*64)
        
        input("BƯỚC 2: Sau khi đã chạy lệnh trên ở VPS đích, hãy nhấn Enter tại đây để tiếp tục...")
    else:
        log_info(f"Đã kết nối được SSH tới {ip} (bỏ qua bước cấp quyền).")
    
    log_info(f"Đang kiểm tra kết nối và tạo thư mục đích tại {user}@{ip}...")
    mkdir_cmd = ["ssh", "-p", port, "-o", "StrictHostKeyChecking=no", "-i", "/root/.ssh/id_ed25519", f"{user}@{ip}", f"mkdir -p {dest_dir}"]
    res = subprocess.run(mkdir_cmd)
    if res.returncode != 0:
        log_error("Lỗi kết nối SSH đến VPS đích. Bạn đã chạy lệnh cấp quyền ở VPS đích chưa?")
        return

    log_info(f"Đang bắt đầu chuyển dữ liệu (Tốc độ phụ thuộc vào mạng)...")
    
    # Xử lý phân biệt file và thư mục
    rsync_source = source_dir
    if os.path.isdir(source_dir):
        rsync_source += "/" # Chỉ copy nội dung, không tạo thêm thư mục cha lồng nhau
        
    rsync_cmd = [
        "rsync", "-avzL", "--progress",
        "-e", f"ssh -p {port} -o StrictHostKeyChecking=no -i /root/.ssh/id_ed25519",
        rsync_source,
        f"{user}@{ip}:{dest_dir}"
    ]
    
    try:
        res = subprocess.run(rsync_cmd)
        if res.returncode == 0:
            log_info("✅ Quá trình copy đã hoàn tất xuất sắc!")
        else:
            log_error(f"Quá trình copy bị lỗi (Mã lỗi rsync: {res.returncode}). Vui lòng kiểm tra lại log bên trên.")
    except Exception as e:
        log_error(f"Lỗi hệ thống khi chạy rsync: {str(e)}")

def main():
    if len(sys.argv) == 1 or (len(sys.argv) == 2 and sys.argv[1] in ["-h", "--help"]):
        print(CUSTOM_HELP.strip())
        sys.exit(0)

    parser = argparse.ArgumentParser(prog="mme", description="WordOps MMe CLI Tool - Trợ lý vận hành siêu tốc")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # --- db ---
    core_parser = subparsers.add_parser("core", help="Cài đặt WPMMe & MMeForm cho một hoặc toàn bộ website")
    core_parser.add_argument("domain", nargs="?", help="Tên miền (VD: mme.vn) - Nếu để trống sẽ cài cho tất cả web")
    core_parser.set_defaults(func=cmd_core)
    
    # --- db ---
    db_parser = subparsers.add_parser("db", help="Mở trình soạn thảo sửa cấu hình MySQL")
    db_parser.set_defaults(func=cmd_db)
    
    # --- update ---
    update_parser = subparsers.add_parser("update", help="Cập nhật MMe CLI Tool lên phiên bản mới nhất")
    update_parser.set_defaults(func=cmd_update)
    
    # --- status ---
    status_parser = subparsers.add_parser("status", help="Kiểm tra trạng thái hoạt động của MMe Tool & VPS")
    status_parser.set_defaults(func=cmd_status)
    
    # --- role ---
    role_parser = subparsers.add_parser("role", help="Tự động cấp quyền 644/755 đúng user của site cho thư mục hiện tại")
    role_parser.set_defaults(func=cmd_role)
    
    # --- port ---
    port_parser = subparsers.add_parser("port", help="Thay đổi port SSH của VPS")
    port_parser.add_argument("port", help="Số port mới (VD: 2222)")
    port_parser.set_defaults(func=cmd_port)

    # --- copy ---
    copy_parser = subparsers.add_parser("copy", help="Sao chép thư mục sang VPS khác qua rsync")
    copy_parser.add_argument("source", help="Đường dẫn thư mục gốc (VD: /var/www/abc)")
    copy_parser.add_argument("dest", help="Đường dẫn thư mục đích trên VPS mới (VD: /var/www/xyz)")
    copy_parser.set_defaults(func=cmd_copy)
    
    # --- deploy ---
    deploy_parser = subparsers.add_parser("deploy", help="Quản lý Git Auto Deploy")
    deploy_sub = deploy_parser.add_subparsers(dest="deploy_cmd", required=True)
    
    # deploy add
    deploy_add = deploy_sub.add_parser("add", help="Thêm cấu hình auto deploy cho domain")
    deploy_add.add_argument("domain", help="Tên miền (VD: mme.vn)")
    deploy_add.add_argument("--repo", required=False, default=None, help="Git repo URL")
    deploy_add.add_argument("--branch", default="", help="Branch (Mặc định: Tự động lấy branch chính của repo)")
    deploy_add.add_argument("--path", default="", help="Đường dẫn lưu code (mặc định: root htdocs)")
    deploy_add.add_argument("--build", default="", help="Lệnh build (VD: npm run build)")
    deploy_add.set_defaults(func=cmd_deploy_add)

    # deploy setup (alias)
    deploy_setup = deploy_sub.add_parser("setup", help=argparse.SUPPRESS)
    deploy_setup.add_argument("domain", help="Tên miền (VD: mme.vn)")
    deploy_setup.add_argument("--repo", required=False, default=None)
    deploy_setup.add_argument("--branch", default="")
    deploy_setup.add_argument("--path", default="")
    deploy_setup.add_argument("--build", default="")
    deploy_setup.set_defaults(func=cmd_deploy_add)
    
    # deploy edit
    deploy_edit = deploy_sub.add_parser("edit", help="Sửa cấu hình deploy hiện tại")
    deploy_edit.add_argument("domain", help="Tên miền (VD: mme.vn)")
    deploy_edit.set_defaults(func=cmd_deploy_edit)
    
    # deploy list
    deploy_list = deploy_sub.add_parser("list", help="Danh sách cấu hình deploy")
    deploy_list.set_defaults(func=cmd_deploy_list)
    
    # deploy pull
    deploy_pull = deploy_sub.add_parser("pull", help="Chạy deploy thủ công")
    deploy_pull.add_argument("domain", help="Tên miền")
    deploy_pull.set_defaults(func=cmd_deploy_pull)
    
    # deploy rollback
    deploy_rollback = deploy_sub.add_parser("rollback", help="Khôi phục code bản trước đó")
    deploy_rollback.add_argument("domain", help="Tên miền")
    deploy_rollback.add_argument("target", nargs="?", default=None, help="Mã timestamp bản release cần rollback (tùy chọn)")
    deploy_rollback.set_defaults(func=cmd_deploy_rollback)
    
    # deploy logs
    deploy_logs = deploy_sub.add_parser("logs", help="Xem nhật ký deploy")
    deploy_logs.add_argument("domain", help="Tên miền")
    deploy_logs.set_defaults(func=cmd_deploy_logs)
    
    # deploy secret
    deploy_secret = deploy_sub.add_parser("secret", help="Xem / tạo secret cho webhook")
    deploy_secret.add_argument("domain", help="Tên miền")
    deploy_secret.add_argument("--new", action="store_true", help="Tạo secret mới thay cho secret đang dùng")
    deploy_secret.set_defaults(func=cmd_deploy_secret)
    
    # deploy delete
    deploy_delete = deploy_sub.add_parser("delete", help="Xóa cấu hình deploy")
    deploy_delete.add_argument("domain", nargs="?", default=None, help="Tên miền (bỏ trống để chọn danh sách, hoặc 'all' để xóa hết)")
    deploy_delete.set_defaults(func=cmd_deploy_delete)
    
    # --- site ---
    site_parser = subparsers.add_parser("site", help="Quản lý website (bảo trì, nhân bản)")
    site_sub = site_parser.add_subparsers(dest="site_cmd", required=True)
    
    # site pause
    site_pause = site_sub.add_parser("pause", help="Bật chế độ bảo trì")
    site_pause.add_argument("domain", help="Tên miền")
    site_pause.set_defaults(func=cmd_site_pause)
    
    # site start
    site_start = site_sub.add_parser("start", help="Tắt chế độ bảo trì")
    site_start.add_argument("domain", help="Tên miền")
    site_start.set_defaults(func=cmd_site_start)
    
    # site lockon
    site_lockon = site_sub.add_parser("lockon", help="Bật khóa bảo mật site")
    site_lockon.add_argument("domain", help="Tên miền")
    site_lockon.set_defaults(func=cmd_site_lockon)
    
    # site lockoff
    site_lockoff = site_sub.add_parser("lockoff", help="Tắt khóa bảo mật site")
    site_lockoff.add_argument("domain", help="Tên miền")
    site_lockoff.set_defaults(func=cmd_site_lockoff)
    
    # site isolate / unisolate / isolate-auto
    site_isolate = site_sub.add_parser("isolate", help="Cho mỗi site chạy bằng user Linux riêng")
    site_isolate.add_argument("domain", help="Tên miền, hoặc 'all' cho mọi site")
    site_isolate.add_argument("--lock", action="store_true", help="Code thuộc root, PHP chỉ ghi được uploads/cache (không cập nhật plugin từ wp-admin được nữa)")
    site_isolate.add_argument("--writable", help="Khi --lock: thư mục PHP được ghi thêm, tính từ htdocs, cách nhau bằng dấu phẩy")
    site_isolate.add_argument("--allow-exec", action="store_true", help="Cho PHP gọi lệnh hệ thống (exec, proc_open...)")
    site_isolate.add_argument("--children", type=int, help="Số tiến trình PHP tối đa của site (mặc định 20)")
    site_isolate.add_argument("--auto", action="store_true", help=argparse.SUPPRESS)
    site_isolate.set_defaults(func=cmd_site_isolate)

    site_unisolate = site_sub.add_parser("unisolate", help="Trả site về chạy chung bằng www-data")
    site_unisolate.add_argument("domain", help="Tên miền")
    site_unisolate.set_defaults(func=cmd_site_unisolate)

    site_isolate_auto = site_sub.add_parser("isolate-auto", help="Tự động cô lập site mới mỗi 5 phút")
    site_isolate_auto.add_argument("mode", choices=["on", "off"])
    site_isolate_auto.set_defaults(func=cmd_site_isolate_auto)

    # site clone
    site_clone = site_sub.add_parser("clone", help="Nhân bản dữ liệu website (Source + DB)")
    site_clone.add_argument("old_domain", help="Đường dẫn/Tên miền gốc")
    site_clone.add_argument("new_domain", help="Đường dẫn/Tên miền mới (phải được tạo sẵn)")
    site_clone.add_argument("--force", action="store_true", help="Ghi đè dữ liệu lên site đích mà không cần cảnh báo")
    site_clone.set_defaults(func=cmd_site_clone)
    
    # site rename
    site_rename = site_sub.add_parser("rename", help="Đổi tên miền website (0 bytes disk)")
    site_rename.add_argument("old", help="Tên miền cũ (VD: old.com)")
    site_rename.add_argument("new", help="Tên miền mới (VD: new.com)")
    site_rename.add_argument("--le", action="store_true", help="Cài đặt luôn SSL cho site mới")
    site_rename.add_argument("--force", action="store_true", help="Ép buộc chạy lệnh bỏ qua cảnh báo")
    site_rename.set_defaults(func=cmd_site_rename)
    
    # site copy
    site_copy = site_sub.add_parser("copy", help="Copy trực tiếp website sang VPS khác (Source + DB)")
    site_copy.add_argument("source", help="Đường dẫn thư mục gốc ở VPS hiện tại (VD: /home/web/public_html)")
    site_copy.add_argument("dest", help="Đường dẫn thư mục đích ở VPS mới (VD: /var/www/web/htdocs)")
    site_copy.set_defaults(func=cmd_site_copy)
    
    # site migrate
    site_migrate = site_sub.add_parser("migrate", help="Di chuyển toàn bộ website sang VPS mới")
    site_migrate.add_argument("old", help="Tên miền cũ (VD: old.com)")
    site_migrate.add_argument("new", help="Tên miền mới (VD: new.com)")
    site_migrate.add_argument("--db-only", action="store_true", help="Chỉ chuyển/đồng bộ Database, bỏ qua mã nguồn")
    site_migrate.set_defaults(func=cmd_site_migrate)

    # site migrate-db (aliases: db-import, db-sync)
    site_migratedb = site_sub.add_parser("migrate-db", aliases=["db-import", "db-sync"], help="Chỉ chuyển/đồng bộ Database từ website cũ sang website mới")
    site_migratedb.add_argument("old", help="Tên miền cũ (VD: old.com)")
    site_migratedb.add_argument("new", help="Tên miền mới (VD: new.com)")
    site_migratedb.set_defaults(func=cmd_site_migrate_db)

    # site webp
    site_webp = site_sub.add_parser("webp", help="Chuyển toàn bộ ảnh JPEG/PNG sang WebP và đồng bộ DB")
    site_webp.add_argument("domain", help="Tên miền website")
    site_webp.add_argument("--quality", type=int, default=82, help="Chất lượng nén WebP (1-100), mặc định 82")
    site_webp.set_defaults(func=cmd_site_webp)


    
    
    # Phân tích lệnh
    try:
        args = parser.parse_args()
        args.func(args)
    except SystemExit as e:
        sys.exit(e.code)

    except Exception as e:
        import traceback
        log_error(f"Lỗi thực thi lệnh: {e}")
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
