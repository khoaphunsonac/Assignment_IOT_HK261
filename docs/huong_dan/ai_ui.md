# Hướng dẫn chạy Giao diện Local & AI Gateway (TV3)

Tài liệu mô tả cách cài đặt, chạy và kiểm thử các module thuộc phần **AI trên Gateway (T09)**, **Giao diện local (T10)** và **Thu dữ liệu TinyML (T05)** theo `CONTRACT.md`.

---

## 1. Danh sách file phụ trách

| File | Chức năng | Issue |
|---|---|---|
| `App/IOT/gateway/ui/app.py` | Giao diện Streamlit: giám sát số đo, trạng thái Node A/Node B/Gateway, điều khiển quạt/đèn/chế độ, thu dữ liệu CSV TinyML và hiển thị nhật ký 20 sự kiện AI gần nhất | #31, #48, #63 |
| `App/IOT/gateway/ai_events.py` | Service phát hiện 3 sự kiện theo luật (`waste_energy`, `sensor_stuck`, `node_offline`) và gọi `check_anomaly_ml(sample)` từ `ai_ml.py` (`#66`), publish lên `room1/event` | #62 |
| `App/IOT/gateway/test_ai_events.py` | Unit test cho `RuleEngine` trong `ai_events.py` (6 testcase) | #62 |

---

## 2. Yêu cầu môi trường

1. **Mosquitto MQTT Broker** (chạy tại `localhost:1883` hoặc cấu hình qua biến môi trường).
2. **Python 3.10 / 3.11** (trong `.venv` của nhóm). Cài các thư viện cần thiết:
   ```powershell
   pip install "streamlit>=1.37" paho-mqtt==1.6.1 pandas scikit-learn joblib numpy
   ```
   *(Nếu chỉ chạy giao diện UI và 3 luật AI cơ bản thì chỉ cần `streamlit>=1.37`, `paho-mqtt==1.6.1`, `pandas`. Thêm `scikit-learn`, `joblib`, `numpy` khi ghép chung `ai_ml.py` của `#66`).*

### Biến môi trường tùy chọn
| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `MQTT_HOST` | `localhost` | Địa chỉ Mosquitto broker |
| `MQTT_PORT` | `1883` | Cổng Mosquitto broker |
| `TINYML_COOLDOWN_S` | `300` | Thời gian (giây) bỏ qua mẫu nhãn `0` sau khi tắt công tắc **Đang tạo bất thường** |

---

## 3. Chạy Unit Test (không cần broker)

Kiểm tra logic 3 luật AI (`waste_energy`, `sensor_stuck`, `node_offline`):

```powershell
python App\IOT\gateway\test_ai_events.py
```

Kết quả mong đợi: `Ran 6 tests ... OK`.

---

## 4. Cách chạy hệ thống (Demo / Test với `fake_node_b.py` hoặc Node B thật)

Mở các cửa sổ Terminal trong `.venv`:

### Bước 1: Bật Mosquitto Broker
```powershell
& "C:\Program Files\mosquitto\mosquitto.exe" -c App\IOT\gateway\mosquitto.conf -v
```

### Bước 2: Chạy Node B (giả lập hoặc board thật)
* Nếu chưa có board thật, chạy giả lập:
  ```powershell
  python App\IOT\gateway\fake_node_b.py
  ```
* *(Tùy chọn)* Giả lập mất Node A sau 10 giây để test `node_offline`:
  ```powershell
  python App\IOT\gateway\fake_node_b.py --node-a-off-after 10
  ```

### Bước 3: Chạy AI phát hiện sự kiện trên Gateway (`ai_events.py`)
* Chạy với ngưỡng mặc định (`waste_energy` = 120s, `sensor_stuck` = 30 mẫu, `node_offline` = 30s):
  ```powershell
  python App\IOT\gateway\ai_events.py
  ```
* Chạy với ngưỡng rút ngắn để test/demo nhanh:
  ```powershell
  python App\IOT\gateway\ai_events.py --waste-s 10 --stuck-k 5 --offline-s 15
  ```
