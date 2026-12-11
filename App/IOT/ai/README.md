# AI: dữ liệu, huấn luyện, model

Hai mô hình:

| Mô hình | Chạy ở đâu | Yếu tố | Script train | File xuất |
|---|---|---|---|---|
| MLP nhỏ (TinyML) phát hiện bất thường nhiệt độ, độ ẩm | Node A (TensorFlow Lite Micro) | T04, T05 | `train/train_tinyml.py` | `models/tinyml_model.h`, `.tflite`, `norm.json` |
| Isolation Forest trên vi sai `[dT, dH, dlight]` | Gateway (`gateway/ai_ml.py`, gọi từ `ai_events.py`) | T09 | `train/train_iforest.py` | `models/iforest.joblib` |

## Cài đặt

Ở thư mục gốc repo, trong `.venv`:

```powershell
pip install -r App/IOT/ai/requirements.txt
```

`scikit-learn` cố định ở 1.7.2 cho khớp với `iforest.joblib`; dùng bản khác sẽ báo `InconsistentVersionWarning` khi nạp model.

## Dữ liệu

- `data/raw/*.csv`: mỗi dòng `temperature,humidity,label`, không có tiêu đề. Nhãn 1 là lúc cố tình tạo bất thường (nắm tay quanh DHT20), nhãn 0 là bình thường.
- `data/mqtt_log/`: log `mosquitto_sub` gốc và file `.txt` ghi các khoảng nhãn 1.

Ba cách thu:

1. Giao diện local: phần "Thu dữ liệu TinyML" trong `streamlit run App/IOT/gateway/ui/app.py`, bấm "Bắt đầu ghi", gạt "Đang tạo bất thường" khi nắm tay vào cảm biến.
2. Qua MQTT: ghi `mosquitto_sub -t room1/telemetry` ra file `.log`, rồi `python App/IOT/ai/tools/mqtt_to_csv.py <file.log>`.
3. Qua Serial (khi không có Node B): `python App/IOT/ai/tools/serial_to_csv.py <file.log>`.

Sau mỗi khoảng nhãn 1, các script bỏ một khoảng chờ nguội (mặc định 300 s với MQTT, 180 s với Serial) để cảm biến về bình thường. Quy trình thu từng buổi: [`docs/THU_DU_LIEU_TINYML.md`](../../../docs/THU_DU_LIEU_TINYML.md).

## Huấn luyện TinyML

```powershell
python App/IOT/ai/train/train_tinyml.py
python App/IOT/ai/train/check_model.py
```

- Chia train/test theo file (buổi thu), không chia ngẫu nhiên từng dòng; mặc định file test là `mqtt_20261119_sang2.csv` (`--test-file` để đổi).
- Chuẩn hóa `(x - mean) / std` tính trên tập train; mean, std và ngưỡng 0,5 được ghi vào `tinyml_model.h` để firmware chuẩn hóa y hệt.
- `check_model.py` kiểm mảng trong `.h` khớp từng byte với `.tflite`, chạy `.tflite` trên tập test và in PASS/FAIL.

Xong thì nạp lại Node A, không cần sửa code firmware.

## Huấn luyện Isolation Forest

```powershell
python App/IOT/ai/train/train_iforest.py
```

Chỉ train trên mẫu nhãn 0, đặc trưng là vi sai so với mẫu cách khoảng 30 s. Model ghi ra `models/iforest.joblib`; `ai_events.py` tự nạp khi chạy.

## Test

```powershell
python -m pytest App/IOT/ai/train/test_train_tinyml.py
```
