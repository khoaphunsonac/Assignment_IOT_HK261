# Assignment IoT HK261

Bài tập lớn môn Phát triển Ứng dụng Internet of Things (CO3037), lớp L01, học kỳ 261. GVHD: TS. Lê Trọng Nhân.

**Đề tài:** Giám sát và điều hòa phòng học, dùng ESP-NOW, TinyML và OTA.

Node A đo nhiệt độ, độ ẩm, ánh sáng, chuyển động và chạy TinyML. Node A gửi số đo qua ESP-NOW cho Node B. Node B điều khiển quạt, đèn, LCD, chạy webserver và gửi dữ liệu qua MQTT cho Gateway Python trên laptop. Gateway đẩy dữ liệu lên CoreIOT, nhận lệnh và ngưỡng từ dashboard và RuleChain, chạy AI phát hiện sự kiện, phân phối OTA cho Node B.

```
Node A ──ESP-NOW──> Node B ──MQTT (Mosquitto)──> Gateway Python ──> CoreIOT
(cảm biến, TinyML)  (quạt, đèn, LCD, web)          │                (dashboard, RuleChain)
                                                   └──> Giao diện local (Streamlit)
```

## Sản phẩm nộp

| Mục | Link |
|---|---|
| Báo cáo | [`Report/`](Report/README.md) (LaTeX), bản PDF nộp kèm |
| Video demo (khoảng 10 phút, có thuyết minh) | [Google Drive](https://drive.google.com/file/d/1a8wjMFGImlgGGywlNezHczlDznhSUSBy/view?usp=sharing) |
| Video minh chứng từng phần | [Thư mục Google Drive](https://drive.google.com/drive/folders/1dF4dOPQ5eTS5Xnho3PjV-_54HnR3kzfg?usp=sharing) |
| Dashboard CoreIOT (public) | [Room 1](https://app.coreiot.io/dashboard/d89e63c0-dd7f-11f1-9298-f795494fee72?publicId=15a19210-cb92-11f1-93c2-abfd9e7a28d9) |

Bảng tự đánh giá các yếu tố công nghệ (T04–T15, N06) kèm mốc thời gian minh chứng trong video nằm ở đầu báo cáo.

## Chạy nhanh

Hướng dẫn đầy đủ, có log mong đợi: [`docs/HUONG_DAN_CHAY_HE_THONG.md`](docs/HUONG_DAN_CHAY_HE_THONG.md). Tóm tắt (Windows, PowerShell, ở thư mục gốc repo):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install paho-mqtt==1.6.1 "streamlit>=1.37"
pip install -r App/IOT/ai/requirements.txt
```

1. Chép `App/IOT/firmware/common/secrets.example.h` thành `secrets.h`, điền WiFi hotspot 2.4 GHz và IP laptop.
2. Chép `App/IOT/gateway/.env.example` thành `.env`, điền token thiết bị `room1-gateway` trên CoreIOT.
3. Mỗi lệnh dưới đây chạy trong một terminal riêng:

```powershell
mosquitto -c App\IOT\gateway\mosquitto.conf -v
python App/IOT/gateway/bridge.py
python App/IOT/gateway/ai_events.py
streamlit run App/IOT/gateway/ui/app.py
```

4. Nạp Node B rồi Node A bằng PlatformIO: xem [`App/IOT/firmware/README.md`](App/IOT/firmware/README.md).

Không có board: chạy `python App/IOT/gateway/fake_node_b.py` thay cho 2 node.

Đường dẫn thư mục repo không được có dấu tiếng Việt, nếu không toolchain ESP32 báo `Invalid argument`.

## Tài liệu

| File | Nội dung |
|---|---|
| [docs/CONTRACT.md](docs/CONTRACT.md) | **Bắt buộc đọc.** Topic MQTT, key, lệnh, gói ESP-NOW dùng chung |
| [docs/HUONG_DAN_CHAY_HE_THONG.md](docs/HUONG_DAN_CHAY_HE_THONG.md) | Chạy cả hệ thống từng bước, kiểm tra nhanh, đổi ngưỡng |
| [docs/huong_dan/firmware.md](docs/huong_dan/firmware.md) | Nạp Node A, Node B, testcase firmware, OTA |
| [docs/huong_dan/gateway.md](docs/huong_dan/gateway.md) | Bridge, lưu tạm và gửi bù, OTA phía Gateway, Isolation Forest, đo đạc |
| [docs/huong_dan/coreiot_web.md](docs/huong_dan/coreiot_web.md) | Dashboard, RuleChain, webserver và LCD trên Node B |
| [docs/THU_DU_LIEU_TINYML.md](docs/THU_DU_LIEU_TINYML.md) | Thu dữ liệu có nhãn cho TinyML |
| [docs/LOI_THUONG_GAP.md](docs/LOI_THUONG_GAP.md) | Lỗi hay gặp và cách sửa |

## Cấu trúc thư mục

```
docs/                       CONTRACT, hướng dẫn chạy, lỗi thường gặp
App/IOT/
  firmware/
    common/                 espnow_packet.h, secrets.example.h dùng chung 2 node
    node_a/                 PlatformIO Node A: cảm biến, ESP-NOW, TinyML
    node_b/                 PlatformIO Node B: quạt, đèn, LCD, MQTT, webserver, OTA
    espnow_rx_test/         Node B giả chỉ nhận ESP-NOW, để test Node A
    webserver_test/         thử webserver riêng
  gateway/                  bridge.py, ai_events.py, ai_ml.py, OTA, lưu tạm, fake_node_b.py
    ui/                     giao diện local Streamlit
  ai/                       dữ liệu, script train TinyML và Isolation Forest, model đã xuất
  coreiot/                  export dashboard, 2 RuleChain, SETUP_COREIOT.md
  tools/                    script đo đạc cho chương 4 báo cáo
Report/                     báo cáo LaTeX, Report/data/ chứa số liệu đo thô
```

Mỗi thư mục chính có README riêng.

## Thành viên

| Vai | Người | Phần giữ |
|---|---|---|
| TV1 – Lead + Firmware | Trần Lê Minh | Node A, Node B, ESP-NOW, TinyML trên chip, OTA phía thiết bị |
| TV2 – Gateway | Mai Anh Tuấn | Broker MQTT, cầu nối CoreIOT, lưu tạm và gửi bù, phân phối OTA, Isolation Forest |
| TV3 – AI + giao diện | Hà Minh Phú | AI phát hiện sự kiện trên Gateway, giao diện local, giao diện thu dữ liệu TinyML |
| TV4 – CoreIOT + Webserver | Trần Đăng Khoa | Webserver và LCD Node B, dashboard, RuleChain, cảnh báo, đo độ trễ |

## Quy ước làm việc

- **Docs** (`docs/`, `Report/`, README): push thẳng `main`. Nhớ `git pull` trước khi sửa.
- **Code:** mỗi issue một branch, tên theo số issue, ví dụ `26-node-a-sensor-espnow`. Xong mở PR có dòng `Closes #26` và minh chứng (log, ảnh, video). Minh duyệt rồi merge.
- **Commit** bằng tài khoản GitHub của chính mình (thông báo BTL yêu cầu lịch sử commit thể hiện ai làm gì).
- **Bí mật:** mật khẩu WiFi và token CoreIOT chỉ để trong `secrets.h` hoặc `.env` (đã có trong `.gitignore`). Repo public, commit nhầm là lộ.
- **Dùng AI:** ai dùng cho phần nào thì ghi lại; khai báo đầy đủ ở phụ lục báo cáo.
