"""#65: đo thời gian 1 lần OTA thật từ CoreIOT và tỉ lệ thành công (Bảng 4.1, T14).

Cách dùng (thư mục gốc repo, đã activate .venv, broker + bridge.py đang chạy):
    python App/IOT/tools/ota_time.py --versions 1.1.0,1.1.1,1.1.0,1.1.1,1.1.0
    python App/IOT/tools/ota_time.py --versions 1.1.9 --timeout 60 --output Report/data/ota_sai_sha256.csv
    Thêm --auto khi người bấm Save ở chỗ khác (không bấm Enter, xem wait_publish).

Mỗi lần đo:
  1. Script in "Lần i: gán <version>". Người đo chọn đúng bản đó ở ô Assigned firmware của
     room1-node-b trên CoreIOT, bấm Save rồi bấm Enter NGAY (t0 = lúc Enter, trễ hơn lúc bấm
     Save khoảng 0.5 s do tay, không đáng kể so với vài chục giây của 1 lần OTA).
  2. Script nghe broker local (cùng broker bridge.py dùng):
       room1/ota          bridge phát hành lệnh OTA (đã nhận thuộc tính fw_* từ CoreIOT, so sha256)
       room1/ota/status   Node B báo downloading / verifying / rebooting / success / failed
  3. Kết thúc khi:
       - status "success" với đúng version     -> thành công, duration_s = lúc đó - t0
       - status "failed"                       -> thất bại, ghi mã lỗi Node B
       - hết --timeout giây                    -> thất bại; chưa thấy room1/ota thì lỗi là
         "khong_phat_hanh" (bridge không phát hành, vd sha256 trên CoreIOT khác file trong
         gateway/fw), thấy rồi thì "timeout".
  Hàng đợi được xả ngay TRƯỚC khi in câu hỏi, để lần đo sau không dính tin của lần trước.
  Tin tới trong lúc người đo đang bấm Save -> Enter vẫn giữ: bridge có thể phát hành nhanh hơn
  tay bấm Enter, khi đó publish_s ÂM (vd -0.3), vẫn đúng ý nghĩa, không phải lỗi.

Vì sao đo ở broker local mà không hỏi REST CoreIOT: bridge đẩy "success" lên CoreIOT thành
fw_state UPDATED + fw_version ngay khi nhận (bridge.py _handle_local_ota_status), đoạn này
khoảng 0.1 s theo số đo latency_up (#82). Đo local khỏi cần JWT, không phụ thuộc mạng trường.
Ghi câu này ở phần Cách đo của báo cáo.

Đầu ra: CSV (mặc định Report/data/ota.csv), mỗi lần 1 dòng:
    iteration, version, start_time, publish_s, duration_s, success, error
    publish_s  = giây từ t0 tới lúc bridge phát hành room1/ota (thời gian CoreIOT -> Gateway)
    duration_s = giây từ t0 tới lúc Node B báo success (để trống nếu thất bại)
    success    = 1 / 0
  App/IOT/tools/summarize_measure.py (#83) đọc cột duration_s và success của ota.csv.
"""

import argparse
import csv
import json
import queue
import sys
import time
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt

TOPICS = ["room1/ota", "room1/ota/status"]
COLUMNS = ["iteration", "version", "start_time", "publish_s", "duration_s", "success", "error"]

# Mọi tin nhận được đi qua hàng đợi này, kèm giờ máy lúc nhận. Callback chạy ở thread của paho,
# phần xử lý chạy ở thread chính, nên dùng queue.Queue (an toàn đa luồng) thay vì list.
inbox = queue.Queue()


def make_client():
    """Tạo MQTT client chạy được cả paho 1.x lẫn 2.x.

    Vào: không. Ra: mqtt.Client với callback kiểu VERSION1 (client, userdata, msg).
    Giống bridge.py / ota_publish.py: paho 2.x bắt buộc khai CallbackAPIVersion, 1.6.1 thì không có.
    """
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id="room1-ota-time")
    return mqtt.Client(client_id="room1-ota-time")


def on_connect(client, userdata, flags, rc):
    """Kết nối broker xong -> subscribe 2 topic OTA. Đặt ở on_connect để tự subscribe lại
    khi paho nối lại broker (subscribe 1 lần ở main sẽ mất sau khi rớt kết nối)."""
    if rc == 0:
        for t in TOPICS:
            client.subscribe(t, qos=1)
    else:
        print(f"[!] Không kết nối được broker, rc={rc}", file=sys.stderr)


