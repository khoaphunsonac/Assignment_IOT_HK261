# IOT

Nền tảng theo yêu cầu môn học: CoreIOT (app.coreiot.io) và ESP32-S3 (YoloUNO).
Quy ước dữ liệu giữa các phần: [docs/CONTRACT.md](../../docs/CONTRACT.md).

| Thư mục | Nội dung | Người giữ |
|---|---|---|
| `firmware/common/` | `espnow_packet.h` dùng chung 2 node | TV1 |
| `firmware/node_a/` | Node A: DHT20, PIR, ánh sáng, TinyML, gửi ESP-NOW | TV1 |
| `firmware/espnow_rx_test/` | Node B giả chỉ nhận ESP-NOW, để test Node A (không phải firmware Node B thật) | TV1 |
| `firmware/node_b/` | Node B: quạt, LED RGB, LCD, MQTT, webserver, OTA | TV1 (webserver: TV4) |
| `gateway/` | Python: bridge CoreIOT, lưu tạm và gửi bù, OTA server, AI, `fake_node_b.py` | TV2, TV3 |
| `gateway/ui/` | Giao diện local Streamlit | TV3 |
| `ai/` | Dữ liệu, script train TinyML và Isolation Forest, model đã xuất | TV1, TV2, TV3 |
| `coreiot/` | Export JSON dashboard, RuleChain | TV4 |
| `tools/` | Script đo đạc cho chương 4 báo cáo | TV2, TV4 |

Mỗi thư mục có README riêng: [firmware](firmware/README.md), [gateway](gateway/README.md), [gateway/ui](gateway/ui/README.md), [ai](ai/README.md), [coreiot](coreiot/README.md), [tools](tools/README.md).

## Phần cứng

Board: YoloUNO (ESP32-S3), 2 board. Chân đã kiểm trên board ngày 10/11/2026:

| Node | Module | Cắm vào cổng Grove trên board | Chân |
|---|---|---|---|
| A | Cảm biến ánh sáng | A1-A0 (cổng vàng) | GPIO 1 (ADC1) |
| A | PIR | D4-D3 (cổng trắng) | GPIO 6 |
| A | DHT20 (I2C 0x38) | cổng I2C (cổng đỏ) | SDA 11, SCL 12 |
| B | Quạt mini (PWM) | D6-D5 (cổng trắng) | GPIO 8 |
| B | LED RGB (NeoPixel) | D8-D7 (cổng trắng) | GPIO 10 |
| B | LCD 16x2 (I2C 0x21) | cổng I2C (cổng đỏ) | SDA 11, SCL 12 |
| Cả 2 | LED trên board | (có sẵn) | GPIO 48 |

Cổng Grove có 2 chân tín hiệu, module 1 tín hiệu dùng chân số nhỏ hơn (vd cổng D6-D5 là chân D5 = GPIO 8).

Cảm biến analog chỉ dùng ADC1 (GPIO 1–10), vì ADC2 không đọc được khi WiFi bật.

## Firmware: build và nạp

- PlatformIO, `platform = espressif32@6.9.0` (Arduino core 2.0.17) cho **cả 2 node**. Không dùng bản mới hơn: thư viện TensorFlowLite_ESP32 không build được với core 3.x.
- Trong `platformio.ini` để `monitor_dtr = 0` và `monitor_rts = 0`. Xem log bằng nút Monitor của PlatformIO, **không** dùng extension Serial Monitor (Stop của extension làm board đứng).
- Mật khẩu WiFi: chép `secrets.example.h` thành `secrets.h` rồi điền. `secrets.h` không được commit.
- Mạng: dùng hotspot điện thoại, cả lúc demo.

## Gateway: chạy

Cài Mosquitto 2.x và Python 3.10+, rồi ở thư mục gốc repo:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install paho-mqtt==1.6.1 "streamlit>=1.37"
pip install -r App/IOT/ai/requirements.txt
copy App\IOT\gateway\.env.example App\IOT\gateway\.env   # điền COREIOT_TOKEN, GATEWAY_IP
```

Mỗi lệnh một terminal:

```powershell
mosquitto -c App\IOT\gateway\mosquitto.conf -v
python App/IOT/gateway/bridge.py
python App/IOT/gateway/ai_events.py
streamlit run App/IOT/gateway/ui/app.py
```

Chỉ một máy trong nhóm chạy `bridge.py`: hai máy cùng chạy thì CoreIOT ngắt cả hai. Chi tiết: [`gateway/README.md`](gateway/README.md), [`docs/huong_dan/gateway.md`](../../docs/huong_dan/gateway.md), giao diện và AI: [`gateway/ui/README.md`](gateway/ui/README.md).

## CoreIOT

Chi tiết đầy đủ: [`coreiot/SETUP_COREIOT.md`](coreiot/SETUP_COREIOT.md). Nền tảng là app.coreiot.io (ThingsBoard PE 4.2.0).

**Thiết bị** (tên theo CONTRACT mục 11):

| Tên | Ai tạo | Dữ liệu |
|---|---|---|
| `room1-gateway` | tạo ở Entities → Gateways (Tuấn, #28) | Sự kiện AI (`event_type`, `event_level`, `event_msg`) |
| `room1-node-a` | Gateway tự tạo | Số đo cảm biến, `anomaly_score` |
| `room1-node-b` | Gateway tự tạo | `fan_level`, `light_on`, `mode`, nhận RPC, giữ shared attribute ngưỡng, nhận OTA |
| `room1-test` | tạo tay, tạm thời | Dữ liệu giả từ `fake_telemetry.py`, khi chưa có Gateway |

**Chạy dữ liệu giả** (chưa có Gateway):
```powershell
cd App\IOT\coreiot
pip install paho-mqtt==1.6.1
copy .env.example .env      # dán Access Token của room1-test vào COREIOT_TEST_TOKEN
python fake_telemetry.py
```

**Import dashboard:** Dashboards → **+** → *Import dashboard* → chọn `coreiot/dashboard_room1.json` → gán alias `sensor_node` và `actuator_node` vào device (`room1-test`, hoặc `room1-node-a` / `room1-node-b` khi đã có Gateway).

**RuleChain:** cảnh báo T13 ở `coreiot/rulechain_room1_alarms.json`. Import bằng Rule chains → **+** → *Import rule chain*, rồi thêm node *Rule Chain* trỏ tới nó trong Root Rule Chain (xem SETUP_COREIOT mục 5). T12 `autoFan`/`autoLight` chưa làm.
