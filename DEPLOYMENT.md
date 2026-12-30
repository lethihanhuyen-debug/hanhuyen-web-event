# Triển khai production trên Windows Server 2019 + IIS + SSL

Hướng dẫn này giả định bạn thao tác trực tiếp trên Windows Server 2019 (qua UltraViewer), với quyền Administrator, đã có domain trỏ DNS (bản ghi A) về IP public của server.

## 0. Kiến trúc

```
Internet --443/80--> IIS (SSL termination, reverse proxy, ARR + URL Rewrite)
                         |
                         v  http://127.0.0.1:8000  (chỉ nội bộ, không public)
                      waitress (WSGI server, chạy như Windows Service qua NSSM)
                         |
                         v
                      Flask app (wsgi.py -> app.py)
                         |
                         v  127.0.0.1:3307 (chỉ nội bộ)
                      MariaDB Server (Windows Service)
```

IIS không chạy Python trực tiếp — nó chỉ nhận traffic HTTPS rồi chuyển tiếp (reverse proxy) sang `waitress` chạy nội bộ. Đây là cách chuẩn cho Flask trên Windows Server (gunicorn không chạy trên Windows).

## 1. Cài các thành phần cần thiết trên server

Chạy PowerShell **với quyền Administrator**:

```powershell
# Windows features cho IIS
Install-WindowsFeature -Name Web-Server, Web-Http-Redirect, Web-Mgmt-Console -IncludeManagementTools

# winget (thường có sẵn trên Server 2019 mới; nếu chưa có, cài Python/Git thủ công từ python.org / git-scm.com)
winget install --id Python.Python.3.13 -e --accept-package-agreements --accept-source-agreements
winget install --id Git.Git -e --accept-package-agreements --accept-source-agreements
```

