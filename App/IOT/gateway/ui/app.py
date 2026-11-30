from collections import deque
from datetime import datetime
import json
import os
from pathlib import Path
import threading
import time

import paho.mqtt.client as mqtt
import streamlit as st

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
CLIENT_ID = "room1-ui"

# Thời gian bỏ mẫu nhãn 0 sau khi tắt "Đang tạo bất thường" (mặc định 300s = 5 phút)
COOLDOWN_S = int(os.getenv("TINYML_COOLDOWN_S", "300"))

# App/IOT/gateway/ui/app.py -> parents[2] = App/IOT
RAW_DATA_DIR = Path(__file__).resolve().parents[2] / "ai" / "data" / "raw"

st.set_page_config(page_title="Room 1 - Local UI", layout="wide")
st.title("Room 1 - Giám sát & Điều khiển Local")


@st.cache_resource
def get_mqtt():
    lock = threading.Lock()
    data = {
        "telemetry": {},
        "status": "unknown",
        "gateway_status": "unknown",
        "last_resp": None,
        "events": deque(maxlen=20),
        "connected": False,
        "error": None,
        "lock": lock,
        # Trạng thái thu dữ liệu TinyML (#48)
        "rec_active": False,
        "rec_label": 0,
        "rec_cooldown_until": 0.0,
        "rec_file": None,
        "rec_last_seq": None,
        "rec_count_0": 0,
        "rec_count_1": 0,
    }

    def on_connect(client, userdata, flags, rc, *args):
        with lock:
            data["connected"] = (rc == 0)
            data["error"] = None if rc == 0 else f"MQTT connect lỗi rc={rc}"
        if rc == 0:
            client.subscribe("room1/telemetry", qos=0)
            client.subscribe("room1/status", qos=1)
            client.subscribe("room1/gateway/status", qos=1)
            client.subscribe("room1/cmd/resp", qos=0)
            client.subscribe("room1/event", qos=0)

    def on_disconnect(client, userdata, rc, *args):
        with lock:
            data["connected"] = False

    def on_message(client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return

        with lock:
            if msg.topic == "room1/telemetry":
                data["telemetry"] = payload
                data["telemetry_ts"] = time.time()

                # Ghi mẫu TinyML nếu đang bật ghi (#48)
                if data["rec_active"] and data["rec_file"] is not None:
                    temp = payload.get("temperature")
                    humi = payload.get("humidity")
                    seq = payload.get("seq")

                    has_sensor = (
                        isinstance(temp, (int, float))
                        and not isinstance(temp, bool)
                        and isinstance(humi, (int, float))
                        and not isinstance(humi, bool)
                    )
                    not_dup_seq = seq is None or seq != data["rec_last_seq"]

                    if has_sensor and not_dup_seq:
                        data["rec_last_seq"] = seq
                        label = 1 if data["rec_label"] == 1 else 0
                        if label == 0 and time.time() < data["rec_cooldown_until"]:
                            return

                        with open(data["rec_file"], "a", encoding="utf-8", newline="") as f:
                            f.write(f"{temp},{humi},{label}\n")
                        if label == 1:
                            data["rec_count_1"] += 1
                        else:
                            data["rec_count_0"] += 1

            elif msg.topic == "room1/status":
                data["status"] = payload.get("state", "unknown")
            elif msg.topic == "room1/gateway/status":
                data["gateway_status"] = payload.get("state", "unknown")
            elif msg.topic == "room1/cmd/resp":
                data["last_resp"] = payload
            elif msg.topic == "room1/event":
                ts_ms = payload.get("ts")
                if isinstance(ts_ms, (int, float)):
                    ts_str = datetime.fromtimestamp(ts_ms / 1000.0).strftime("%H:%M:%S")
                else:
                    ts_str = datetime.now().strftime("%H:%M:%S")
                data["events"].appendleft(
                    {
                        "Giờ": ts_str,
                        "Loại": str(payload.get("type", "unknown")),
                        "Mức": str(payload.get("level", "info")),
                        "Nội dung": str(payload.get("msg", "")),
                    }
                )

    # Tương thích cả paho-mqtt 1.6.1 và 2.x
    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=CLIENT_ID)
    else:
        client = mqtt.Client(client_id=CLIENT_ID)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    try:
        client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
        client.loop_start()
    except Exception as e:
        with lock:
            data["error"] = f"Lỗi cấu hình MQTT {MQTT_HOST}:{MQTT_PORT} ({e})"

    return client, data


client, data = get_mqtt()
st.session_state.setdefault("next_id", 1)


def send_cmd(method: str, params):
    cmd_id = f"ui-{st.session_state.next_id}"
    st.session_state.next_id += 1
    payload = {"id": cmd_id, "method": method, "params": params}
    client.publish("room1/cmd", json.dumps(payload), qos=1)
    return cmd_id


