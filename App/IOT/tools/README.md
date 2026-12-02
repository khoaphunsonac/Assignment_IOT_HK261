# Hướng dẫn sử dụng công cụ đo đạc (measure.py - Issue #67)

Tác giả: Tuấn (TV2 - Gateway)  
Mục đích: Thu thập số liệu thực nghiệm phục vụ **Chương 4 Báo cáo đồ án** theo yêu cầu mục 13 tài liệu dự án và mục 4 `TASKS_W3.md`.

---

## 1. Cấu hình biến môi trường
Các tham số được đọc từ `App/IOT/gateway/.env`:
```ini
MQTT_HOST=localhost
MQTT_PORT=1883
COREIOT_HOST=app.coreiot.io
COREIOT_USER=                # Điền email đăng nhập CoreIOT (để trống khi chạy --fake)
COREIOT_PASSWORD=            # Điền mật khẩu CoreIOT (để trống khi chạy --fake)
COREIOT_NODE_B_ID=           # Device ID của room1-node-b trên CoreIOT
COREIOT_JWT=                 # Dùng khi đăng nhập CoreIOT bằng GitHub/Google (không có mật khẩu)
```
Tài khoản đăng nhập CoreIOT bằng GitHub/Google không có mật khẩu, nên user/pass sẽ báo 401. Khi đó lấy JWT từ trình duyệt:
1. Mở app.coreiot.io (đã đăng nhập) → F12 → tab Console.
2. Gõ `localStorage.jwt_token`, chép chuỗi (bỏ dấu nháy) vào `COREIOT_JWT=`. Có hay không có chữ `Bearer ` đều được.

`COREIOT_JWT` được dùng trước, không có thì mới đăng nhập bằng user/pass. JWT hết hạn sau khoảng 2.5 giờ: lấy JWT mới ngay trước buổi đo. Lúc chạy, script in `Dùng COREIOT_JWT trong .env (còn N phút)`. Nếu thấy dòng cảnh báo `Đo qua broker local, số liệu KHÔNG dùng cho báo cáo` thì dừng lại sửa `.env`.

> [!IMPORTANT]
> Tuyệt đối không commit giá trị thật của `COREIOT_USER`, `COREIOT_PASSWORD`, `COREIOT_JWT` lên Git.

---

## 2. Các lệnh đo con

Mọi lần hỏi telemetry và gửi RPC đi chung một kết nối HTTPS giữ mở (giống dashboard trên trình duyệt). Trước mỗi lệnh `latency_cmd`, nếu kết nối đang đóng thì có 1 request làm nóng, không tính giờ. Số đo trước 2/12 mở kết nối mới cho mỗi request nên không so trực tiếp được.

### 2.1. Đo độ trễ dữ liệu lên Cloud (`latency_up`)
- **Chế độ thật (Cloud):** Đăng nhập CoreIOT lấy JWT token, poll telemetry mới nhất của `room1-node-b` qua REST API (chu kỳ 200ms). Độ trễ = thời điểm nhận bản tin - `ts` trong bản tin.
  ```bash
  python App/IOT/tools/measure.py latency_up --n 5
  ```
  Kết quả lưu tại: `Report/data/latency_up.csv`.
- **Chế độ thử nghiệm (`--fake`):** Chạy kiểm thử nhanh trên máy tính với `fake_node_b.py` qua MQTT broker local. Kết quả lưu tại `Report/data/latency_up_fake.csv` (không dùng làm số liệu báo cáo):
  ```bash
  python App/IOT/tools/measure.py latency_up --fake --n 5
  ```

### 2.2. Đo độ trễ lệnh điều khiển hai chiều (`latency_cmd`)
- **Chế độ thật (Cloud):** Gửi RPC `setFan` hai chiều qua REST API CoreIOT (`/api/plugins/rpc/twoway/{device_id}`), đồng thời lắng nghe broker local tại `room1/cmd` và `room1/cmd/resp` để tách riêng độ trễ Local và độ trễ mạng Cloud.
  ```bash
  python App/IOT/tools/measure.py latency_cmd --n 5
  ```
  Kết quả lưu tại: `Report/data/latency_cmd.csv`. Lệnh lỗi hoặc Node B không trả `ok: true` thì ghi `status=error`, không tính độ trễ.
- **Chế độ thử nghiệm (`--fake`):** Gửi RPC và nhận phản hồi trực tiếp trên broker local qua `fake_node_b.py`. Kết quả lưu tại `Report/data/latency_cmd_fake.csv`:
  ```bash
  python App/IOT/tools/measure.py latency_cmd --fake --n 5
  ```

### 2.3. Đo thời gian tự phục hồi khi mất mạng (`recovery`)
- **Chế độ thật (Cloud):** Bấm Enter lúc ngắt mạng/hotspot, bấm Enter lúc bật lại. Script poll REST API CoreIOT tới khi thấy telemetry mới nhất xuất hiện trên Cloud.
  ```bash
  python App/IOT/tools/measure.py recovery --n 3
  ```
  Kết quả lưu tại: `Report/data/recovery.csv`. Chỉ tính bản tin Node B tạo sau lúc bấm Enter lần hai, nên đồng bộ giờ Windows trước khi đo. Quá 180 s thì ghi `status=timeout`.
- **Chế độ thử nghiệm (`--fake`):** Chờ bản tin telemetry kế tiếp trên broker local. Kết quả lưu tại `Report/data/recovery_fake.csv`:
  ```bash
  python App/IOT/tools/measure.py recovery --fake --n 3
  ```

---

## 3. Chạy kiểm thử tự động
```bash
pytest App/IOT/tools/test_measure.py -v
```
