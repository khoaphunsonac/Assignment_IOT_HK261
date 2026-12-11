# Giao diện local và AI trên Gateway (T09, T10, N06)

Hai chương trình chạy trên laptop Gateway, cùng nối broker Mosquitto local:

| File | Vai trò |
|---|---|
| `App/IOT/gateway/ai_events.py` | Đọc `room1/telemetry`, phát hiện sự kiện, gửi lên `room1/event` (bridge chuyển tiếp lên `room1-gateway` trên CoreIOT) |
| `App/IOT/gateway/ui/app.py` | Giao diện Streamlit: giám sát, điều khiển tại chỗ, nhật ký sự kiện AI, thu dữ liệu TinyML |

## Cài đặt

Trong `.venv` ở thư mục gốc repo:

```powershell
pip install paho-mqtt==1.6.1 "streamlit>=1.37"
pip install -r App/IOT/ai/requirements.txt      # cho Isolation Forest trong ai_events.py
```

## Chạy

Broker phải đang chạy (`mosquitto -c App\IOT\gateway\mosquitto.conf -v`). Mỗi lệnh một terminal, ở thư mục gốc repo:

```powershell
python App/IOT/gateway/ai_events.py
streamlit run App/IOT/gateway/ui/app.py
```

Giao diện mở ở `http://localhost:8501`. Giao diện vẫn mở được trước khi bật broker; client MQTT tự nối lại.

## AI phát hiện sự kiện (`ai_events.py`)

| Sự kiện | Điều kiện | Tham số (mặc định) |
|---|---|---|
| `waste_energy` | Phòng trống mà quạt hoặc đèn vẫn bật quá lâu | `--waste-s 120` (giây) |
| `sensor_stuck` | DHT20 (nhiệt độ và độ ẩm) hoặc cảm biến ánh sáng trả cùng một giá trị nhiều mẫu liên tiếp | `--stuck-k 60` (số mẫu) |
| `node_offline` | Mất Node A (`node_a_online = false`) hoặc không có telemetry quá lâu | `--offline-s 30` (giây) |
| `anomaly_ml` | Isolation Forest (`ai_ml.py`, model `App/IOT/ai/models/iforest.joblib`) báo bất thường liên tiếp | |

Mỗi sự kiện chỉ gửi một lần cho đến khi điều kiện hết. Khi demo nhóm dùng ngưỡng ngắn để thấy nhanh:

```powershell
python App/IOT/gateway/ai_events.py --waste-s 20 --stuck-k 10 --offline-s 15
```

Test: `python App/IOT/gateway/test_ai_events.py` và `python App/IOT/gateway/test_ai_ml.py`.

## Giao diện (`ui/app.py`)

- Trạng thái ONLINE/OFFLINE của Node A, Node B (kèm phiên bản firmware) và Gateway bridge, cập nhật mỗi giây.
- Số đo và trạng thái chấp hành: nhiệt độ, độ ẩm, ánh sáng, hiện diện, mức quạt, đèn, chế độ.
- **Nhật ký sự kiện AI** (N06): 20 sự kiện gần nhất từ `room1/event`, kèm phản hồi lệnh gần nhất trên `room1/cmd/resp`.
- **Điều khiển tại chỗ:** Quạt 0/1/2, Bật đèn, Tắt đèn, Về auto. Lệnh gửi lên `room1/cmd` với `id` dạng `ui-<n>`, dùng được cả khi mất Internet.
- **Thu dữ liệu TinyML** (T05): bấm "Bắt đầu ghi" tạo file `App/IOT/ai/data/raw/<YYYYMMDD_HHMMSS>.csv`; gạt "Đang tạo bất thường" để gán nhãn 1; tắt gạt thì chờ nguội 300 s trước khi ghi nhãn 0 tiếp.