@st.fragment(run_every=1)
def live():
    with data["lock"]:
        telem = dict(data["telemetry"])
        node_b_status = data["status"]
        gw_status = data["gateway_status"]
        last_resp = data["last_resp"]
        events = list(data["events"])
        broker_ok = data["connected"]
        err = data["error"]
        rec_active = data["rec_active"]
        rec_label = data["rec_label"]
        rec_cooldown_until = data["rec_cooldown_until"]
        rec_file = data["rec_file"]
        rec_count_0 = data["rec_count_0"]
        rec_count_1 = data["rec_count_1"]

    if err:
        st.error(err)
    if not broker_ok:
        st.warning(f"Broker MQTT ({MQTT_HOST}:{MQTT_PORT}): Đang mất kết nối")

    # Trạng thái kết nối: Node A, Node B, Gateway (#63)
    c_a, c_b, c_g = st.columns(3)
    with c_a:
        node_a_ok = telem.get("node_a_online")
        if node_a_ok is True:
            st.success("Node A (ESP-NOW): **ONLINE**")
        elif node_a_ok is False:
            st.error("Node A (ESP-NOW): **OFFLINE**")
        else:
            st.info("Node A (ESP-NOW): Chờ dữ liệu...")

    with c_b:
        if node_b_status == "online":
            fw = telem.get("fw_version", "?")
            st.success(f"Node B: **ONLINE** (fw `{fw}`)")
        elif node_b_status == "offline":
            st.error("Node B: **OFFLINE**")
        else:
            st.info("Node B: Chưa rõ trạng thái")

    with c_g:
        if gw_status == "online":
            st.success("Gateway Bridge: **ONLINE**")
        elif gw_status == "offline":
            st.error("Gateway Bridge: **OFFLINE**")
        else:
            st.info("Gateway Bridge: Chưa rõ trạng thái")

    # Hàng 1: Cảm biến (Node A)
    m1, m2, m3, m4 = st.columns(4)
    temp = telem.get("temperature")
    humi = telem.get("humidity")
    light = telem.get("light")
    presence = telem.get("presence")

    m1.metric("Nhiệt độ", f"{temp:.1f} °C" if isinstance(temp, (int, float)) else "—")
    m2.metric("Độ ẩm", f"{humi:.1f} %" if isinstance(humi, (int, float)) else "—")
    m3.metric("Ánh sáng (ADC)", f"{light}" if light is not None else "—")
    m4.metric(
        "Hiện diện",
        "Có người" if presence is True else ("Trống" if presence is False else "—"),
    )

    # Hàng 2: Chấp hành (Node B)
    s1, s2, s3 = st.columns(3)
    fan_lvl = telem.get("fan_level")
    light_on = telem.get("light_on")
    mode = telem.get("mode", "—")

    s1.metric("Mức quạt", f"Mức {fan_lvl}" if fan_lvl is not None else "—")
    s2.metric(
        "Đèn phòng",
        "Bật" if light_on is True else ("Tắt" if light_on is False else "—"),
    )
    s3.metric("Chế độ", str(mode).upper())

    # Trạng thái thu dữ liệu TinyML (#48)
    r1, r2, r3 = st.columns([2, 1, 1])
    cooldown_rem = int(rec_cooldown_until - time.time())
    with r1:
        if rec_active and rec_file is not None:
            if rec_label == 0 and cooldown_rem > 0:
                st.warning(
                    f"File `{rec_file.name}` — Đang chờ cảm biến nguội: còn **{cooldown_rem} s**"
                )
            else:
                st.info(
                    f"Đang ghi vào `{rec_file.name}` — Nhãn hiện tại: **{rec_label}**"
                )
        elif rec_file is not None:
            st.caption(f"Đã dừng ghi. File gần nhất: `{rec_file.name}`")
        else:
            st.caption("Thu dữ liệu TinyML: Chưa bắt đầu ghi.")
    r2.metric("Mẫu nhãn 0 (Bình thường)", rec_count_0)
    r3.metric("Mẫu nhãn 1 (Bất thường)", rec_count_1)

    # Nhật ký 20 sự kiện AI gần nhất (#63)
    st.subheader("Nhật ký sự kiện AI (20 sự kiện gần nhất)")
    if events:
        st.dataframe(events, use_container_width=True, hide_index=True)
    else:
        st.caption("Chưa có sự kiện nào trên `room1/event`.")

    # Phản hồi lệnh gần nhất
    st.caption("Phản hồi lệnh gần nhất (`room1/cmd/resp`):")
    if last_resp is not None:
        st.json(last_resp)
    else:
        st.text("Chưa có lệnh nào.")


live()

st.divider()
st.subheader("Điều khiển tại chỗ")

col1, col2, col3, col4, col5, col6 = st.columns(6)
with col1:
    if st.button("Quạt 0 (Tắt)", use_container_width=True):
        send_cmd("setFan", 0)
with col2:
    if st.button("Quạt 1", use_container_width=True):
        send_cmd("setFan", 1)
with col3:
    if st.button("Quạt 2", use_container_width=True):
        send_cmd("setFan", 2)
with col4:
    if st.button("Bật đèn", use_container_width=True):
        send_cmd("setLight", True)
with col5:
    if st.button("Tắt đèn", use_container_width=True):
        send_cmd("setLight", False)
with col6:
    if st.button("Về auto", use_container_width=True):
        send_cmd("setMode", "auto")

st.divider()
st.subheader("Thu dữ liệu TinyML")

with data["lock"]:
    is_recording = data["rec_active"]
    current_label = data["rec_label"]

rc1, rc2 = st.columns([1, 2])
with rc1:
    if not is_recording:
        if st.button("Bắt đầu ghi", type="primary", use_container_width=True):
            RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
            csv_path = RAW_DATA_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            with data["lock"]:
                data["rec_file"] = csv_path
                data["rec_last_seq"] = None
                data["rec_count_0"] = 0
                data["rec_count_1"] = 0
                data["rec_active"] = True
            st.rerun()
    else:
        if st.button("Dừng ghi", use_container_width=True):
            with data["lock"]:
                data["rec_active"] = False
            st.rerun()

with rc2:
    def on_anomaly_toggle():
        with data["lock"]:
            if st.session_state.anomaly_switch:
                data["rec_label"] = 1
                data["rec_cooldown_until"] = 0.0
            else:
                if data["rec_label"] == 1:
                    data["rec_cooldown_until"] = time.time() + COOLDOWN_S
                data["rec_label"] = 0

    st.session_state.setdefault("anomaly_switch", current_label == 1)
    st.toggle("Đang tạo bất thường", key="anomaly_switch", on_change=on_anomaly_toggle)