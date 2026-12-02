#!/usr/bin/env python3
"""
measure.py - Công cụ đo đạc các chỉ số hiệu năng phục vụ Chương 4 Báo cáo (Issue #67)
Khớp 100% tài liệu TASKS_W3.md (mục 4) và CONTRACT.md.
Các phép đo:
  1. latency_up  : Đo độ trễ truyền dữ liệu từ Node B lên CoreIOT qua REST API (poll 200ms).
  2. latency_cmd : Đo độ trễ phát lệnh RPC hai chiều qua REST API CoreIOT và phân rã Local / Cloud.
  3. recovery    : Đo thời gian tự phục hồi của hệ thống khi mất kết nối mạng.
Tác giả: Tuấn (TV2 - Gateway)
"""

import argparse
import base64
import csv
import http.client
import json
import logging
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import urllib.request

import paho.mqtt.client as mqtt

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [Measure] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("measure")

DEFAULT_REPORT_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Report" / "data"


def load_env(path: Path):
    """Đọc cấu hình từ .env."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# Nạp biến môi trường từ App/IOT/gateway/.env
env_file = Path(__file__).resolve().parent.parent / "gateway" / ".env"
load_env(env_file)

COREIOT_HOST = os.getenv("COREIOT_HOST", "app.coreiot.io")
COREIOT_USER = os.getenv("COREIOT_USER", "")
COREIOT_PASSWORD = os.getenv("COREIOT_PASSWORD", "")
COREIOT_NODE_B_ID = os.getenv("COREIOT_NODE_B_ID", "")
# Tài khoản đăng nhập bằng GitHub/Google không có mật khẩu: dán JWT lấy từ trình duyệt
# (F12 -> Console -> localStorage.jwt_token). JWT hết hạn sau khoảng 2.5 giờ.
COREIOT_JWT = os.getenv("COREIOT_JWT", "").strip().removeprefix("Bearer ").strip()
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
# Dài hơn mục tiêu 60 s: lần phục hồi chậm vẫn có số thật, không làm đẹp trung bình.
RECOVERY_TIMEOUT_S = 180.0


# -------------------------------------------------------------
# Các hàm thuần tính toán độ trễ (phục vụ unit test)
# -------------------------------------------------------------
def calc_latency_up(ts_device: int, ts_seen: int) -> int:
    """Tính độ trễ dữ liệu từ thiết bị lên đích (ms)."""
    return max(0, int(ts_seen - ts_device))


def calc_cmd_latencies(
    total_latency_ms: float, t_cmd_local: float, t_resp_local: float
) -> Tuple[float, float]:
    """
    Tính phân rã độ trễ lệnh: (local_latency_ms, cloud_latency_ms).
    t_cmd_local và t_resp_local là timestamp giây (time.time()) ghi nhận tại broker local.
    """
    if t_cmd_local > 0 and t_resp_local >= t_cmd_local:
        local_ms = round((t_resp_local - t_cmd_local) * 1000.0, 2)
    else:
        local_ms = 0.0
    cloud_ms = round(max(0.0, float(total_latency_ms) - local_ms), 2)
    return local_ms, cloud_ms


def find_matching_local_cmd(
    local_cmds: List[Dict[str, Any]],
    after_timestamp: float,
    method: str = "setFan",
) -> Optional[Dict[str, Any]]:
    """
    Tìm bản tin room1/cmd đầu tiên có method khớp xuất hiện sau after_timestamp.
    Hỗ trợ ghép cặp RPC Cloud (khi bridge.py đặt id dạng tb-<id>) hoặc script local.
    """
    for cmd in local_cmds:
        if cmd.get("time", 0.0) >= after_timestamp and cmd.get("method") == method:
            return cmd
    return None


# -------------------------------------------------------------
# Các hàm giao tiếp REST API CoreIOT
# -------------------------------------------------------------
def get_coreiot_jwt_token(host: str, username: str, password: str) -> Optional[str]:
    """Lấy JWT token từ CoreIOT / ThingsBoard REST API."""
    if not username or not password:
        return None
    url = f"https://{host}/api/auth/login"
    req_body = json.dumps({"username": username, "password": password}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=req_body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("token")
    except Exception as e:
        logger.warning("Không thể đăng nhập lấy JWT token từ CoreIOT REST (%s): %s", url, e)
        return None


def jwt_seconds_left(token: str) -> Optional[int]:
    """Số giây còn lại của JWT (đọc trường exp), None nếu không đọc được."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload)).get("exp")
        return int(exp - time.time()) if exp else None
    except Exception:
        return None


