# CoreIOT

Cấu hình trên app.coreiot.io (ThingsBoard PE) cho T11, T12, T13, T14, T15. Hướng dẫn dựng lại từ đầu trên một tài khoản khác: [`SETUP_COREIOT.md`](SETUP_COREIOT.md). Cách dùng dashboard, RuleChain, webserver và LCD: [`docs/huong_dan/coreiot_web.md`](../../../docs/huong_dan/coreiot_web.md).

| File | Nội dung |
|---|---|
| `dashboard_room1.json` | Dashboard Room 1: số đo, biểu đồ, nút quạt/đèn/chế độ, form ngưỡng, nhật ký sự kiện AI, alarm |
| `rulechain_room1_auto.json` | RuleChain tự động bật tắt quạt và đèn theo ngưỡng, phòng trống thì tắt (T12) |
| `rulechain_room1_alarms.json` | Alarm và notification (T13): High Temperature, Anomaly, Room Empty, Device Offline, AI Event, OTA Success, OTA Failed |
| `fake_telemetry.py`, `.env.example` | Gửi dữ liệu giả vào thiết bị `room1-test`, dùng khi chưa có Gateway |
| `img/` | Ảnh minh chứng trong PR |

## Thiết bị

| Tên | Tạo bằng | Dữ liệu |
|---|---|---|
| `room1-gateway` | Entities → Gateways (bật Is gateway) | Sự kiện AI (`event_type`, `event_level`, `event_msg`) |
| `room1-node-a` | Gateway tự tạo khi `bridge.py` chạy lần đầu | Số đo cảm biến, `anomaly_score` |
| `room1-node-b` | Gateway tự tạo | `fan_level`, `light_on`, `mode`, `fw_version`, `fw_state`; giữ 8 shared attribute ngưỡng, nhận RPC và OTA |

## Dựng lại nhanh

1. Tạo `room1-gateway`, chép access token vào `App/IOT/gateway/.env` (`COREIOT_TOKEN`), chạy `bridge.py` một lần để tạo 2 thiết bị con.
2. Rule chains → **+** → Import rule chain: nhập 2 file RuleChain, rồi thêm node *Rule Chain* trỏ tới chúng trong Root Rule Chain.
3. Dashboards → **+** → Import dashboard → `dashboard_room1.json`, gán alias `sensor_node` vào `room1-node-a`, `actuator_node` vào `room1-node-b`, `gateway_node` vào `room1-gateway`.
4. Đặt 8 shared attribute ngưỡng cho `room1-node-b` (giá trị mặc định ở [`docs/HUONG_DAN_CHAY_HE_THONG.md`](../../../docs/HUONG_DAN_CHAY_HE_THONG.md) mục 9), hoặc nhập qua form ngưỡng trên dashboard.

Token thiết bị không được commit; repo public.