def on_message(client, userdata, msg):
    """Cất (giờ nhận, topic, payload dict) vào inbox. JSON hỏng -> payload = {} (vẫn cất để
    thấy có tin tới; không làm chết thread paho)."""
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        if not isinstance(payload, dict):
            payload = {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    inbox.put((time.time(), msg.topic, payload))


def drain():
    """Bỏ hết tin đang chờ trong inbox (tin của lần đo trước, hoặc tới trước lúc bấm Enter)."""
    while True:
        try:
            inbox.get_nowait()
        except queue.Empty:
            return


def wait_publish(version, wait):
    """Chế độ --auto: chờ bridge phát hành room1/ota đúng version, tối đa `wait` giây.

    Vào: version cần chờ, số giây tối đa. Ra: giờ máy lúc nhận tin room1/ota (float) hoặc None.
    Dùng khi người bấm Save trên CoreIOT ở chỗ khác (vd Khoa ở nhà, báo qua tin nhắn): tin nhắn
    trễ vài giây nên không bấm Enter được chính xác. Mốc t0 lấy lúc bridge phát hành thay cho
    lúc bấm Save; khoảng Save -> bridge (CoreIOT đẩy thuộc tính xuống) không đo được, cỡ dưới 1 s,
    ghi rõ trong Cách đo của báo cáo. Tin room1/ota của version khác bị bỏ qua.
    """
    deadline = time.time() + wait
    while time.time() < deadline:
        try:
            t, topic, p = inbox.get(timeout=1.0)
        except queue.Empty:
            continue
        if topic == "room1/ota" and str(p.get("version")) == version:
            print(f"  bridge phát hành room1/ota version={version} lúc {datetime.fromtimestamp(t):%H:%M:%S} -> bắt đầu tính giờ")
            return t
    return None


def measure_once(i, version, timeout, auto=False, wait=600):
    """Đo 1 lần OTA. Vào: số thứ tự, version cần gán, timeout giây, chế độ auto, wait giây.
    Ra: dict 1 dòng CSV.

    Logic: xả inbox; lấy t0 (Enter, hoặc --auto: lúc bridge phát hành, xem wait_publish);
    đọc inbox tới khi gặp success đúng version / failed / hết giờ.
    In từng trạng thái kèm số giây từ t0 để người đo thấy tiến độ và chụp màn hình.
    Status "success" của version KHÁC bị bỏ qua (vd success muộn của lần trước).
    """
    drain()  # xả TRƯỚC khi hỏi: tin bridge phát hành trong lúc chờ Enter vẫn được giữ lại
    row = {"iteration": i, "version": version, "start_time": datetime.now().strftime("%H:%M:%S"),
           "publish_s": "", "duration_s": "", "success": 0, "error": ""}
    if auto:
        print(f"\nLần {i}: nhắn người giữ CoreIOT gán firmware {version} cho room1-node-b. "
              f"Đang chờ bridge phát hành (tối đa {wait:.0f} s)...")
        t0 = wait_publish(version, wait)
        if t0 is None:
            row["error"] = "khong_phat_hanh"
            print(f"  {wait:.0f} s: bridge không phát hành -> khong_phat_hanh")
            return row
        row["start_time"] = datetime.fromtimestamp(t0).strftime("%H:%M:%S")
        row["publish_s"] = 0
        published = True
    else:
        input(f"\nLần {i}: trên CoreIOT gán firmware {version} cho room1-node-b, bấm Save rồi bấm Enter ngay... ")
        t0 = time.time()
        published = False
    while True:
        left = t0 + timeout - time.time()
        if left <= 0:
            row["error"] = "timeout" if published else "khong_phat_hanh"
            print(f"  {timeout:.0f} s: hết giờ -> {row['error']}")
            return row
        try:
            t, topic, p = inbox.get(timeout=min(left, 1.0))
        except queue.Empty:
            continue
        dt = round(t - t0, 2)
        if topic == "room1/ota":
            if not published:
                published = True
                row["publish_s"] = dt
            print(f"  {dt:7.2f} s  bridge phát hành room1/ota version={p.get('version')}")
            continue
        state = str(p.get("state", ""))
        extra = p.get("progress", p.get("error", ""))
        print(f"  {dt:7.2f} s  Node B {state} {p.get('version', '')} {extra}")
        if state == "success" and str(p.get("version")) == version:
            row["duration_s"] = dt
            row["success"] = 1
            return row
        if state == "failed":
            row["error"] = str(p.get("error", "failed"))
            return row


def main():
    """Đọc tham số, nối broker, đo lần lượt từng version, ghi CSV sau MỖI lần
    (Ctrl+C giữa chừng vẫn giữ được các lần đã đo)."""
    ap = argparse.ArgumentParser(description="#65: thời gian OTA thật từ CoreIOT")
    ap.add_argument("--versions", required=True,
                    help="danh sách version theo thứ tự gán, cách nhau dấu phẩy, vd 1.1.0,1.1.1,1.1.0")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--timeout", type=float, default=180, help="giây tối đa cho 1 lần (mặc định 180)")
    ap.add_argument("--output", type=Path, default=Path("Report/data/ota.csv"))
    ap.add_argument("--auto", action="store_true",
                    help="không bấm Enter: t0 = lúc bridge phát hành room1/ota (người bấm Save ở chỗ khác)")
    ap.add_argument("--wait", type=float, default=600,
                    help="--auto: giây tối đa chờ bridge phát hành mỗi lần (mặc định 600)")
    args = ap.parse_args()
    versions = [v.strip() for v in args.versions.split(",") if v.strip()]

    client = make_client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    time.sleep(1)  # chờ subscribe xong trước lần đo đầu

    rows = []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        for i, v in enumerate(versions, 1):
            rows.append(measure_once(i, v, args.timeout, args.auto, args.wait))
            with args.output.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS)
                w.writeheader()
                w.writerows(rows)
    except KeyboardInterrupt:
        print("\nDừng giữa chừng, các lần đã đo vẫn ở trong CSV.")
    finally:
        client.loop_stop()
        client.disconnect()

    ok = [r for r in rows if r["success"] == 1]
    print(f"\nThành công {len(ok)}/{len(rows)}")
    if ok:
        d = [r["duration_s"] for r in ok]
        print(f"Thời gian: TB {sum(d) / len(d):.1f} s, min {min(d)} s, max {max(d)} s")
    print(f"Đã ghi {args.output}")


if __name__ == "__main__":
    main()