def resolve_jwt(fake_mode: bool) -> Optional[str]:
    """Chọn JWT cho chế độ Cloud: COREIOT_JWT nếu có, không thì đăng nhập user/pass.

    Trả None (đo qua broker local) và cảnh báo rõ khi không vào được Cloud.
    """
    if fake_mode:
        return None
    local_warn = "-> Đo qua broker local, số liệu KHÔNG dùng cho báo cáo."
    if not COREIOT_NODE_B_ID:
        logger.warning("Thiếu COREIOT_NODE_B_ID trong .env. %s", local_warn)
        return None
    if COREIOT_JWT:
        left = jwt_seconds_left(COREIOT_JWT)
        if left is not None and left <= 0:
            logger.warning("COREIOT_JWT đã hết hạn, lấy JWT mới từ trình duyệt. %s", local_warn)
            return None
        if left is not None:
            logger.info("Dùng COREIOT_JWT trong .env (còn %d phút).", left // 60)
        return COREIOT_JWT
    token = get_coreiot_jwt_token(COREIOT_HOST, COREIOT_USER, COREIOT_PASSWORD)
    if token:
        logger.info("Đã lấy JWT từ CoreIOT bằng COREIOT_USER/COREIOT_PASSWORD (%s)", COREIOT_HOST)
        return token
    logger.warning("Không có COREIOT_JWT và đăng nhập user/pass thất bại. %s", local_warn)
    return None


class CoreIotApi:
    """Giữ một kết nối HTTPS mở cho cả lần đo, giống dashboard trên trình duyệt.

    Lỗi kết nối thì đóng và báo lỗi, request sau tự mở lại. Không tự gửi lại request lỗi:
    với RPC, gửi lại là quạt nhận lệnh hai lần.
    """

    def __init__(self):
        self.conn: Optional[http.client.HTTPSConnection] = None

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def request(self, host: str, method: str, path: str, token: str,
                body: Optional[bytes] = None, timeout: float = 3.0) -> Tuple[int, bytes]:
        headers = {"X-Authorization": f"Bearer {token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            if self.conn is None:
                self.conn = http.client.HTTPSConnection(host, timeout=timeout)
            self.conn.timeout = timeout
            if self.conn.sock is not None:
                self.conn.sock.settimeout(timeout)
            self.conn.request(method, path, body=body, headers=headers)
            resp = self.conn.getresponse()
            data = resp.read()
            if resp.will_close:
                self.close()
            return resp.status, data
        except Exception:
            self.close()
            raise


API = CoreIotApi()


def warm_up(host: str, token: str, device_id: str):
    """Mở sẵn kết nối (nếu đang đóng) để lần đo không bị cộng thời gian bắt tay TLS."""
    if API.conn is None:
        poll_coreiot_telemetry_ts(host, token, device_id)


def _stop_if_unauthorized(status: int):
    if status == 401:
        raise SystemExit("JWT CoreIOT hết hạn hoặc sai (401): lấy JWT mới rồi đo lại từ đầu.")


def poll_coreiot_telemetry_ts(host: str, token: str, device_id: str) -> Optional[int]:
    """Đọc timestamp telemetry mới nhất của thiết bị qua REST API CoreIOT."""
    path = f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?keys=fan_level"
    try:
        status, body = API.request(host, "GET", path, token)
        _stop_if_unauthorized(status)
        if status != 200:
            logger.debug("Poll telemetry CoreIOT trả HTTP %s", status)
            return None
        latest_ts = 0
        for key_entries in json.loads(body.decode("utf-8")).values():
            if isinstance(key_entries, list) and key_entries:
                # Key không có dữ liệu: CoreIOT vẫn trả value null với ts = giờ server
                if key_entries[0].get("value") is None:
                    continue
                latest_ts = max(latest_ts, key_entries[0].get("ts", 0))
        return latest_ts if latest_ts > 0 else None
    except Exception as e:
        logger.debug("Lỗi khi poll telemetry từ CoreIOT: %s", e)
        return None


def send_coreiot_rpc_twoway(
    host: str, token: str, device_id: str, method: str, params: Any, timeout_ms: int = 5000
) -> Tuple[float, Optional[Dict[str, Any]]]:
    """
    Gửi lệnh RPC 2 chiều qua REST API CoreIOT (POST /api/plugins/rpc/twoway/{device_id})
    Trả về: (thời gian phản hồi ms, kết quả phản hồi).
    """
    path = f"/api/plugins/rpc/twoway/{device_id}"
    req_data = json.dumps({"method": method, "params": params, "timeout": timeout_ms}).encode("utf-8")
    t_start = time.time()
    try:
        status, body = API.request(host, "POST", path, token, req_data, (timeout_ms / 1000.0) + 2.0)
        total_lat = (time.time() - t_start) * 1000.0
        _stop_if_unauthorized(status)
        if status != 200:
            logger.warning("RPC CoreIOT REST trả HTTP %s", status)
            return total_lat, None
        return total_lat, json.loads(body.decode("utf-8"))
    except Exception as e:
        total_lat = (time.time() - t_start) * 1000.0
        logger.warning("Lỗi RPC CoreIOT REST: %s", e)
        return total_lat, None


def print_stats(name: str, values: List[float], unit: str = "ms"):
    """In bảng thống kê Trung bình, Lớn nhất, Nhỏ nhất."""
    if not values:
        logger.warning("Không có dữ liệu đo để thống kê.")
        return
    avg_val = sum(values) / len(values)
    max_val = max(values)
    min_val = min(values)
    logger.info("=== KẾT QUẢ THỐNG KÊ [%s] ===", name.upper())
    logger.info("  - Số lần đo (N) : %d", len(values))
    logger.info("  - Trung bình    : %.2f %s", avg_val, unit)
    logger.info("  - Lớn nhất (Max): %.2f %s", max_val, unit)
    logger.info("  - Nhỏ nhất (Min): %.2f %s", min_val, unit)


def save_csv(path: Path, header: List[str], rows: List[List[Any]]):
    """Ghi danh sách kết quả đo ra file CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    logger.info("Đã lưu kết quả đo ra file CSV: %s", path)


# -------------------------------------------------------------
# 1. Đo độ trễ truyền dữ liệu lên CoreIOT (latency_up)
# -------------------------------------------------------------
def run_latency_up(n: int = 5, output_file: Optional[Path] = None, fake_mode: bool = False):
    """
    Đo độ trễ truyền bản tin từ Node B lên CoreIOT.
    - Cloud mode: Poll telemetry mới nhất của room1-node-b qua REST API CoreIOT (200ms/lần).
    - Fake mode (--fake): Đo thời gian nhận tại broker local khi chạy test với fake_node_b.
    """
    out_path = output_file or (
        DEFAULT_REPORT_DIR / ("latency_up_fake.csv" if fake_mode else "latency_up.csv")
    )
    logger.info("Bắt đầu đo latency_up (N=%d, FakeMode=%s)...", n, fake_mode)

    records = []
    latencies = []

    # Kiểm tra JWT token nếu chạy chế độ Cloud thật
    jwt_token = resolve_jwt(fake_mode)

    if jwt_token and COREIOT_NODE_B_ID and not fake_mode:
        # Chế độ đo thật qua REST API CoreIOT (TASKS #67)
        logger.info("Đo qua REST API CoreIOT thiết bị ID: %s", COREIOT_NODE_B_ID)
        last_seen_ts = poll_coreiot_telemetry_ts(COREIOT_HOST, jwt_token, COREIOT_NODE_B_ID) or 0
        logger.info("Timestamp khởi đầu trên Cloud: %s", last_seen_ts)

        for i in range(1, n + 1):
            logger.info("Đang chờ bản tin telemetry mới trên Cloud lần %d/%d (poll 200ms)...", i, n)
            t_start_wait = time.time()
            found = False
            while time.time() - t_start_wait < 15.0:
                current_ts = poll_coreiot_telemetry_ts(COREIOT_HOST, jwt_token, COREIOT_NODE_B_ID)
                now_ms = int(time.time() * 1000)
                if current_ts and current_ts > last_seen_ts:
                    lat = calc_latency_up(current_ts, now_ms)
                    last_seen_ts = current_ts
                    latencies.append(lat)
                    records.append([i, current_ts, now_ms, lat])
                    logger.info("  Lần %d: ts_dev=%d, ts_seen=%d -> Độ trễ Cloud = %d ms", i, current_ts, now_ms, lat)
                    found = True
                    break
                time.sleep(0.2)
            if not found:
                logger.warning("Hết thời gian chờ bản tin mới lần %d!", i)
            time.sleep(1.0)

    else:
        # Chế độ Fake / Local broker
        client = mqtt.Client(client_id=f"measure-latency-up-{int(time.time())}")
        received_event = threading.Event()
        last_msg = {}

        def on_message(c, userdata, msg):
            nonlocal last_msg
            now_ms = int(time.time() * 1000)
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
                ts_device = payload.get("ts")
                if ts_device:
                    last_msg = {"ts_device": ts_device, "ts_recv": now_ms}
                    received_event.set()
            except Exception:
                pass

        client.on_message = on_message
        try:
            client.connect(MQTT_HOST, MQTT_PORT, 60)
            client.subscribe("room1/telemetry", qos=0)
            client.loop_start()
        except Exception as e:
            logger.error("Không thể kết nối tới MQTT Broker: %s", e)
            return

        try:
            for i in range(1, n + 1):
                received_event.clear()
                logger.info("Đang chờ bản tin telemetry thứ %d/%d...", i, n)
                if not received_event.wait(timeout=10):
                    logger.warning("Hết thời gian chờ bản tin telemetry %d!", i)
                    continue

                ts_dev = last_msg["ts_device"]
                ts_rec = last_msg["ts_recv"]
                lat = calc_latency_up(ts_dev, ts_rec)
                latencies.append(lat)
                records.append([i, ts_dev, ts_rec, lat])
                logger.info("  Lần %d: ts_dev=%d, ts_rec=%d -> Độ trễ = %d ms", i, ts_dev, ts_rec, lat)
                time.sleep(1.0)
        finally:
            client.loop_stop()
            client.disconnect()

    header = ["iteration", "ts_device", "ts_received", "latency_ms"]
    save_csv(out_path, header, records)
    print_stats("latency_up", latencies, "ms")


# -------------------------------------------------------------
# 2. Đo độ trễ phát lệnh điều khiển (latency_cmd)
# -------------------------------------------------------------
def run_latency_cmd(n: int = 5, output_file: Optional[Path] = None, fake_mode: bool = False):
    """
    Gửi RPC setFan hai chiều và đo tổng thời gian tới khi có phản hồi.
    - Cloud mode: Gửi RPC qua REST API CoreIOT (/api/plugins/rpc/twoway/{device_id}),
      song song nghe room1/cmd và room1/cmd/resp ở local để phân tách đoạn Local và Cloud.
    - Fake mode: Gửi RPC trực tiếp ở local broker.
    """
    out_path = output_file or (
        DEFAULT_REPORT_DIR / ("latency_cmd_fake.csv" if fake_mode else "latency_cmd.csv")
    )
    logger.info("Bắt đầu đo latency_cmd (N=%d, FakeMode=%s)...", n, fake_mode)

    records = []
    total_latencies = []

    # Giám sát local broker để ghi nhận thời điểm cmd và cmd_resp
    client = mqtt.Client(client_id=f"measure-latency-cmd-{int(time.time())}")
    resp_event = threading.Event()
    local_cmds: List[Dict[str, Any]] = []
    local_resps: Dict[str, float] = {}
    cmd_lock = threading.Lock()

    def on_message(c, userdata, msg):
        topic = msg.topic
        now = time.time()
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            cid = str(payload.get("id", ""))
            with cmd_lock:
                if topic == "room1/cmd":
                    local_cmds.append({
                        "time": now,
                        "id": cid,
                        "method": payload.get("method"),
                        "params": payload.get("params"),
                    })
                elif topic == "room1/cmd/resp":
                    local_resps[cid] = now
                    resp_event.set()
        except Exception:
            pass

    client.on_message = on_message
    try:
        client.connect(MQTT_HOST, MQTT_PORT, 60)
        client.subscribe("room1/cmd", qos=0)
        client.subscribe("room1/cmd/resp", qos=0)
        client.loop_start()
    except Exception as e:
        logger.error("Không thể kết nối tới MQTT Broker: %s", e)
        return

    jwt_token = resolve_jwt(fake_mode)

    try:
        for i in range(1, n + 1):
            target_fan = (i % 2) + 1

            if jwt_token and COREIOT_NODE_B_ID and not fake_mode:
                # Gửi RPC qua REST API CoreIOT (TASKS #67)
                logger.info("Lần %d: Phát RPC setFan=%d qua CoreIOT REST API...", i, target_fan)
                warm_up(COREIOT_HOST, jwt_token, COREIOT_NODE_B_ID)
                t_rest_send = time.time()
                total_lat, resp = send_coreiot_rpc_twoway(
                    COREIOT_HOST, jwt_token, COREIOT_NODE_B_ID, "setFan", target_fan
                )
                # Lệnh lỗi/timeout hoặc Node B từ chối: ghi lại nhưng không tính độ trễ
                if not isinstance(resp, dict) or resp.get("ok") is not True:
                    logger.warning("Lần %d: lệnh không thành công (%s), không tính độ trễ.", i, resp)
                    records.append([i, f"meas-cloud-{i}", "", "", "", "error"])
                    time.sleep(1.0)
                    continue

                # Tìm bản tin room1/cmd đầu tiên có method == "setFan" xuất hiện sau t_rest_send
                matched_cmd = None
                with cmd_lock:
                    matched_cmd = find_matching_local_cmd(local_cmds, t_rest_send, method="setFan")

                if matched_cmd:
                    matched_id = matched_cmd["id"]
                    t_sent = matched_cmd["time"]
                    t_resp = 0.0
                    with cmd_lock:
                        t_resp = local_resps.get(matched_id, 0.0)
                    if t_resp == 0.0:
                        t_wait = time.time()
                        while time.time() - t_wait < 2.0:
                            with cmd_lock:
                                if matched_id in local_resps:
                                    t_resp = local_resps[matched_id]
                                    break
                            time.sleep(0.05)
                    local_lat, cloud_lat = calc_cmd_latencies(total_lat, t_sent, t_resp)
                    cmd_id = matched_id
                else:
                    logger.warning("Lần %d: Không bắt được bản tin room1/cmd tương ứng ở local broker!", i)
                    local_lat, cloud_lat = calc_cmd_latencies(total_lat, 0, 0)
                    cmd_id = f"meas-cloud-{i}"
            else:
                # Gửi RPC qua Local Broker
                cmd_id = f"meas-{i}-{int(time.time())}"
                cmd_payload = {"id": cmd_id, "method": "setFan", "params": target_fan}
                resp_event.clear()
                start_time = time.time()
                client.publish("room1/cmd", json.dumps(cmd_payload), qos=1)

                if not resp_event.wait(timeout=5):
                    logger.warning("Lần %d: Hết thời gian chờ phản hồi!", i)
                    continue

                end_time = time.time()
                total_lat = (end_time - start_time) * 1000.0
                with cmd_lock:
                    t_resp = local_resps.get(cmd_id, end_time)
                local_lat, cloud_lat = calc_cmd_latencies(total_lat, start_time, t_resp)

            total_latencies.append(total_lat)
            records.append([i, cmd_id, round(total_lat, 2), local_lat, cloud_lat, "ok"])
            logger.info(
                "  Lần %d: Tổng độ trễ=%.2f ms (Local=%.2f ms, Cloud=%.2f ms)",
                i,
                total_lat,
                local_lat,
                cloud_lat,
            )
            time.sleep(1.0)
    finally:
        client.loop_stop()
        client.disconnect()

    header = ["iteration", "cmd_id", "total_latency_ms", "local_latency_ms", "cloud_latency_ms", "status"]
    save_csv(out_path, header, records)
    print_stats("latency_cmd", total_latencies, "ms")


# -------------------------------------------------------------
# 3. Đo thời gian tự phục hồi khi mất mạng (recovery)
# -------------------------------------------------------------
def run_recovery(n: int = 3, output_file: Optional[Path] = None, fake_mode: bool = False):
    """
    Đo thời gian hệ thống tự phục hồi sau sự cố mạng:
    Tính từ lúc kết nối lại tới khi bản tin telemetry đầu tiên xuất hiện trên CoreIOT (hoặc local).
    """
    out_path = output_file or (
        DEFAULT_REPORT_DIR / ("recovery_fake.csv" if fake_mode else "recovery.csv")
    )
    logger.info("Bắt đầu đo thời gian tự phục hồi (N=%d)...", n)

    recovery_times = []
    records = []

    jwt_token = resolve_jwt(fake_mode)

    client = mqtt.Client(client_id=f"measure-recovery-{int(time.time())}")
    rec_event = threading.Event()

    def on_message(c, userdata, msg):
        rec_event.set()

    client.on_message = on_message
    try:
        client.connect(MQTT_HOST, MQTT_PORT, 60)
        client.subscribe("room1/telemetry", qos=0)
        client.loop_start()
    except Exception as e:
        logger.error("Không thể kết nối tới MQTT Broker: %s", e)
        return

    try:
        for i in range(1, n + 1):
            input(f"\n[Lần {i}/{n}] Hãy ngắt mạng / ngắt hotspot / ngắt bridge, sau đó nhấn Enter...")
            time.sleep(2)
            input(f"[Lần {i}/{n}] Hãy bật lại mạng / hotspot / bridge, sau đó nhấn Enter để bắt đầu bấm giờ...")
            # Kết nối HTTPS giữ từ trước sự cố có thể đã chết (Wi-Fi rớt, đổi IP): đóng để lần hỏi
            # đầu mở kết nối mới, không chờ hết timeout trên socket cũ. Đo bridge cũng đóng cho đồng nhất.
            API.close()

            start_t = time.time()
            logger.info("Đang đếm thời gian tới khi có telemetry mới phục hồi...")

            found = False
            if jwt_token and COREIOT_NODE_B_ID and not fake_mode:
                # Chỉ nhận bản tin Node B tạo ra SAU lúc bấm giờ. Không lấy mốc bằng cách hỏi
                # CoreIOT: lúc này laptop có thể chưa có mạng, và bridge còn gửi bù bản tin cũ.
                start_ms = int(start_t * 1000)
                while time.time() - start_t < RECOVERY_TIMEOUT_S:
                    curr = poll_coreiot_telemetry_ts(COREIOT_HOST, jwt_token, COREIOT_NODE_B_ID)
                    if curr and curr > start_ms:
                        found = True
                        break
                    time.sleep(0.2)
            else:
                rec_event.clear()
                found = rec_event.wait(timeout=RECOVERY_TIMEOUT_S)

            if not found:
                logger.warning("Quá %.0f s không thấy dữ liệu phục hồi!", RECOVERY_TIMEOUT_S)
                records.append([i, "", datetime.now().isoformat(), "timeout"])
                continue

            recovery_s = time.time() - start_t
            recovery_times.append(recovery_s)
            records.append([i, round(recovery_s, 2), datetime.now().isoformat(), "ok"])
            logger.info("  Lần %d: Thời gian phục hồi = %.2f giây", i, recovery_s)
    finally:
        client.loop_stop()
        client.disconnect()

    header = ["iteration", "recovery_time_s", "timestamp", "status"]
    save_csv(out_path, header, records)
    print_stats("recovery", recovery_times, "s")


def main():
    parser = argparse.ArgumentParser(description="Script đo đạc hiệu năng hệ thống IoT (Chương 4 Báo cáo)")
    subparsers = parser.add_subparsers(dest="command", required=True, help="Lệnh đo con")

    # 1. latency_up
    p_up = subparsers.add_parser("latency_up", help="Đo độ trễ truyền dữ liệu Node B -> CoreIOT")
    p_up.add_argument("--n", type=int, default=5, help="Số lần đo (mặc định 5)")
    p_up.add_argument("--output", type=str, default=None, help="Đường dẫn file CSV kết quả")
    p_up.add_argument("--fake", action="store_true", help="Chạy chế độ test nhanh với fake_node_b")

    # 2. latency_cmd
    p_cmd = subparsers.add_parser("latency_cmd", help="Đo độ trễ lệnh điều khiển 2 chiều (Cloud & Local)")
    p_cmd.add_argument("--n", type=int, default=5, help="Số lần đo (mặc định 5)")
    p_cmd.add_argument("--output", type=str, default=None, help="Đường dẫn file CSV kết quả")
    p_cmd.add_argument("--fake", action="store_true", help="Chạy chế độ test nhanh với fake_node_b")

    # 3. recovery
    p_rec = subparsers.add_parser("recovery", help="Đo thời gian tự phục hồi khi mất kết nối")
    p_rec.add_argument("--n", type=int, default=3, help="Số lần đo (mặc định 3)")
    p_rec.add_argument("--output", type=str, default=None, help="Đường dẫn file CSV kết quả")
    p_rec.add_argument("--fake", action="store_true", help="Chạy chế độ test nhanh với fake_node_b")

    args = parser.parse_args()
    out_path = Path(args.output).resolve() if args.output else None

    if args.command == "latency_up":
        run_latency_up(n=args.n, output_file=out_path, fake_mode=args.fake)
    elif args.command == "latency_cmd":
        run_latency_cmd(n=args.n, output_file=out_path, fake_mode=args.fake)
    elif args.command == "recovery":
        run_recovery(n=args.n, output_file=out_path, fake_mode=args.fake)


if __name__ == "__main__":
    main()
