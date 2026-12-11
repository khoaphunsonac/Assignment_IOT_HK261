# Firmware (ESP32-S3, YoloUNO)

Hai project PlatformIO, cùng `espressif32@6.9.0` (Arduino core 2.0.17). Không dùng core 3.x: thư viện TensorFlowLite_ESP32 không build được.

| Thư mục | Nội dung |
|---|---|
| `common/` | `espnow_packet.h` (gói ESP-NOW dùng chung 2 node), `secrets.example.h` |
| `node_a/` | Node A: DHT20, PIR, cảm biến ánh sáng, TinyML (T04), gửi ESP-NOW (T06) |
| `node_b/` | Node B: quạt, LED RGB, LCD 16x2, MQTT, webserver (T07), OTA (T14), chế độ offline |
| `espnow_rx_test/` | Node B giả chỉ nhận ESP-NOW, để test Node A |
| `webserver_test/` | Thử webserver riêng trước khi gộp vào Node B |

Gói tin, topic và lệnh theo [`docs/CONTRACT.md`](../../../docs/CONTRACT.md). Hướng dẫn chi tiết, log mong đợi: [`docs/huong_dan/firmware.md`](../../../docs/huong_dan/firmware.md).

## Chuẩn bị

1. VS Code + extension PlatformIO. Chạy testcase trên PC cần thêm `gcc`/`g++` trong PATH (MSYS2 hoặc MinGW).
2. Chép `common/secrets.example.h` thành `common/secrets.h`, điền `WIFI_SSID`, `WIFI_PASS` (hotspot 2.4 GHz) và `MQTT_HOST` (IPv4 laptop chạy broker). `secrets.h` đã có trong `.gitignore`.
3. Cắm module theo bảng chân trong [`App/IOT/README.md`](../README.md#phần-cứng).

## Testcase trên PC (không cần board)

```powershell
cd App\IOT\firmware\node_a
pio test -e native        # 24 test
cd ..\node_b
pio test -e native        # 92 test (test_logic 60, test_ota 32)
```

Phần logic thuần (`lib/node_a_logic`, `lib/node_b_logic`, `lib/ota_logic`) tách khỏi Arduino để test được trên PC.

## Nạp

Broker phải đang chạy. Chỉ cắm một board khi nạp. Nạp Node B trước, xong rút ra cắm củ sạc, rồi nạp Node A.

```powershell
cd App\IOT\firmware\node_b
pio run -t upload
pio device monitor
cd ..\node_a
pio run -t upload
pio device monitor
```

Đúng thì Node B in `[WIFI] OK` và `[MQTT] Ket noi ... OK`; Node A in `GHEP CAP OK voi Node B` và `[ML] tu kiem: PASS`.

- Xem log bằng nút Monitor của PlatformIO, không dùng extension Serial Monitor (nút Stop của extension làm board đứng).
- Node A không ghi cứng MAC: tự quét channel của hotspot rồi ghép cặp với Node B, nên đổi board vẫn chạy.
- Model TinyML: Node A include thẳng `App/IOT/ai/models/tinyml_model.h` (`-I ../../ai/models` trong `platformio.ini`). Train lại model thì chỉ cần nạp lại Node A, xem [`App/IOT/ai/README.md`](../ai/README.md).

## OTA Node B

Phiên bản nằm ở `node_b/src/version.h`. Build bản mới bằng `pio run`, chép `.pio/build/yolo_uno/firmware.bin` thành `App/IOT/gateway/fw/node_b_<version>.bin`, tạo gói firmware cùng phiên bản trên CoreIOT và gán cho `room1-node-b`; Gateway tự kiểm SHA-256 rồi gửi lệnh. Node B tải qua HTTP, kiểm sha256, ghi vào phân vùng còn trống; bản mới không nối được WiFi và MQTT trong 60 s thì tự quay về bản cũ. Trả `version.h` về như cũ sau khi build, không commit số tăng.

Cách gửi lệnh OTA bằng tay để kiểm riêng firmware: [`docs/huong_dan/firmware.md`](../../../docs/huong_dan/firmware.md) mục 5.
