# WordOps MMe Plugin (womme)

Plugin mở rộng chuyên nghiệp dành cho [WordOps](https://wordops.net/), hỗ trợ tự động hóa hệ thống CI/CD (Git Auto Deploy) theo chuẩn Zero-Downtime, cùng với các tính năng hữu ích khác.

## Bảng tính năng chính

- **Zero-Downtime Deploy**: Kiến trúc Symlink chuyên nghiệp (`releases`, `shared`, `current`).
- **Webhook Daemon**: Chạy ngầm bằng Python Systemd, bảo mật bằng GitHub/GitLab Signature.
- **Rollback siêu tốc**: Khôi phục lại bản release trước đó chỉ trong 1 giây.
- **Auto Release Retention**: Tự động dọn dẹp, chỉ giữ lại 5 bản release gần nhất.
- **Auto SSH Deploy Key**: Tự sinh Public Key dán thẳng vào Github.
- **Build Command**: Tự động chạy lệnh (npm, composer) sau khi kéo code.
- **Smart Permission**: Tự nhận diện đúng User sở hữu WordOps Site để chown.
- **Cô lập site**: Mỗi site một user Linux và pool PHP riêng, một site bị hack không ghi/xóa được site khác.
- **Manual Deploy**: Hỗ trợ chạy lệnh thủ công nếu không muốn xài Webhook.
- **Nginx Proxy**: Tạo Webhook endpoint HTTPS xịn xò qua proxy nội bộ.

---

## 🚀 Cài đặt (Chỉ 1 dòng lệnh)

Yêu cầu chạy dưới quyền **root** trên máy chủ đã cài đặt WordOps:

```bash
curl -sL https://raw.githubusercontent.com/hoangmme/womme/main/install.sh | sudo bash
```
*(Script sẽ tự kéo source code, cài plugin, dựng Systemd Daemon và báo hoàn tất)*

## 💡 Thiết lập Github Webhook

Thay vì phải tạo riêng một Subdomain Proxy phức tạp, bạn chỉ cần cài plugin WPMMe của chúng tôi lên website, nó sẽ đóng vai trò như một điểm cầu nối (Bridge) an toàn:

1. Cài đặt plugin WPMMe vào trang web:
```bash
mme site wpmme domain.com
```

2. Vào Github > Settings > Webhooks > Add webhook, nhập:
- **Payload URL**: `https://domain.com/mme-webhook`
- **Content type**: `application/json`
- **Secret**: chuỗi in ra khi chạy `mme deploy add`, hoặc xem lại bằng `mme deploy secret domain.com`

Webhook thiếu hoặc sai secret bị từ chối (GitHub hiện mã 401). Cấu hình tạo trước bản 1.3.2 chưa có secret, webhook vẫn
chạy như cũ nhưng ai cũng gọi được: chạy `mme deploy secret domain.com` rồi dán secret vào GitHub ngay sau đó.
Nhiều site dùng chung một repo thì dùng chung một secret. Đổi secret: thêm `--new`.

Từ bản 1.3.2 daemon chỉ nghe ở `127.0.0.1:8989`, webhook phải đi qua `https://domain.com/mme-webhook`. Webhook nào còn trỏ
thẳng `http://IP:8989/...` thì sửa lại URL, hoặc đặt `Environment=MME_WEBHOOK_HOST=0.0.0.0` cho `womme-daemon.service`.

*(Plugin sẽ nhận tín hiệu mã hóa từ Github và âm thầm kích hoạt tiến trình Deploy của Server mà không gây nặng web).*

---

## 🛠 Cách sử dụng CLI

### 1. Thêm cấu hình Auto Deploy (`add`)
Cấu hình một domain để tự động nhận code mỗi khi push lên Git. Có thể chọn đường dẫn là toàn bộ site (`/`) hoặc chỉ 1 thư mục theme/plugin:

```bash
mme deploy add domain.com
```
Lệnh này sẽ hỏi bạn URL của Git Repository, nhánh (branch), và đường dẫn cần triển khai (tự động nhận diện Theme/Plugin từ tên repo và bảo vệ website WordPress không bị ghi đè nhầm).

### 2. Kích hoạt triển khai (Deploy) thủ công
Bạn có thể tự tay tải code mới nhất về server mà không cần đợi webhook bằng lệnh:
```bash
mme deploy pull domain.com
```

### 3. Sửa cấu hình Deploy (`edit`)
Nếu bạn nhập sai hoặc muốn đổi repo/branch, sử dụng lệnh:
```bash
mme deploy edit mme.vn
```

### 4. Xem danh sách (`list`)
```bash
mme deploy list
```

### 5. Xem nhật ký Deploy (`logs`)
```bash
mme deploy logs mme.vn
```

### 6. Rollback khẩn cấp (`rollback`)
Trong trường hợp bản code mới bị lỗi sập site, gõ lệnh này để trỏ symlink lùi về bản release liền kề trước đó:
```bash
mme deploy rollback mme.vn
```

### 7. Xóa cấu hình Deploy (`delete`)
Xóa cấu hình Git Auto Deploy của một domain hoặc toàn bộ hệ thống:
```bash
mme deploy delete domain.com
```
*(Nếu bạn gõ `mme deploy delete` mà không kèm tên miền, công cụ sẽ hiển thị danh sách đánh số để bạn chọn domain cần xóa, hoặc chọn xóa tất cả. Ngoài ra hệ thống sẽ hỗ trợ tự động gỡ Symlink để giữ lại code hiện tại thành thư mục thực và dọn dẹp các bản release cũ).*

---

## 🛠 Tính năng bổ trợ

### 1. Fix quyền file/folder cấp tốc (`role`)
Phân quyền tự động 644 cho file, 755 cho thư mục và đổi chủ sở hữu toàn bộ thành `www-data:www-data` cho thư mục hiện tại (bao gồm cả thư mục con). Site đã cô lập (mục 12) sẽ được trả về đúng user riêng của nó. Rất tiện khi bạn lỡ tay up file qua root SFTP.
```bash
cd /var/www/domain.com/htdocs
mme role
```

### 2. Bật/Tắt chế độ bảo trì (`pause` / `start`)
Chỉ với một dòng lệnh, toàn bộ traffic truy cập vào website sẽ ngay lập tức được chuyển hướng sang giao diện bảo trì cực kỳ chuyên nghiệp (kèm mã HTTP 503 chuẩn SEO) mà không làm ảnh hưởng đến mã nguồn gốc.
```bash
mme site pause domain.com
```
Khi nâng cấp hoặc sửa lỗi xong, để mở lại website bình thường:
```bash
mme site start domain.com
```

### 3. Nhân bản Site (`clone`)
Lệnh này cho phép nhân bản nguyên vẹn một site sang domain mới ngay trên cùng server:
```bash
mme site clone old-domain.com new-domain.com --le --force
```

### 4. Cài đặt plugin WPMMe (`site wpmme`)
```bash
mme site wpmme mme.vn
```
Lệnh này sẽ tự động tải file zip mới nhất từ Github WPMMe và cài đè vào site, đồng thời tự sửa lỗi phân quyền `mme role`.

### 5. Cài nhanh Theme WPMMe (`thememme`)
```bash
mme site thememme mme.vn
```
Tương tự như plugin, lệnh này sẽ cài tự động Theme từ Github (hoangmme/thememme) vào site và phân quyền.

### 6. Đổi tên miền không tốn dung lượng (`rename`)
Chuyển website từ domain cũ sang domain mới với công nghệ "Instant Move" (0 bytes dung lượng data, không cần copy file hay export DB):
```bash
mme site rename old.com new.com
```

### 7. Copy file sang máy chủ (VPS) khác cực nhanh (`copy`)
Lệnh này giúp bạn chuyển một thư mục bất kỳ từ VPS hiện tại sang VPS mới thông qua đường truyền nội bộ SSH (rsync) một cách bảo mật tuyệt đối (Tự động thiết lập SSH Key):
```bash
mme copy /var/www/domain.com/htdocs /var/www/newdomain.com/htdocs
```
Hệ thống sẽ hướng dẫn bạn từng bước cách cấp quyền ở VPS mới và tự động chạy tiến trình copy siêu mượt mà.

### 8. Đổi port SSH an toàn (`port`)
Đổi port SSH từ 22 sang một port khác (vd: 2222) cực kỳ an toàn vì tool sẽ tự động cấu hình lại firewall UFW và SSH Service:
```bash
mme port 2222
```

### 9. Di chuyển website sang máy chủ khác (`migrate` & `migrate-db`)
Lệnh này là một "CI/CD thu nhỏ" giúp bạn di chuyển website từ VPS cũ sang VPS mới cực kỳ an toàn (sử dụng gzip stream database để tiết kiệm dung lượng, tự động phát hiện và đồng bộ table_prefix, dọn sạch DB đích tránh lẫn bảng cũ, tự động fix usermeta capabilities, tạm tắt plugin bảo mật/2FA tránh khóa login và hỗ trợ đổi mật khẩu Admin trực tiếp):

- **Di chuyển toàn bộ website (Source code + Database):**
```bash
mme site migrate old-domain.com new-domain.com
```

- **Chỉ đồng bộ/nạp lại Database (giữ nguyên mã nguồn htdocs ở VPS đích):**
```bash
mme site migrate-db old-domain.com new-domain.com
# hoặc dùng bí danh:
mme site db-import old-domain.com new-domain.com
```
Làm theo các bước hiện ra trên màn hình để chuyển dữ liệu mà không lo bị ngắt kết nối, lỗi phân quyền hay lỗi lệch table_prefix.

### 10. Kiểm tra trạng thái hệ thống (`status`)
Kiểm tra sức khỏe hệ thống, phiên bản MMe CLI, trạng thái dịch vụ Webhook Daemon (`womme-daemon`), Nginx, kết nối SSH Deploy Key và tổng quan auto-deploy:
```bash
mme status
```
*(Nếu dịch vụ Webhook Daemon bị tắt hoặc gặp lỗi, lệnh sẽ lập tức cảnh báo và hướng dẫn lệnh restart cụ thể).*

### 11. Cập nhật MMe CLI Tool (`update`)
Cập nhật công cụ `mme` trên server của bạn lên phiên bản mới nhất từ Github:
```bash
mme update
```

### 12. Cô lập site: mỗi site một user Linux (`isolate`)
Mặc định WordOps chạy mọi site bằng `www-data`, nên lọt vào một site là ghi/xóa được tất cả site trên VPS. Lệnh này cho mỗi site một user và một pool PHP-FPM riêng:
```bash
mme site isolate domain.com      # một site
mme site isolate all             # mọi site PHP trên VPS
mme site isolate-auto on         # mỗi 5 phút: tự cô lập site mới, sửa lại nếu WordOps ghi đè
mme status                       # xem site nào còn dùng chung www-data
```
- Site vẫn chạy trong lúc chuyển. Nếu trang chủ trả lỗi 5xx sau khi chuyển, lệnh tự trả site về như cũ.
- `clone` và `rename` từ một site đã cô lập thì site mới cũng được cô lập.
- Cron của site đang chạy bằng `www-data` (crontab root, crontab www-data, `/etc/cron.d`) được đổi sang user riêng, kể cả cron thêm sau nếu đã bật `isolate-auto`. Bản cũ lưu ở `/root/backups/mme-cron-*`. Cron dùng chung nhiều site, cron `chown` và script riêng chỉ được báo ra để bạn tự xem.
- PHP của site không gọi được lệnh hệ thống (`exec`, `proc_open`...). Site nào cần thì thêm `--allow-exec`.
- `--children 40` đổi số tiến trình PHP tối đa của site (mặc định 20).
- Trả về `www-data`: `mme site unisolate domain.com`

**Khóa luôn code (`--lock`)**: chỉ cô lập thì mã độc vẫn sửa/xóa được code của chính site đó. Thêm `--lock` (hoặc chạy `mme site lockon` trên site đã cô lập) để code thuộc về root, PHP chỉ còn ghi được `uploads`, `cache`... Khi khóa, không cài/cập nhật plugin từ wp-admin được; chạy `mme site lockoff domain.com` để mở.
```bash
mme site isolate domain.com --lock --writable wp-content/thu-muc-khac
```

**Giới hạn**: ảnh trong `uploads` của chính site bị hack vẫn có thể bị xóa, nên luôn cần bản sao lưu ngoài VPS. Nút "Purge Entire Cache" của Nginx Helper không xóa được cache chung của máy; dùng `wo clean --all`.