* **Lưu ý khi dùng kèm Isolation Forest (`#66`):** Đảm bảo đã có file model `App/IOT/ai/models/iforest.joblib`. Nếu chưa có, chạy lệnh train trước 1 lần:
  ```powershell
  python App\IOT\ai\train\train_iforest.py
  ```

### Bước 4: Chạy Giao diện Local Streamlit (`ui/app.py`)
```powershell
streamlit run App\IOT\gateway\ui\app.py
```
Mở trình duyệt tại `http://localhost:8501`.

### Bước 5 (Tùy chọn): Đẩy sự kiện lên CoreIOT
Nếu muốn sự kiện từ `room1/event` đồng bộ lên CoreIOT (`room1-gateway` và Alarm `AI Event`), chạy thêm `bridge.py` (đã điền `COREIOT_TOKEN` trong `App/IOT/gateway/.env`):
```powershell
python App\IOT\gateway\bridge.py
```
*(Chỉ chạy 1 `bridge.py` cho mỗi token tại một thời điểm).*

---

## 5. Hướng dẫn sử dụng các tính năng trên Giao diện (`ui/app.py`)

1. **Giám sát trực tiếp (làm mới mỗi 1 giây):**
   * Hiển thị trạng thái **ONLINE / OFFLINE** của **Node A (ESP-NOW)**, **Node B** và **Gateway Bridge**.
   * Hiển thị các thông số: `Nhiệt độ`, `Độ ẩm`, `Ánh sáng (ADC)`, `Hiện diện`, `Mức quạt`, `Đèn phòng`, `Chế độ`.
   * Bảng **Nhật ký sự kiện AI**: hiển thị 20 sự kiện gần nhất nhận từ `room1/event`.
2. **Điều khiển tại chỗ:**
   * Nút `Quạt 0 (Tắt)`, `Quạt 1`, `Quạt 2` (`setFan`).
   * Nút `Bật đèn`, `Tắt đèn` (`setLight`).
   * Nút `Về auto` (`setMode` `"auto"`): chuyển ngay về chế độ tự động mà không cần chờ hết `manual_timeout_s`.
3. **Thu dữ liệu TinyML (`#48`):**
   * Bấm **Bắt đầu ghi** để tạo file mới tại `App/IOT/ai/data/raw/<YYYYMMDD_HHMMSS>.csv` (định dạng `temperature,humidity,label`, không có dòng tiêu đề).
   * Tự động bỏ qua bản tin mất Node A hoặc trùng `seq`.
   * Gạt công tắc **Đang tạo bất thường** để ghi nhãn `1`; khi gạt tắt về `0`, hệ thống tự chờ nguội **300 giây** (`Đang chờ cảm biến nguội: còn X s`) trước khi ghi tiếp nhãn `0`.
   * Kiểm tra lại file CSV bằng `pandas`:
     ```powershell
     python -c "import glob, pandas as pd; f = sorted(glob.glob('App/IOT/ai/data/raw/*.csv'))[-1]; print(pd.read_csv(f, names=['temp', 'humidity', 'label']).head(10))"
     ```

---

## 6. Test nhanh giao diện bằng `mosquitto_pub` (không cần `ai_events.py` / `bridge.py`)

```powershell
# Giả lập 1 sự kiện AI gửi lên room1/event
& "C:\Program Files\mosquitto\mosquitto_pub.exe" -h localhost -t room1/event -m '{\"ts\":1764400000000,\"type\":\"waste_energy\",\"level\":\"warning\",\"msg\":\"Quạt bật quá 2 phút trong khi phòng trống\"}'

# Giả lập trạng thái Gateway Bridge ONLINE / OFFLINE (retained)
& "C:\Program Files\mosquitto\mosquitto_pub.exe" -h localhost -t room1/gateway/status -r -m '{\"state\":\"online\"}'
& "C:\Program Files\mosquitto\mosquitto_pub.exe" -h localhost -t room1/gateway/status -r -m '{\"state\":\"offline\"}'
```