Cài thêm (bắt buộc thao tác qua trình cài .msi/.exe, không có gói winget ổn định):
- **URL Rewrite module**: https://www.iis.net/downloads/microsoft/url-rewrite
- **Application Request Routing (ARR) 3.0**: https://www.iis.net/downloads/microsoft/application-request-routing
- **NSSM** (chạy waitress như Windows Service): https://nssm.cc/download — giải nén, đặt `nssm.exe` vào ví dụ `C:\tools\nssm\nssm.exe`
- **win-acme** (SSL Let's Encrypt miễn phí): https://www.win-acme.com/ — giải nén, ví dụ `C:\tools\win-acme\wacs.exe`

Sau khi cài ARR, bật tính năng proxy cấp server (một lần duy nhất), đồng thời bảo ARR gửi IP thật của người dùng
trong header `X-Forwarded-For` và **không gắn kèm cổng** (nếu ARR ghi `IP:cổng` thì mỗi kết nối một cổng khác nhau,
các giới hạn theo IP mất tác dụng; app có tự bỏ cổng nhưng nên tắt ngay từ ARR):
```powershell
& "$env:windir\system32\inetsrv\appcmd.exe" set config -section:system.webServer/proxy /enabled:"True" /xForwardedForHeaderName:"X-Forwarded-For" /includePortInXForwardedFor:"False" /commit:apphost
```
Hoặc trong IIS Manager: chọn tên máy chủ → **Application Request Routing Cache** → **Server Proxy Settings...** → tích
**Preserve client IP in the following header** = `X-Forwarded-For`, **bỏ tích** **Include TCP port from client IP** → Apply.
App chỉ tin header này khi `APP_ENV=production` và request đến từ chính máy này (127.0.0.1, tức IIS) — xem
`TrustedLocalProxyFix` trong `app.py`.

## 2. Cài MariaDB Server (giống máy dev nhưng lần này đăng ký Service thật vì có quyền admin)

```powershell
winget install --id MariaDB.Server -e --accept-package-agreements --accept-source-agreements

$dataDir = "C:\ProgramData\MariaDB\data"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

& "C:\Program Files\MariaDB 12.3\bin\mariadb-install-db.exe" `
  --datadir="$dataDir" --service=MariaDB --port=3306 `
  --password="<MAT_KHAU_ROOT_MANH>" --default-user

Start-Service MariaDB
Set-Service MariaDB -StartupType Automatic
```

> Ghi chú: khi chạy với quyền Administrator thật, bước `--service=MariaDB` sẽ đăng ký thành Windows Service hoàn chỉnh (khác với máy dev không có quyền admin nên phải chạy `mariadbd.exe` thủ công).

### 2.1 Tạo user riêng cho app (không dùng root)

```powershell
& "C:\Program Files\MariaDB 12.3\bin\mariadb.exe" -u root -p -e @"
CREATE DATABASE IF NOT EXISTS checkin_event CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'checkin_app'@'localhost' IDENTIFIED BY '<MAT_KHAU_APP_MANH>';
GRANT SELECT, INSERT, UPDATE, DELETE, INDEX, CREATE, ALTER, REFERENCES ON checkin_event.* TO 'checkin_app'@'localhost';
FLUSH PRIVILEGES;
"@
```

Dùng user `checkin_app` (không phải `root`) trong `.env` production — giảm rủi ro nếu app bị khai thác lỗ hổng thì kẻ tấn công chỉ có quyền trên đúng 1 database, không có quyền quản trị toàn bộ MariaDB.

### 2.2 Bind MySQL chỉ ở localhost + tối ưu buffer pool

Sửa `C:\Program Files\MariaDB 12.3\data\my.ini`:
```ini
[mysqld]
datadir=C:/ProgramData/MariaDB/data
port=3306
bind-address=127.0.0.1
innodb_buffer_pool_size=<~50-70% RAM server, ví dụ 4G nếu server có 8GB RAM>
max_connections=150
```
`bind-address=127.0.0.1` đảm bảo MySQL không nghe trên network interface public — kể cả nếu quên đóng firewall, DB vẫn không thể bị truy cập từ ngoài.

Restart service sau khi sửa: `Restart-Service MariaDB`

### 2.3 Backup tự động hằng ngày

Tạo script `C:\tools\backup-db.ps1`:
```powershell
$date = Get-Date -Format "yyyyMMdd_HHmmss"
$out = "C:\backups\checkin_event_$date.sql"
& "C:\Program Files\MariaDB 12.3\bin\mariadb-dump.exe" -u root -p"<MAT_KHAU_ROOT>" checkin_event > $out
# Xóa backup cũ hơn 30 ngày
Get-ChildItem "C:\backups\checkin_event_*.sql" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } | Remove-Item
```
Đăng ký Task Scheduler chạy hằng ngày (ví dụ 2h sáng):
```powershell
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -File C:\tools\backup-db.ps1"
$trigger = New-ScheduledTaskTrigger -Daily -At 2am
Register-ScheduledTask -TaskName "CheckinEvent-DB-Backup" -Action $action -Trigger $trigger -RunLevel Highest
```
**File chứng chỉ** (từ bản m007) nằm ở `C:\apps\eventcheckin\instance\certificates` (hoặc `CERTIFICATE_STORAGE_DIR`
trong `.env`), không nằm trong DB nên phải sao lưu riêng. Thêm vào cuối `backup-db.ps1`:
```powershell
robocopy "C:\apps\eventcheckin\instance\certificates" "C:\backups\certificates" /MIR /R:1 /W:1 | Out-Null
```
**Ảnh sự kiện** (từ bản m008 không còn nằm trong git) và bản gốc ảnh trước khi m008 thu nhỏ cũng phải sao lưu riêng.
Thêm tiếp vào cuối `backup-db.ps1`:
```powershell
robocopy "C:\apps\eventcheckin\event_checkin\static\events" "C:\backups\events" /MIR /R:1 /W:1 | Out-Null
robocopy "C:\apps\eventcheckin\instance\event_images_goc" "C:\backups\event_images_goc" /E /R:1 /W:1 | Out-Null
```

**Ảnh nền banner trang chủ** (`home-banner.png/.jpg/.webp`, admin tải ở Quản trị → "Banner trang chủ") nằm **cùng thư mục** `static\events`
nên đã nằm trong lệnh robocopy `/MIR` ở trên; chỉ cần kiểm tra bản sao có file đó: `Get-ChildItem "C:\backups\events\home-banner.*"`
(chưa tải ảnh banner thì không có file, không phải lỗi). Không được xóa file này khi dọn thư mục `static\events` bằng tay: nó không gắn với sự kiện nào
nhưng **không phải ảnh thừa** (m008 và code app đã bỏ qua nó).

Khuyến nghị: định kỳ copy thư mục `C:\backups` ra ngoài server (Google Drive, OneDrive, ổ ngoài...) — backup nằm chung server sẽ mất luôn nếu server hỏng/bị mã hoá.

## 3. Deploy code lên server

Copy thủ công (USB / ổ mạng chia sẻ / kéo-thả qua UltraViewer file transfer) toàn bộ thư mục dự án từ máy dev sang server, đích ví dụ `C:\apps\eventcheckin\`.

**Chỉ copy những gì cần** — không copy các thư mục sau (không cần thiết, có cái còn gây lỗi vì venv Windows không portable giữa 2 máy):
- `.venv\` — sẽ tạo venv mới trên server ở bước 3.1
- `__pycache__\`, mọi `*.pyc`
- `.uv-cache\`
- `.git\` — không cần vì không dùng git để deploy đợt này
- `flask_stdout.log`, `flask_stderr.log`, `logs\` — log của máy dev, không cần mang theo
- `database\` — dữ liệu Excel/dump cũ của máy dev, không phải nguồn dữ liệu production (DB thật sẽ được tạo mới trên server ở Mục 2)

**Cần copy đầy đủ**: `event_checkin\` (toàn bộ, gồm cả `static\certificates\templates` và `fonts`), `instance\certificates\` (chứng chỉ đã tạo, nếu chuyển từ máy khác), `app.py`, `config.py`, `requirements.txt`, `wsgi.py`, `README.md`.

**Không copy `.env` của máy dev sang thẳng** — tạo `.env` **mới** riêng cho production ở bước bên dưới (đổi `SECRET_KEY`, mật khẩu DB, mật khẩu admin — không dùng lại giá trị dev).

Tạo `.env` production tại `C:\apps\eventcheckin\.env`:
```env
APP_ENV=production
SECRET_KEY=<CHUOI_NGAU_NHIEN_MANH_TOI_THIEU_32_KY_TU>
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=checkin_app
MYSQL_PASSWORD=<MAT_KHAU_APP_MANH>
MYSQL_DATABASE=checkin_event

MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=<email-that>
MAIL_PASSWORD=<app-password-that>
MAIL_USE_TLS=true
MAIL_USE_SSL=false
MAIL_SENDER=<email-that>

ADMIN_DEFAULT_USERNAME=admin
ADMIN_DEFAULT_PASSWORD=<MAT_KHAU_ADMIN_MANH_KHONG_PHAI_admin123>
```

**Quan trọng**: sinh `SECRET_KEY` ngẫu nhiên thật (không dùng giá trị mẫu), ví dụ:
```powershell
& "C:\apps\eventcheckin\.venv\Scripts\python.exe" -c "import secrets; print(secrets.token_hex(32))"
```
Và **bắt buộc đổi** `ADMIN_DEFAULT_PASSWORD` khỏi `admin123` — nếu để mặc định, bất kỳ ai biết URL `/admin/login` đều đăng nhập được. Từ bản Báo cáo thống kê (12/2026): khi `APP_ENV=production`, app **từ chối khởi động** nếu `SECRET_KEY` trống/`dev-secret-key`, hoặc (khi chưa có super_admin đang hoạt động) `ADMIN_DEFAULT_PASSWORD` trống, là `admin123` hay ngắn hơn 12 ký tự; đã có super_admin hoạt động thì không cần `ADMIN_DEFAULT_PASSWORD`.

### 3.1 Cài venv + thư viện

```powershell
& "C:\Program Files\Python313\python.exe" -m venv "C:\apps\eventcheckin\.venv"
& "C:\apps\eventcheckin\.venv\Scripts\python.exe" -m pip install --upgrade pip
& "C:\apps\eventcheckin\.venv\Scripts\python.exe" -m pip install -r "C:\apps\eventcheckin\requirements.txt"
```

### 3.2 Chạy thử 1 lần bằng tay để kiểm tra app khởi động, tự tạo bảng + index

```powershell
Set-Location "C:\apps\eventcheckin"
& ".venv\Scripts\python.exe" wsgi.py
```
Kỳ vọng: log "Serving on http://127.0.0.1:8000", không lỗi kết nối DB. Nhấn Ctrl+C dừng lại sau khi xác nhận OK — bước tiếp theo sẽ chạy nó như Windows Service.

## 4. Đăng ký waitress làm Windows Service (qua NSSM)

```powershell
$nssm = "C:\tools\nssm\nssm.exe"
$python = "C:\apps\eventcheckin\.venv\Scripts\python.exe"
$wsgi = "C:\apps\eventcheckin\wsgi.py"

& $nssm install EventCheckinApp $python $wsgi
& $nssm set EventCheckinApp AppDirectory "C:\apps\eventcheckin"
& $nssm set EventCheckinApp AppStdout "C:\apps\eventcheckin\logs\service-stdout.log"
& $nssm set EventCheckinApp AppStderr "C:\apps\eventcheckin\logs\service-stderr.log"
& $nssm set EventCheckinApp AppRotateFiles 1
& $nssm set EventCheckinApp Start SERVICE_AUTO_START
& $nssm set EventCheckinApp AppExit Default Restart

Start-Service EventCheckinApp
Get-Service EventCheckinApp
```

Kiểm tra: `Invoke-WebRequest http://127.0.0.1:8000/` từ chính server phải trả về 200.

## 5. Cấu hình IIS

### 5.1 Tạo Site

IIS Manager → Sites → Add Website:
- Site name: `EventCheckin`
- Physical path: bất kỳ thư mục rỗng, ví dụ `C:\apps\eventcheckin\iis-site` (chỉ chứa `web.config`, không phục vụ file tĩnh trực tiếp qua đây — mọi request đều được proxy sang waitress)
- Binding: `http`, port `80`, Host name: `<domain-cua-ban>`

### 5.2 `web.config` — reverse proxy sang waitress + ép HTTPS

Tạo `C:\apps\eventcheckin\iis-site\web.config`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
  <system.webServer>
    <rewrite>
      <rules>
        <rule name="RedirectToHTTPS" stopProcessing="true">
          <match url="(.*)" />
          <conditions>
            <add input="{HTTPS}" pattern="^OFF$" />
          </conditions>
          <action type="Redirect" url="https://{HTTP_HOST}/{R:1}" redirectType="Permanent" />
        </rule>
        <!-- Chứng chỉ cũ từng nằm trong static (ai đoán tên file là tải được): chặn hẳn, kể cả khi thư mục còn sót file -->
        <rule name="BlockLegacyCertificateFiles" stopProcessing="true">
          <match url="^static/certificates/generated/.*" />
          <action type="CustomResponse" statusCode="404" statusReason="Not Found" statusDescription="Not Found" />
        </rule>
        <rule name="StaticFilesPassThrough" stopProcessing="true">
          <match url="^static/.*" />
          <action type="None" />
        </rule>
        <rule name="ReverseProxyToWaitress" stopProcessing="true">
          <match url="(.*)" />
          <serverVariables>
            <set name="HTTP_X_FORWARDED_PROTO" value="https" />
            <set name="HTTP_X_FORWARDED_HOST" value="{HTTP_HOST}" />
          </serverVariables>
          <action type="Rewrite" url="http://127.0.0.1:8000/{R:1}" />
        </rule>
      </rules>
      <allowedServerVariables>
        <add name="HTTP_X_FORWARDED_PROTO" />
        <add name="HTTP_X_FORWARDED_HOST" />
      </allowedServerVariables>
    </rewrite>
  </system.webServer>
</configuration>
```
Rule đầu ép mọi request HTTP sang HTTPS trước. Rule thứ hai để `/static/...` đi qua bình thường (`action type="None"`) thay vì bị proxy sang waitress — kết hợp với virtual directory `static` trỏ thẳng vào thư mục static thật (xem mục 5.3), để IIS tự phục vụ CSS/JS/ảnh/chứng chỉ trực tiếp, nhanh hơn và không tốn luồng xử lý của app Python. Rule thứ ba (chỉ chạy được khi đã là HTTPS, và không phải `/static/...`) mới proxy tiếp sang waitress kèm header `X-Forwarded-Proto: https` — Flask (qua `ProxyFix` đã thêm trong `app.py`) đọc header này để biết request gốc là HTTPS, nhờ vậy cookie `Secure` và link tuyệt đối (`url_for(_external=True)`, dùng khi gửi email chứng chỉ) mới đúng.

### 5.3 Virtual Directory cho `/static` (để IIS phục vụ trực tiếp)

Trong IIS Manager, chuột phải vào site `EventCheckin` → **Add Virtual Directory...**:
- Alias: `static`
- Physical path: `C:\apps\eventcheckin\event_checkin\static`

OK. IIS giờ sẽ tự phục vụ mọi request `/static/...` (CSS, JS, ảnh sự kiện, font) trực tiếp từ ổ đĩa, không đi qua app Python nữa. Vì vậy **không được để file có dữ liệu cá nhân trong `static`**: chứng chỉ đã tạo nằm ở `instance\certificates` (ngoài `static`) và chỉ tải được qua route của app; rule `BlockLegacyCertificateFiles` ở mục 5.2 chặn thêm đường dẫn cũ `/static/certificates/generated/`.

## 6. SSL miễn phí với win-acme (Let's Encrypt)

```powershell
Set-Location "C:\tools\win-acme"
.\wacs.exe
```
Chọn theo thứ tự trong menu tương tác:
1. `N` (create new certificate) → `1` (single binding of an IIS site)
2. Chọn site `EventCheckin`
3. Để mặc định các bước còn lại (win-acme tự tạo HTTPS binding 443 cho site, tự cấu hình gia hạn qua Scheduled Task riêng của nó — mặc định chạy 2 lần/ngày, tự gia hạn khi cert còn ~30 ngày)

Sau khi xong, IIS site sẽ có thêm binding `https` port `443` gắn cert Let's Encrypt. Vào lại binding port 80, đảm bảo vẫn tồn tại (để rule redirect ở bước 5.2 hoạt động và để win-acme gia hạn được bằng HTTP validation).

## 7. Windows Firewall

```powershell
New-NetFirewallRule -DisplayName "HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
New-NetFirewallRule -DisplayName "HTTPS" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow
```
**Không** tạo rule mở port 3306 (MariaDB) hay 8000 (waitress) ra ngoài — hai port này chỉ cần truy cập được từ `127.0.0.1`, không có lý do nào để public.

## 8. Checklist kiểm thử sau triển khai

- [ ] `https://<domain>/` load được, có ổ khoá SSL hợp lệ (không cảnh báo trình duyệt)
- [ ] `http://<domain>/` tự động redirect sang `https://`
- [ ] Đăng nhập `/admin/login` bằng tài khoản admin đã đổi mật khẩu (không phải `admin123`)
- [ ] Đăng ký thử 1 sự kiện bằng mã CB/SV test, check-in thử tại `/checkin`
- [ ] `python -m event_checkin.migrations.m005_cau_hoi_dang_ky --check` báo `OK` (sau khi chạy m005)
- [ ] `python -m event_checkin.migrations.m006_phan_quyen --check` và `python -m event_checkin.migrations.m007_certificate_token --check` đều báo `OK`
- [ ] `python -m event_checkin.migrations.m008_event_image_size --check` báo `OK`
- [ ] `python -m event_checkin.migrations.m009_huy_dang_ky --check` báo `OK`
- [ ] `python -m event_checkin.migrations.m010_bao_cao_thong_ke --check` báo `OK` (module Báo cáo thống kê; thiếu m010 chỉ module này báo bảo trì)
- [ ] `python -m event_checkin.migrations.m012_qr_va_walk_in --check` báo `OK` (thiếu thì mọi trang báo bảo trì)
- [ ] `python -m event_checkin.migrations.m011_noi_dung_su_kien --check` báo `OK` (chạy SAU m010; trang chi tiết sự kiện vẫn mở được nếu thiếu, nhưng không có chương trình/câu hỏi)
- [ ] Đã rà mô tả sự kiện bằng `scripts\liet_ke_mo_ta_su_kien.py` (mô tả nay hiện công khai); trang `/events/<id>/register` có nút "Đăng ký tham gia", "Thêm vào lịch", nút mũi tên chia sẻ; tạo/sửa sự kiện trong Quản trị lưu được (có chống CSRF: nếu báo "Phiên làm việc đã cũ" thì tải lại trang)
- [ ] Giới hạn đăng ký: **Nhật ký hoạt động** ghi IP thật của máy khác (không phải `127.0.0.1`) -- nếu không, giới hạn `REGISTER_RATE_LIMIT` sẽ tính cả trường là 1 IP
- [ ] Xóa người đăng ký: đăng nhập admin, mở chi tiết 1 sự kiện thử, xóa 1 người → biến khỏi danh sách, số "Đã đăng ký" giảm 1, có trong mục "Đã hủy"; bấm Khôi phục → quay lại như cũ. Đăng nhập staff: không thấy nút Xóa
- [ ] **Ảnh sau khi `git pull`**: trước pull đã sao lưu `event_checkin\static\events` và `instance\` (mục 9 → Cập nhật code); sau pull số file ảnh bằng số trước pull; thiếu thì chép lại từ bản sao lưu. Mở trang chủ: sự kiện nào có ảnh đều hiện đúng ảnh (không hiện ảnh mặc định ngoài ý muốn)
- [ ] **Ảnh nền banner trang chủ (`home-banner.*`) sau `git pull`**: đếm file ở bước trên đã gồm `home-banner.*` (nếu trước pull có). Mở trang chủ: ảnh nền hiện đủ rộng hết màn hình, chữ trắng đọc rõ, thẻ sự kiện nằm bên phải. Nếu mất ảnh: trang tự dùng nền xanh (không lỗi); chép lại từ `C:\backups\truoc_pull_$ngay\events\home-banner.*` hoặc tải lại ở Quản trị → "Banner trang chủ". Thư mục `static\events` có đúng **một** file `home-banner.<đuôi>` (không có `.home-banner.*.tmp` sót lại); tài khoản chạy service cần quyền ghi thư mục này
- [ ] Tải thử ảnh sự kiện > 15MB: báo "File quá lớn..." (không phải trang lỗi 413 trống)
- [ ] **Kiểm tra migration lúc khởi động**: sau `Restart-Service EventCheckinApp`, `C:\apps\eventcheckin\logs\app.log` **không** có dòng `Chưa chạy migration m00X, xem DEPLOYMENT.md`, và trang Quản trị **không** có banner đỏ "Lỗi hệ thống". Nếu có: app vẫn chạy nhưng phần liên quan tạm ngưng (thiếu m007 → mọi link chứng chỉ báo "Hệ thống chứng chỉ đang bảo trì"; thiếu m006 → đăng nhập/quản trị/check-in báo bảo trì, chỉ trang đăng ký còn mở; thiếu m008 → ảnh vẫn hiện, riêng nút tải ảnh sự kiện báo bảo trì; thiếu m009 → **mọi trang** báo bảo trì). Chạy migration còn thiếu theo mục 9 rồi **khởi động lại app** (app chỉ kiểm tra lúc khởi động)
- [ ] Menu **Quay số may mắn** (`/admin/lucky-draw`) mở được; thiết lập thử 1 sự kiện (giải + ảnh nền), quay thử, Lưu, rồi xóa thiết lập thử (sau khi chạy m004)
- [ ] Chứng chỉ PDF/PNG tạo và tải được sau check-in (nếu event bật cấp chứng chỉ)
- [ ] Email xác nhận gửi được (kiểm tra hộp thư, và `C:\apps\eventcheckin\logs\app.log` không có lỗi SMTP)
- [ ] `Restart-Service EventCheckinApp` xong app tự chạy lại bình thường (không cần thao tác thêm)
- [ ] Khởi động lại server (`Restart-Computer`) xong, cả MariaDB, EventCheckinApp, IIS đều tự chạy lại không cần can thiệp tay
- [ ] Sau ~1 phút kiểm tra `C:\backups\` có file backup mới nhất đúng lịch (chạy thử task ngay: `Start-ScheduledTask -TaskName "CheckinEvent-DB-Backup"`)

## 9. Vận hành lâu dài

- **Log ứng dụng**: `C:\apps\eventcheckin\logs\app.log` (tự xoay vòng, tối đa 5 file x 5MB, cấu hình trong `app.py`). Log service (stdout/stderr) tại `C:\apps\eventcheckin\logs\service-*.log`.
- **Cập nhật code** — LUÔN sao lưu file do admin tải lên **trước** `git pull` (ảnh sự kiện, chứng chỉ, bản gốc ảnh không
  nằm trong git; một bản cập nhật gỡ thư mục khỏi git có thể làm `git pull` xóa file thật):
  ```powershell
  $ngay = Get-Date -Format yyyyMMdd-HHmm
  robocopy "C:\apps\eventcheckin\event_checkin\static\events" "C:\backups\truoc_pull_$ngay\events" /E /R:1 /W:1
  robocopy "C:\apps\eventcheckin\instance" "C:\backups\truoc_pull_$ngay\instance" /E /R:1 /W:1
  (Get-ChildItem "C:\apps\eventcheckin\event_checkin\static\events" -File).Count   # ghi lại số này
  ```
  Sau `git pull`: đếm lại số file ảnh, phải **bằng** số đã ghi. Thiếu thì chép lại từ bản sao lưu (không ghi đè file
  đang có): `robocopy "C:\backups\truoc_pull_$ngay\events" "C:\apps\eventcheckin\event_checkin\static\events" /E /XC /XN /XO`
  (tương tự cho `instance`). Ảnh banner trang chủ `home-banner.*` nằm trong `static\events` nên được sao lưu/đếm cùng các ảnh này; sau pull kiểm tra `Get-ChildItem "C:\apps\eventcheckin\event_checkin\static\events\home-banner.*"` còn đủ (nếu trước pull có). Các bước còn lại: `git pull` trong `C:\apps\eventcheckin`, `pip install -r requirements.txt` nếu có thư viện mới, rồi `Restart-Service EventCheckinApp`. App tự chạy `ensure_schema_upgrades()`/`db.create_all()` mỗi lần khởi động nên các thay đổi schema nhỏ (thêm cột/index) tự áp dụng, không cần chạy migration thủ công.
- **Ngoại lệ — bản cập nhật check-in/gửi chứng chỉ (10/2026)**: thêm bảng/cột mà `db.create_all()` không tự thêm vào bảng đã có. Sao lưu database, chép code mới, `Restart-Service EventCheckinApp`, rồi chạy **ngay** theo thứ tự (chạy lại nhiều lần vẫn an toàn):
  ```powershell
  .venv\Scripts\python -m event_checkin.migrations.m001_checkin_records --dry-run   # xem trước
  .venv\Scripts\python -m event_checkin.migrations.m001_checkin_records             # tạo bảng checkin_records + chuyển check-in cũ
  .venv\Scripts\python -m event_checkin.migrations.m002_cert_display_name
  .venv\Scripts\python -m event_checkin.migrations.m003_email_override
  ```
  Thiếu m002/m003 thì mọi trang dùng check-in sẽ lỗi. Hướng dẫn sử dụng cho admin: `HUONG_DAN_ADMIN.md`.
- **Bản cập nhật quay số may mắn (10/2026)**: thêm 3 bảng mới `lucky_configs`, `lucky_prizes`, `lucky_winners` (không sửa/xóa bảng hay dữ liệu cũ). **Sao lưu database trước** (`Start-ScheduledTask -TaskName "CheckinEvent-DB-Backup"`), chép code mới, rồi chạy (chạy lại nhiều lần vẫn an toàn):
  ```powershell
  .venv\Scripts\python -m event_checkin.migrations.m004_lucky_draw
  Restart-Service EventCheckinApp
  ```
  Muốn xem trước câu SQL: thêm `--print-sql`. Lưu ý app có `db.create_all()` lúc khởi động nên 3 bảng này có thể đã được tự tạo; khi đó m004 báo "đã có sẵn" và không làm gì thêm.
  - **Kiểm tra bảng cũ (bản thử trước 26/10/2026 thiếu cột `phien_ban`, `created_at`, `updated_at`)**: nếu m004 báo *"Bảng lucky_configs đang có là bản cũ"*, hoặc bạn đã từng chạy thử trên máy dev, kiểm tra rồi xóa 3 bảng (đang rỗng hoặc chỉ có dữ liệu thử) và chạy lại m004:
    ```sql
    -- MySQL/MariaDB:
    SHOW TABLES LIKE 'lucky%';
    SELECT COUNT(*) FROM lucky_winners;      -- nếu > 0 là dữ liệu thử, cân nhắc trước khi xóa
    SET FOREIGN_KEY_CHECKS=0;
    DROP TABLE IF EXISTS lucky_winners, lucky_prizes, lucky_configs;
    SET FOREIGN_KEY_CHECKS=1;
    ```
    Với SQLite xem thử (`instance/preview.db`): `sqlite3 instance/preview.db ".tables"`, rồi `DROP TABLE lucky_winners; DROP TABLE lucky_prizes; DROP TABLE lucky_configs;`. Sau đó chạy lại `python -m event_checkin.migrations.m004_lucky_draw`.
  - Ảnh nền do admin tải lên được lưu ở `event_checkin\static\lucky\uploads\` — tài khoản chạy service `EventCheckinApp` cần có quyền ghi thư mục này (và nên đưa vào lịch sao lưu cùng `static\events`). Hướng dẫn cho admin: mục 8 của `HUONG_DAN_ADMIN.md`.
- **Bản cập nhật ô "câu hỏi" ở form đăng ký (11/2026)**: thêm 3 cột mới (`events.cho_phep_cau_hoi`, `events.tieu_de_cau_hoi`, `registrations.cau_hoi`), không sửa/xóa dữ liệu cũ; sự kiện cũ mặc định tắt, đăng ký cũ có câu hỏi rỗng. **Làm đúng thứ tự** (đừng khởi động lại app trước khi chạy m005 — code mới đọc các cột này, thiếu cột thì app không khởi động được):
  1. **Backup database**: `Start-ScheduledTask -TaskName "CheckinEvent-DB-Backup"`, rồi kiểm tra `C:\backups\` có file `checkin_event_<ngày>.sql` mới nhất.
  2. **Chép code mới**: `git pull` trong `C:\apps\eventcheckin` (app đang chạy vẫn dùng code cũ, chưa ảnh hưởng).
  3. **Chạy m005** (chạy lại nhiều lần vẫn an toàn):
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m005_cau_hoi_dang_ky
     ```
  4. **Khởi động lại app**: `Restart-Service EventCheckinApp`.

  **Kiểm tra m005 đã chạy thành công** (mã thoát `0` và dòng bắt đầu bằng `OK` là đạt; nếu in `CHƯA ĐỦ` thì quay lại bước 3):
  ```powershell
  .venv\Scripts\python -m event_checkin.migrations.m005_cau_hoi_dang_ky --check
  ```
  Hoặc kiểm tra trực tiếp trong MySQL/MariaDB (phải thấy đủ 3 dòng):
  ```sql
  SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = DATABASE()
     AND ((TABLE_NAME = 'events' AND COLUMN_NAME IN ('cho_phep_cau_hoi', 'tieu_de_cau_hoi'))
       OR (TABLE_NAME = 'registrations' AND COLUMN_NAME = 'cau_hoi'));
  ```
  Câu hỏi có thể chứa emoji: cột/bảng cần bộ ký tự `utf8mb4` (mặc định của MySQL 8 và `?charset=utf8mb4` trong chuỗi kết nối). Kiểm tra: `SHOW FULL COLUMNS FROM registrations LIKE 'cau_hoi';` cột `Collation` phải bắt đầu bằng `utf8mb4`.
- **Bản cập nhật phân quyền 3 cấp (11/2026, đang triển khai theo từng bước — đợt này mới có migration m006 + model)**: thêm cột `admins.email/must_change_password/session_version/last_login_at`, `events.updated_by`, `checkin_records.checked_in_by` và 2 bảng `audit_logs`, `password_resets`; không sửa/xóa dữ liệu cũ. Tài khoản hiện có mà `role` không thuộc `super_admin/admin/staff` được gán `super_admin`. Làm đúng thứ tự như m005 (backup DB → `git pull` → chạy m006 → `Restart-Service EventCheckinApp`; **không khởi động lại app trước khi chạy m006**):
  ```powershell
  .venv\Scripts\python -m event_checkin.migrations.m006_phan_quyen
  .venv\Scripts\python -m event_checkin.migrations.m006_phan_quyen --check   # mã thoát 0 + dòng "OK" là đạt
  ```
  - **Tài khoản thử và sự kiện thử chỉ dùng trên DB THỬ (`checkin_event_test`), KHÔNG tạo trên DB thật `checkin_event`.** Gồm tài khoản `nv_staff`, `nv_admin` (mật khẩu thử đơn giản), sự kiện `[DEMO] Sự kiện thử phân quyền` và các mã `DEMO001`–`DEMO003`. Test tự động (`tests/`) cũng tự từ chối chạy nếu tên DB không kết thúc bằng `_test`. Trên DB thật chỉ tạo tài khoản thật, mật khẩu mạnh, bằng `scripts\tao_tai_khoan.py` (có in tên DB đang dùng; kiểm tra kỹ trước khi nhấn Enter) hoặc, sau khi xong bước (d), bằng trang Quản lý tài khoản.
  - Sau khi nâng cấp, **mọi phiên đăng nhập cũ bị đăng xuất một lần** (phiên mới lưu thêm `session_version`); admin chỉ cần đăng nhập lại.
  - Từ bước (c): `/checkin`, `/checkin/<id>`, `/api/checkin` **bắt buộc đăng nhập** (staff trở lên); người tham dự không tự check-in. Trang đăng ký sự kiện vẫn công khai.
  - **Thời gian check-in sau khi sự kiện kết thúc**: biến `CHECKIN_GRACE_HOURS` trong `.env` (mặc định `5` giờ; muốn khác thì đặt ví dụ `CHECKIN_GRACE_HOURS=2`). Trong khoảng này staff vẫn thấy nút Check-in và check-in được; quá mốc thì staff chỉ xem danh sách, admin thêm check-in tay. Đổi giá trị xong cần `Restart-Service EventCheckinApp`.
  - Chạy test (trên máy dev, DB thử): `$env:MYSQL_DATABASE = "checkin_event_test"` rồi `.venv\Scripts\python -m unittest discover -s . -t . -p "test_*.py" -v`.
- **Bản cập nhật bảo mật chứng chỉ (11/2026, migration m007)**: file chứng chỉ chuyển từ `event_checkin\static\certificates\generated` (IIS phục vụ thẳng, ai đoán tên file là tải được) sang `instance\certificates`; mỗi chứng chỉ có token ngẫu nhiên, link mới `/c/<token>`, `/c/<token>/view`, `/verify/t/<token>`. Link cũ trong email đã gửi (`/verify/<mã>`, `/api/certificates/<mã>`) vẫn mở được nhưng muốn tải file phải nhập đúng mã CB/SV. Làm **đúng thứ tự** (không khởi động lại app trước bước 4):
  1. Sao lưu DB (`Start-ScheduledTask -TaskName "CheckinEvent-DB-Backup"`) **và sao lưu thư mục chứng chỉ cũ**: bản cập nhật gỡ thư mục này khỏi git nên `git pull` có thể xóa các file trong đó.
     ```powershell
     robocopy "C:\apps\eventcheckin\event_checkin\static\certificates\generated" "C:\backups\certificates_truoc_m007" /E
     (Get-ChildItem "C:\backups\certificates_truoc_m007" -Recurse -File).Count   # ghi lại con số này
     ```
  2. `git pull`. Nếu git báo lỗi vì file trong `static\certificates\generated` khác bản trên repo: chạy `git checkout -- event_checkin/static/certificates/generated` rồi `git pull` lại (đã có bản sao ở bước 1).
  3. Chép lại các file có thể đã bị `git pull` xóa, không ghi đè file đang có: `robocopy "C:\backups\certificates_truoc_m007" "C:\apps\eventcheckin\event_checkin\static\certificates\generated" /E /XC /XN /XO`
  4. Chạy m007 rồi khởi động lại:
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m007_certificate_token --dry-run   # xem trước
     .venv\Scripts\python -m event_checkin.migrations.m007_certificate_token             # thực hiện (chạy lại nhiều lần vẫn an toàn)
     .venv\Scripts\python -m event_checkin.migrations.m007_certificate_token --check     # mã thoát 0 + dòng "OK" là đạt
     Restart-Service EventCheckinApp
     ```
     So số file: `(Get-ChildItem C:\apps\eventcheckin\instance\certificates -Recurse -File).Count` phải bằng số chứng chỉ có file (trên DB: `SELECT COUNT(*) FROM certificates WHERE file_url IS NOT NULL AND file_url <> '';`, trừ các dòng m007 cảnh báo "không còn file"). m007 cũng liệt kê các file "không thuộc chứng chỉ nào" (ảnh xem trước, chứng chỉ đã xóa): những file này không được chép.
  5. Cập nhật `C:\apps\eventcheckin\iis-site\web.config` theo mục 5.2 (thêm rule `BlockLegacyCertificateFiles`), bật `X-Forwarded-For` không kèm cổng theo mục 1, rồi `iisreset`. Kiểm tra từ máy khác: mở `https://<domain>/static/certificates/generated/2026/<tên một file có thật>` phải ra **404**.
  6. Sau khi kiểm tra web chạy đúng (tải chứng chỉ bằng link mới, admin xem/tải ZIP được), xóa file cũ: `.venv\Scripts\python -m event_checkin.migrations.m007_certificate_token --remove-old` (chỉ xóa khi `--check` đạt). Giữ `C:\backups\certificates_truoc_m007` thêm một thời gian rồi xóa.
  7. Thêm `instance\certificates` vào backup hằng ngày (mục 2.3).
  - `.env` có thể đặt `CERTIFICATE_STORAGE_DIR` (thư mục khác, ví dụ trên ổ D:) và `CERT_PUBLIC_RATE_LIMIT` (số request mỗi phút cho mỗi IP vào các trang chứng chỉ công khai, mặc định `120` vì cả trường dùng chung IP Wi-Fi; đếm trong bộ nhớ, khởi động lại app thì về 0). Nhập sai mã CB/SV ở link cũ: tối đa 5 lần / 15 phút cho mỗi mã chứng chỉ và mỗi IP.
  - Mã chứng chỉ: số thứ tự lấy từ bộ đếm `events.certificate_seq` (chỉ tăng; app tự thêm cột này khi khởi động, không cần migration), nên xóa check-in/chứng chỉ không làm mã cũ bị cấp lại cho người khác. Mã đã bị cấp lại trước bản cập nhật này (nếu có) không sửa được tự động; link cũ của những mã đó vẫn an toàn vì phải nhập đúng mã CB/SV.
  - Kiểm tra IP thật: sau khi bật `X-Forwarded-For`, đăng nhập từ một máy khác rồi xem **Quản trị → Nhật ký hoạt động**: cột IP phải là IP của máy đó (không phải `127.0.0.1`). Nếu vẫn là `127.0.0.1`: kiểm tra `APP_ENV=production` trong `.env` và cấu hình ARR ở mục 1. IP này dùng cho nhật ký, giới hạn quên mật khẩu và các giới hạn chứng chỉ.
- **Bản cập nhật ảnh sự kiện (11/2026, migration m008)**: banner hiện đủ ảnh theo tỉ lệ gốc (không cắt/méo), ảnh tải lên được kiểm tra đúng là ảnh, ảnh > 2000px hoặc > 2MB tự thu nhỏ + nén, lưu kích thước vào `events.hinh_width/hinh_height`; giới hạn mỗi lần tải lên 15MB (`MAX_UPLOAD_MB` trong `.env`). Thư mục `event_checkin\static\events` **được gỡ khỏi git** (như chứng chỉ ở m007). Làm **đúng thứ tự**:
  1. Sao lưu DB **và thư mục ảnh**: `robocopy "C:\apps\eventcheckin\event_checkin\static\events" "C:\backups\events_truoc_m008" /E`, ghi lại số file: `(Get-ChildItem "C:\backups\events_truoc_m008" -File).Count`.
  2. `git pull`. Nếu git báo lỗi vì file trong `static\events` khác bản trên repo: `git checkout -- event_checkin/static/events` rồi `git pull` lại (đã có bản sao ở bước 1).
  3. Chép lại ảnh có thể đã bị `git pull` xóa, không ghi đè file đang có: `robocopy "C:\backups\events_truoc_m008" "C:\apps\eventcheckin\event_checkin\static\events" /E /XC /XN /XO`. Đếm lại: phải bằng số ở bước 1.
  4. Chạy m008 rồi khởi động lại:
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m008_event_image_size --dry-run   # ảnh nào sẽ thu nhỏ (dung lượng trước/sau), ảnh thừa nào sẽ xóa
     .venv\Scripts\python -m event_checkin.migrations.m008_event_image_size             # thực hiện (chạy lại nhiều lần vẫn an toàn)
     .venv\Scripts\python -m event_checkin.migrations.m008_event_image_size --check     # mã thoát 0 + dòng "OK" là đạt
     Restart-Service EventCheckinApp
     ```
     m008 chép **bản gốc** của mọi ảnh sắp thu nhỏ hoặc xóa sang `instance\event_images_goc\events\` (giữ nguyên tên) **trước** khi đụng tới file. Ảnh thừa = file trong `static\events` mà không sự kiện nào trỏ tới (ảnh cũ khi đổi đuôi .png/.jpg, ảnh của sự kiện đã xóa). Chưa chạy m008 thì web vẫn chạy (ảnh vẫn hiện), chỉ nút tải ảnh sự kiện báo bảo trì và trang Quản trị có banner đỏ.
  5. Kiểm tra trang chủ, trang đăng ký và trang Quản trị: ảnh hiện đủ, không cắt. Giữ `instance\event_images_goc` và `C:\backups\events_truoc_m008` thêm một thời gian.
  6. Thêm 2 dòng robocopy ảnh vào `backup-db.ps1` (mục 2.3).
- **Bản cập nhật xóa người đăng ký (11/2026, migration m009)**: admin/super_admin xóa được người đăng ký (từng người hoặc hàng loạt) ở trang chi tiết sự kiện. Xóa là **xóa mềm**: dòng đăng ký giữ trong DB với `trang_thai = 'cancelled'` + giờ/người/lý do hủy; người bị xóa không còn trong danh sách, xuất Excel, check-in, gửi chứng chỉ, quay số và được nhả lại chỗ; có mục **"Đã hủy"** để xem lại và **Khôi phục**. Ô "Chặn mã này đăng ký lại sự kiện này" dùng cho đăng ký ảo. Không xóa thông tin trong bảng `users`, không gửi email. Người đã được cấp chứng chỉ hoặc đang trúng thưởng thì không xóa được. Làm **đúng thứ tự** (không khởi động lại app trước bước 3 -- thiếu m009 thì **mọi trang** báo bảo trì):
  1. Sao lưu DB (mục 2.3).
  2. `git pull`.
  3. Chạy m009 rồi khởi động lại:
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m009_huy_dang_ky --dry-run   # xem sẽ thêm cột/chỉ mục nào
     .venv\Scripts\python -m event_checkin.migrations.m009_huy_dang_ky             # thực hiện (chạy lại nhiều lần vẫn an toàn)
     .venv\Scripts\python -m event_checkin.migrations.m009_huy_dang_ky --check     # mã thoát 0 + dòng "OK" là đạt
     Restart-Service EventCheckinApp
     ```
     m009 chỉ **thêm** cột vào `registrations` (đăng ký cũ = đang hiệu lực), không sửa/xóa dữ liệu.
  4. Kiểm tra: trang chủ và trang Quản trị mở được; số "Đã đăng ký" của các sự kiện không đổi so với trước khi cập nhật.
  - **Chống đăng ký ảo** (cùng đợt, không cần migration): mỗi IP gửi form đăng ký tối đa `REGISTER_RATE_LIMIT` lần/phút (mặc định `30`, đặt trong `.env`; để cao vì sinh viên dùng chung Wi-Fi trường), quá thì báo "Bạn thao tác quá nhanh, vui lòng thử lại sau 1 phút". IP lấy theo IP thật sau ProxyFix (xem mục kiểm tra IP thật ở trên): nếu IP luôn là `127.0.0.1` thì **cả trường bị tính chung 1 IP** và giới hạn này chặn nhầm -- phải sửa cấu hình IP thật trước. Form có thêm 1 ô bẫy ẩn: bot điền vào thì web giả vờ báo thành công nhưng không lưu, ghi nhật ký "Chặn đăng ký tự động (ô bẫy)".
- **Bản cập nhật Báo cáo thống kê + chốt chặn bảo mật production (12/2026, migration m010)**: module mới trong Quản trị (thẻ "Báo cáo thống kê"): `/admin/bao-cao-thong-ke` (xem), `/so-sanh`, `/so-lieu` (nhập số liệu); API `/api/bao-cao-thong-ke/...`. Quyền mới `report.view` (xem) và `report.manage` (nhập/sửa số liệu, nhập/xuất JSON), cho `admin` và `super_admin`; staff không vào được. Số liệu nằm trong 2 bảng **mới** `bc_nam`, `bc_so_lieu` (không đụng bảng/cột/dữ liệu nào của event). **Năm báo cáo** ghi bằng một số: năm N = 01/10/N-1 đến 30/9/N, tức kỳ **kết thúc** vào năm N (khác năm dương lịch; ví dụ 2026 = 01/10/2025 – 30/9/2026). Từ năm báo cáo **2026**, "Số sự kiện" và "Lượt đăng ký tham dự" **tự đếm** từ `events`/`registrations`, không nhập tay; năm 2025 trở về trước giữ số nhập tay ("số liệu đã báo cáo").

  **Quy tắc đếm (áp dụng cho hai số tự động của năm):** (1) chỉ đếm sự kiện **đã bắt đầu** (`ngay_bat_dau` ≤ giờ Việt Nam hiện tại, nên số của năm đang chạy tăng dần); (2) không đếm sự kiện hủy/nháp và đăng ký của chúng (hiện hệ thống chưa có trạng thái này, quy tắc giữ sẵn); (3) chỉ đăng ký `active`; một người trong một sự kiện chỉ 1 lượt, đăng ký 3 sự kiện = 3 lượt; (4) trang báo cáo ghi "Số liệu tính đến <ngày giờ>". **Hệ quả: xóa một sự kiện (kể cả sự kiện thử) làm số của năm tự động giảm theo** vì số được đếm trực tiếp, không lưu bản sao.

  **Chốt chặn mới khi `APP_ENV=production`** (dev/test không đổi): app **từ chối khởi động** (báo lỗi rõ trong log/console, không in giá trị bí mật) nếu `SECRET_KEY` trống hoặc là `dev-secret-key`; nếu **chưa có** super_admin đang hoạt động thì `ADMIN_DEFAULT_PASSWORD` phải khác trống, khác `admin123` và dài ≥ 12 ký tự; nếu **đã có** super_admin đang hoạt động thì app không tự tạo lại tài khoản `admin` và không cần `ADMIN_DEFAULT_PASSWORD`. App cũng không còn tự tạo sự kiện "Su kien mac dinh" khi chạy thật.

  **Nhánh dùng để `git pull` trên server:** tôi (người soạn tài liệu) **không đọc được server** nên chưa xác nhận. Trên máy dev, mọi nhánh cục bộ đang theo dõi remote `web-event` (https://github.com/lethihanhuyen-debug/hanhuyen-web-event.git); remote `origin` (event-chatbot.git) là bản cũ, `main` của nó thua xa. Dự kiến server pull **`web-event` / `main`**. BẮT BUỘC xác nhận ở bước 0 rồi ghi lại vào đây: `Remote: ________  Nhánh: ________`.

  Làm **đúng thứ tự** (mỗi bước xong mới sang bước sau; **chưa push/merge cho tới khi chủ dự án duyệt**):
  1. **Trên máy dev — merge và push (sau khi được duyệt):** `web-event/main` (sau `git fetch web-event`, 17/12/2026) chỉ hơn nhánh `bao-cao-thong-ke` 3 commit **merge** (PR #13, #14, #15, do chủ dự án merge ngày 25/11, 30/11, 15/12); nội dung các PR này đã có sẵn trong nhánh nên `web-event/main` **không có thay đổi file nào** mà nhánh chưa có, không có migration, không có thư viện hay biến `.env` mới. Đã merge `web-event/main` vào `bao-cao-thong-ke` trên máy dev (commit `0f83040`, không xung đột, cây file không đổi) và chạy lại toàn bộ test. Khi được duyệt: `git fetch web-event`, `git checkout main`, `git merge bao-cao-thong-ke` (tiến thẳng, không xung đột), chạy lại toàn bộ test **trên DB `checkin_event_test`**, rồi `git push web-event main`. Đảm bảo `.env`, `backups/`, `so-lieu-bao-cao*.json`, thư mục `bao-cao-thong-ke/` gốc và `event_9_certificate.png` **không** nằm trong commit (`git status` không liệt kê chúng ngoài file ảnh chưa theo dõi; chúng đã được `.gitignore` chặn, riêng ảnh chứng chỉ thì tự không `git add`).
  2. **Trên server — bước 0, xác nhận nhánh:** đặt đường dẫn dự án (mặc định `C:\apps\eventcheckin`; **đổi nếu server đặt chỗ khác**): `$App = "C:\apps\eventcheckin"; cd $App`, rồi `git remote -v`, `git branch --show-current`, `git status --short` (không được có file code bị sửa tay; nếu có, dừng lại hỏi) và **ghi lại mã bản đang chạy**: `git rev-parse HEAD` → lưu vào ghi chú (dùng để quay lại ở bước 12). Ghi remote + nhánh vào ô trống ở trên.
  2b. **Kiểm tra m006–m009 đã thật sự chạy trên DB chưa (chỉ đọc, KHÔNG suy ra từ commit)**: code mới không có nghĩa migration đã chạy. Làm được khi server **CHƯA `git pull`**. Cách 1 — dùng chính code của migration (4 migration này đã có sẵn trong bản đang chạy; mỗi lệnh chỉ đọc, mã thoát 0 + dòng `OK` là đạt, `CHƯA ĐỦ: ...` liệt kê cái còn thiếu):
     ```powershell
     $App = "C:\apps\eventcheckin"   # đổi nếu dự án nằm chỗ khác
     Set-Location $App
     foreach ($m in "m006_phan_quyen","m007_certificate_token","m008_event_image_size","m009_huy_dang_ky") { Write-Host "== $m"; & "$App\.venv\Scripts\python.exe" -m "event_checkin.migrations.$m" --check }
     ```
     Cách 2 — SQL chỉ SELECT, không phụ thuộc code (mỗi dòng `DAT`/`CHUA`; mọi dòng `DAT` thì migration đó đã chạy đủ, có kiểm cả dữ liệu: role hợp lệ, mọi chứng chỉ có token, không còn link `/static/certificates/generated/`). **Không dùng `mysql ... < file.sql`** (PowerShell không hỗ trợ toán tử `<`, và gõ `-p<mật khẩu>` làm lộ mật khẩu); dùng script Python đọc kết nối từ `.env` của dự án, không in mật khẩu, không nhận mật khẩu qua dòng lệnh, phiên READ ONLY và từ chối mọi câu không phải SELECT.
     **Cần chép đúng 3 file** từ máy dev (thư mục `scripts\` của nhánh `bao-cao-thong-ke`) lên server, vào **một thư mục ngoài dự án** (ví dụ `C:\tam\kiemtra`, để `git pull` không báo xung đột file chưa theo dõi và không phải xóa gì sau đó):
     - `scripts\kiem_tra_migration.py` (chạy file SQL)
     - `scripts\kiem_tra_migration.sql` (câu SELECT kiểm tra; **phải nằm cùng thư mục** với file `.py`, hoặc chỉ đường dẫn bằng `--sql`)
     - `scripts\kiem_tra_truoc_cap_nhat.py` (kiểm tra bảo mật, dùng ở bước 5)

     ```powershell
     & "$App\.venv\Scripts\python.exe" C:\tam\kiemtra\kiem_tra_migration.py --thu-muc $App
     ```
     `--thu-muc` là thư mục dự án có `.env` (đổi theo server). In mỗi dòng `DAT`/`CHUA` rồi dòng KẾT QUẢ; mã thoát 0 = đạt cả 23 mục. Nếu thiếu hẳn một cột mà câu kiểm tra dữ liệu cần (ví dụ `certificates.token` của m007), script báo "CHƯA đạt -- cột không tồn tại" thay vì liệt kê từng dòng: khi đó dùng Cách 1 để biết chi tiết. Nếu bắt buộc dùng client `mysql` gốc, dùng lệnh `source` bên trong client (nó hỏi mật khẩu, không lộ): `mysql -u <user> -p <tên_db>` rồi gõ `source C:/tam/kiemtra/kiem_tra_migration.sql`; hoặc từ PowerShell: `cmd /c 'mysql -u <user> -p <tên_db> < C:\tam\kiemtra\kiem_tra_migration.sql'` (vẫn hỏi mật khẩu, không gõ mật khẩu vào lệnh).
     Dòng `CHUA` của migration nào thì phải chạy migration đó (theo thứ tự m006 → m009) **sau khi sao lưu** và **trước khi** khởi động lại app với code mới. Không có bảng ghi lịch sử migration nên không thể biết "đã chạy lúc nào", chỉ biết cấu trúc/dữ liệu đã đạt hay chưa.
  3. **Sao lưu trước** (database và source), như các đợt trước: `Start-ScheduledTask -TaskName "CheckinEvent-DB-Backup"` (hoặc `C:\backups\backup-db.ps1`), sao chép thư mục source và **cả file `.env`** sang nơi an toàn; sao lưu `event_checkin\static\events`, `event_checkin\static\certificates\templates`, `instance\` (theo mục 9 → Cập nhật code). **Không chạy migration khi chưa có bản sao lưu.**
  4. **Xuất JSON từ trang báo cáo cũ:** mở `bao-cao-thong-ke\admin.html` **bằng đúng trình duyệt đã nhập số liệu** (số đã chỉnh nằm trong localStorage của trình duyệt đó, script không đọc được), bấm **Xuất JSON** để có file `so-lieu-bao-cao.json`. Chép lên server (ví dụ `C:\tam\so-lieu-bao-cao.json`), **không** để trong thư mục dự án (file chứa số liệu thật; `.gitignore` chặn `so-lieu-bao-cao*.json` nhưng đừng dựa vào đó).
  5. **Chạy script kiểm tra bảo mật (chỉ đọc) TRƯỚC khi pull.** Dùng file `kiem_tra_truoc_cap_nhat.py` đã chép vào `C:\tam\kiemtra` ở bước 2b (không cần có trong dự án, không cần chép vào dự án nên không có gì phải xóa trước `git pull`):
     ```powershell
     & "$App\.venv\Scripts\python.exe" C:\tam\kiemtra\kiem_tra_truoc_cap_nhat.py --thu-muc $App
     ```
     Script chỉ chạy `SELECT` trên bảng `admins`, chỉ in `[ĐẠT]` / `[KHÔNG ĐẠT]` (không in SECRET_KEY, mật khẩu hay băm mật khẩu), mã thoát 0 = đạt cả 4 mục: APP_ENV là production; SECRET_KEY đạt; có super_admin đang hoạt động; không tài khoản quản trị nào dùng mật khẩu `admin123`. **Có mục không đạt thì xử lý xong mới cập nhật** (đổi mật khẩu tài khoản dùng `admin123`; đặt SECRET_KEY mới trong `.env`; app mới sẽ từ chối khởi động nếu SECRET_KEY không đạt). Lưu ý: **đổi `SECRET_KEY` làm mọi người đang đăng nhập bị đăng xuất** (cookie phiên ký bằng khóa này) — làm ngoài giờ sự kiện; link chứng nhận và link đặt lại mật khẩu dùng token ngẫu nhiên lưu trong DB nên **không** hỏng.
  6. `git pull <remote> <nhánh>` (đúng cặp đã ghi ở bước 2), rồi `.venv\Scripts\python -m pip install -r requirements.txt` (không có thư viện mới). Nếu git báo lỗi vì file trong `static\events` hoặc `static\certificates` khác bản trên repo, làm như hướng dẫn các đợt trước (đã có bản sao ở bước 3).
  7. **Chạy m010** (chạy lại nhiều lần vẫn an toàn; **không cần khởi động lại app**, trang báo cáo tự kiểm tra lại sau tối đa 30 giây):
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m010_bao_cao_thong_ke --dry-run   # xem sẽ tạo bảng nào
     .venv\Scripts\python -m event_checkin.migrations.m010_bao_cao_thong_ke             # thực hiện
     .venv\Scripts\python -m event_checkin.migrations.m010_bao_cao_thong_ke --check     # mã thoát 0 + dòng "OK" là đạt
     ```
  7b. **Chạy m011** (trang chi tiết sự kiện: chương trình + câu hỏi thường gặp; **sau m010**, và vẫn khi app đang dừng, trước bước khởi động lại). Chỉ TẠO 4 bảng mới `event_chuong_trinh`, `event_faq`, `faq_chung`, `event_faq_setting` (không sửa bảng/cột/dữ liệu nào của event). Chạy lại nhiều lần vẫn an toàn, kể cả khi app đã tự tạo bảng lúc khởi động:
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m011_noi_dung_su_kien --dry-run   # xem sẽ tạo bảng nào
     .venv\Scripts\python -m event_checkin.migrations.m011_noi_dung_su_kien             # thực hiện
     .venv\Scripts\python -m event_checkin.migrations.m011_noi_dung_su_kien --check     # mã thoát 0 + dòng "OK" là đạt (đủ bảng, cột, chỉ mục, khóa ngoại)
     ```
  7c. **Rà mô tả sự kiện TRƯỚC khi mở lại app** (từ bản này, mô tả `events.mo_ta` hiện CÔNG KHAI ở mục "Giới thiệu" và làm mô tả khi chia sẻ link; trước đây không hiện ở đâu ngoài trang quản trị). Script chỉ đọc (một câu `SELECT`):
     ```powershell
     .venv\Scripts\python scripts\liet_ke_mo_ta_su_kien.py            # mỗi sự kiện có mô tả: mã, ngày, tên, 120 ký tự đầu
     .venv\Scripts\python scripts\liet_ke_mo_ta_su_kien.py --day-du    # in đủ nội dung
     ```
     Đọc từng mô tả: có số điện thoại, email, ghi chú nội bộ hay thông tin không muốn công khai thì **sửa/xóa trong Quản trị → Sửa sự kiện** (mở app lại ở bước 9 hoặc tạm sửa trực tiếp trong DB theo hướng dẫn của chủ dự án) rồi mới cho khách vào. Chỉ sang bước 9 khi đã rà xong.
  8. **Nhập số liệu cũ** (chỉ THÊM phần còn thiếu, không ghi đè số đã sửa trên web, không xóa gì, chạy lại không trùng; khóa "2025-2026" tự thành 2026):
     ```powershell
     .venv\Scripts\python scripts\nhap_bao_cao_cu.py --dry-run --json C:\tam\so-lieu-bao-cao.json   # xem trước
     .venv\Scripts\python scripts\nhap_bao_cao_cu.py --json C:\tam\so-lieu-bao-cao.json             # nhập
     ```
     Script đọc file JSON trước (bản đã chỉnh sửa), rồi `bao-cao-thong-ke\data.js` (nếu có trên máy chủ; chép thư mục này lên hoặc dùng `--data-js <đường dẫn>`) để bổ sung phần còn thiếu. Thêm `--no-data-js` nếu không muốn đọc `data.js`.
  9. **Khởi động lại:** kiểm tra `.env` production có `SECRET_KEY` đạt (và `ADMIN_DEFAULT_PASSWORD` ≥ 12 ký tự nếu chưa có super_admin), rồi `Restart-Service EventCheckinApp`. Nếu dịch vụ không lên: đọc `logs\app.log` — dòng bắt đầu bằng "Từ chối khởi động" nói rõ thiếu gì (không in giá trị); sửa `.env` rồi khởi động lại.
      **Khi `APP_ENV=production`, các cấu hình đổi theo:** cookie phiên đặt `Secure` (trình duyệt **chỉ gửi cookie qua HTTPS**), `PREFERRED_URL_SCHEME=https` (link tuyệt đối trong email dùng `https://`), tin các header `X-Forwarded-*` của IIS nhưng **chỉ** khi kết nối đến từ chính máy này, ghi log vào `logs\app.log`, tắt dòng log `[DEV] Link đặt lại mật khẩu`, cộng các chốt chặn bảo mật mới ở trên. **Nếu web đang chạy HTTP thuần (không có HTTPS) mà đặt `APP_ENV=production`, đăng nhập sẽ không giữ được** (cookie `Secure` bị trình duyệt bỏ, bị đưa về trang đăng nhập liên tục). Chỉ bật production khi truy cập qua `https://` (mục 5–6) — nếu server đang chạy HTTP thử nghiệm, để `APP_ENV=development` cho tới khi có SSL, và ghi nhớ khi đó các chốt chặn bảo mật không có tác dụng. `app.run(debug=True)` chỉ chạy khi gọi thẳng `python app.py`; dịch vụ chạy qua waitress (`wsgi.py`) nên không bật debug, không phụ thuộc `APP_ENV`.
  10. **Đối chiếu:** (a) mở `/admin/bao-cao-thong-ke`, chọn năm 2026 (= 01/10/2025 – 30/9/2026, chính là khóa "2025-2026" của báo cáo cũ): các số nhập tay khớp báo cáo cũ; (b) với năm 2026: "Số sự kiện" và "Lượt đăng ký" khớp SQL chỉ-SELECT bên dưới, có dòng "Số liệu tính đến"; (d) chạy `m010 --check`; (e) vào `/admin`, đăng ký thử, check-in thử như checklist mục 8 để chắc phần cũ không bị ảnh hưởng.
      ```sql
      SET @bay_gio = '2026-12-17 15:30:00';   -- sửa thành giờ Việt Nam hiện tại
      SELECT DATE_FORMAT(e.ngay_bat_dau, '%Y-%m') AS thang, COUNT(DISTINCT e.id) AS so_su_kien,
             COUNT(DISTINCT r.event_id, r.ma_cbsv) AS luot_dang_ky
      FROM events e LEFT JOIN registrations r ON r.event_id = e.id AND r.trang_thai = 'active'
      WHERE e.ngay_bat_dau >= '2025-10-01 00:00:00' AND e.ngay_bat_dau < '2026-10-01 00:00:00'
        AND e.ngay_bat_dau <= @bay_gio
        AND LOWER(COALESCE(e.trang_thai, '')) NOT IN ('cancelled','canceled','draft','da_huy','huy','nhap')
      GROUP BY DATE_FORMAT(e.ngay_bat_dau, '%Y-%m') ORDER BY thang;
      ```
  11. **Sự kiện thử/demo trong DB thật:** chạy câu SELECT liệt kê sự kiện có tên chứa test/demo/thử (xem hướng dẫn của chủ dự án) và quyết định trước khi công bố số năm 2026: hiện **chưa có** cơ chế loại trừ khỏi báo cáo (xóa sự kiện sẽ xóa luôn đăng ký, check-in, chứng chỉ của nó).
  12. **Quay lại bản cũ nếu có sự cố:** (a) code: trên server `git status --short` (xem có file lạ), rồi `git reset --hard <mã_HEAD_đã_ghi_ở_bước_2>` và `Restart-Service EventCheckinApp` — `reset --hard` **không** xóa các file không nằm trong git (`.env`, `instance\`, ảnh sự kiện, chứng chỉ đã tạo) nhưng sẽ bỏ mọi sửa tay trên file đang theo dõi, nên phải kiểm tra `git status` trước; (b) database: hai bảng `bc_nam`, `bc_so_lieu` **không cần xóa** — code cũ không biết đến chúng nên chạy bình thường; **không** `DROP` nếu chưa hỏi; (c) chỉ khi dữ liệu bị hỏng mới khôi phục DB từ bản sao lưu ở bước 3 (mất mọi đăng ký/check-in phát sinh từ lúc sao lưu — cân nhắc kỹ); (d) `.env`: code cũ vẫn chạy với `.env` mới, không cần hoàn tác.
  - **Chưa chạy m010** thì **chỉ** module báo cáo báo bảo trì (503); mọi trang khác (đăng ký, check-in, chứng chỉ, quay số, quản trị) chạy bình thường. App ghi dòng `Chưa chạy migration m010` vào `logs\app.log` lúc khởi động. m010 **không** nằm trong banner đỏ/chặn toàn hệ thống như m006–m009.
  - Số liệu báo cáo (bảng `bc_`) cần nằm trong bản sao lưu DB định kỳ như mọi bảng khác. Không còn file `data.js` hay `localStorage`; thư mục `bao-cao-thong-ke` cũ không được đưa lên web.
  - Hai người cùng sửa một năm: người lưu sau nhận thông báo "vừa được ... sửa", số của họ chưa được lưu và có nút tải lại bản mới.
- **Bản cập nhật mã QR + check-in tại chỗ (migration m012)**: đăng ký xong có mã QR (hiện trên trang + gửi email), check-in quét được QR, người chưa đăng ký check-in tại chỗ được. Đối tượng "Cán bộ"/"Sinh viên" bắt buộc email `@hcmussh.edu.vn` (đăng ký cũ giữ nguyên). m012 thêm `registrations.qr_token` (collation `ascii_bin`, phân biệt hoa thường), `registrations.email`, `checkin_records.checkin_type`; sinh mã cho đăng ký đã có (**không** gửi email). Cần chạy xong m001–m011 trước. **Thiếu m012 thì mọi trang báo bảo trì**, nên làm đúng thứ tự:
  1. Sao lưu DB (mục 2.3) và source.
  2. `Stop-Service EventCheckinApp`, rồi `git pull`.
  3. `.venv\Scripts\python -m pip install -r requirements.txt` (thư viện mới: `segno`, `google-auth`, `requests` và các gói đi kèm).
  4. Chạy m012:
     ```powershell
     .venv\Scripts\python -m event_checkin.migrations.m012_qr_va_walk_in --dry-run   # xem sẽ thêm gì
     .venv\Scripts\python -m event_checkin.migrations.m012_qr_va_walk_in             # thực hiện (chạy lại nhiều lần vẫn an toàn)
     .venv\Scripts\python -m event_checkin.migrations.m012_qr_va_walk_in --check     # mã thoát 0 + dòng "OK" là đạt
     ```
  5. `Start-Service EventCheckinApp`. Đăng ký thử một người: trang hiện mã QR, email đến nơi, quét mã ở trang check-in được.
  - **"Sự kiện của tôi"** (tùy chọn, người có email `@hcmussh.edu.vn` xem lại mã QR):
    1. Ở [Google Cloud Console](https://console.cloud.google.com/apis/credentials) tạo **OAuth client ID** loại *Web application*, thêm **Authorized JavaScript origins** là địa chỉ web (ví dụ `https://TEN-MIEN-EVENT`). Màn hình đồng ý (OAuth consent screen) để loại *Internal* nếu tổ chức Google của trường cho phép.
    2. Thêm `GOOGLE_CLIENT_ID=...` vào `.env` rồi `Restart-Service EventCheckinApp`. Bỏ trống thì tính năng và link trên menu tự ẩn.
    3. Máy chủ phải gọi ra được `https://www.googleapis.com` (xác thực ID token); trình duyệt người dùng tải `https://accounts.google.com/gsi/client`.
  - **Ở bàn check-in:** máy quét USB gõ chuỗi QR vào ô nhập như bàn phím, nên phải **tắt bộ gõ tiếng Việt (Unikey...) và Caps Lock**. Nút "Quét bằng camera" cần mở trang bằng `https://` và cho phép camera (thư viện jsQR 1.4.0 nằm sẵn ở `event_checkin\static\vendor\jsqr`, không tải từ ngoài).
  - **Check-in tại chỗ:** người chưa đăng ký được staff bấm "Check-in tại chỗ" rồi nhập thông tin. Không tạo đăng ký nên không tính vào số đăng ký, số chỗ, báo cáo thống kê và API KPI; vẫn được chứng chỉ và quay số. Người bị hủy đăng ký **và chặn** thì không check-in tại chỗ được. Người đã có trong hệ thống mà nhập email khác: chứng chỉ của sự kiện đó gửi đến email vừa nhập, thông tin cũ không bị ghi đè.
  - Email xác nhận dùng chung tài khoản SMTP với email chứng chỉ. Sự kiện đông người đăng ký có thể làm hết **hạn mức gửi trong ngày** (Gmail thường khoảng 500, Google Workspace khoảng 2000), khi đó chứng chỉ cũng không gửi được cho đến hôm sau.
  - Chưa cấu hình mail hoặc gửi lỗi: đăng ký vẫn thành công, lỗi ghi ở `logs\app.log`.

- **Gia hạn SSL**: tự động qua Scheduled Task của win-acme, không cần làm gì thêm trừ khi domain đổi hoặc chứng chỉ gặp lỗi (kiểm tra bằng `wacs.exe` → renew manually nếu nghi ngờ).
- **Giám sát**: định kỳ xem `Get-Service EventCheckinApp, MariaDB, W3SVC` để chắc cả 3 đang `Running`.

- **Tạo tài khoản đầu tiên / khôi phục super_admin (bước d phân quyền)**:
  - Sau khi chạy m006, tài khoản cũ tự thành `super_admin`. Có thể tạo thêm tài khoản ngay trong web: đăng nhập super_admin → **Quản trị → Quản lý tài khoản**.
  - Tạo tài khoản bằng dòng lệnh khi cần: `.venv\Scripts\python scripts\tao_tai_khoan.py <tên> <staff|admin|super_admin>` (tự in tên DB đang dùng; không có `--password` thì sinh mật khẩu ngẫu nhiên in một lần).
  - **Super_admin quên mật khẩu hoặc bị khóa**: chạy trên máy chủ `.venv\Scripts\python scripts\reset-superadmin.py <tên_đăng_nhập>` — đặt mật khẩu tạm (in một lần), bật buộc đổi mật khẩu, mở khóa, đăng xuất mọi phiên cũ và ghi nhật ký.
  - **Quên mật khẩu qua email** dùng đúng cấu hình gửi thư sẵn có (`MAIL_USERNAME`, `MAIL_PASSWORD` trong `.env`). Chưa cấu hình thì người dùng vẫn thấy câu "Đã gửi liên kết đặt lại mật khẩu…" nhưng không có thư nào được gửi; khi đó dùng chức năng "Đặt lại mật khẩu" của super_admin. Ở môi trường dev (không phải production) liên kết đặt lại được in vào cửa sổ log để thử.
  - Đường dẫn trong thư là địa chỉ tuyệt đối dựng từ domain mà người dùng đang truy cập; sau IIS/ARR cần giữ cấu hình `X-Forwarded-Proto/Host` hiện có thì liên kết mới đúng `https://…`.
  - Chỉ mục `audit_logs (action, created_at)` dùng cho giới hạn quên mật khẩu **đã có sẵn trong m006**.

## 10. API KPI cho hệ thống thống kê bên ngoài (tùy chọn)

API chỉ đọc, trả **số sự kiện** và **lượt đăng ký** theo năm báo cáo. Không có dữ liệu cá nhân. Mặc định TẮT (chưa có khóa nào).

**Tạo khóa:** đăng nhập bằng tài khoản **super_admin** → trang Quản trị → thẻ **Khóa API** (`/admin/api-key`) → **Tạo khóa mới**. Khóa chỉ hiện MỘT LẦN, hãy sao chép ngay; DB chỉ lưu băm sha256 nên không xem lại được. Tạo khóa mới thì khóa cũ bị thu hồi ngay; có nút **Thu hồi khóa** để tắt API. Mọi thao tác ghi vào Nhật ký hoạt động. Bảng `api_keys` là bảng mới, tự tạo khi app khởi động (không cần chạy migration, không đụng bảng cũ). Không cần sửa `.env`.

**Gọi (từ backend của web thống kê, qua HTTPS; không đặt khóa trong JavaScript của trình duyệt):**

```
GET https://<tên-miền>/api/kpi/tong-quan?nam=2026
Authorization: Bearer <khóa>        (hoặc header X-API-Key: <khóa>)
```

`nam` là năm báo cáo N = 01/10/(N-1) – 30/9/N; bỏ trống thì lấy năm báo cáo hiện tại. Kết quả:

```json
{"success": true, "nam": 2026, "ky": {"tu": "2025-10-01", "den": "2026-09-30"},
 "so_su_kien": 12, "luot_dang_ky": 340, "tinh_den": "2026-12-18T10:30:00"}
```

Quy tắc đếm: chỉ sự kiện đã bắt đầu (giờ Việt Nam), bỏ sự kiện hủy/nháp, chỉ đăng ký còn hiệu lực, một người trong một sự kiện tính 1 lượt (3 sự kiện = 3 lượt). Lỗi: 404 chưa có khóa (API tắt), 401 sai/thiếu khóa, 400 `nam` không hợp lệ, 429 quá giới hạn (mặc định 60 lần/phút mỗi IP, `KPI_API_RATE_LIMIT`, tính cả lần sai khóa). Gợi ý: web thống kê gọi mỗi 1–5 phút và lưu tạm kết quả.
