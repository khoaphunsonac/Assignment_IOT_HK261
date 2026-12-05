#!/usr/bin/env python3
"""
ai_events.py - Phát hiện 3 sự kiện theo luật + móc nối Isolation Forest (#62, #66 - T09)
Khớp CONTRACT.md mục 4 và mục 10.
"""

import argparse
import json
import logging
import os
import threading
import time
from typing import Any, Dict, List, Optional

import paho.mqtt.client as mqtt

try:
    from ai_ml import check_anomaly_ml
except ImportError:
    def check_anomaly_ml(sample: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return None


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [AI-Events] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("gateway_ai_events")

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
CLIENT_ID = "room1-ai"


class RuleEngine:
    """Bộ kiểm tra 3 luật (hàm thuần, truyền now_s để unit test không cần sleep)."""

    def __init__(
        self,
        waste_timeout_s: float = 120.0,
        stuck_count: int = 60,
        offline_timeout_s: float = 30.0,
        start_s: Optional[float] = None,
    ):
        self.waste_timeout_s = waste_timeout_s
        self.stuck_count = stuck_count
        self.offline_timeout_s = offline_timeout_s

        # 1. waste_energy
        self._waste_start_s: Optional[float] = None
        self._waste_reported: bool = False

        # 2. sensor_stuck: DHT20 (temperature + humidity gộp chung), light riêng
        self._stuck_state: Dict[str, Dict[str, Any]] = {
            "dht20": {"val": None, "count": 0, "reported": False},
            "light": {"val": None, "count": 0, "reported": False},
        }
        self._last_seq: Optional[int] = None

        # 3. node_offline
        self._node_a_offline_reported: bool = False
        self._last_telemetry_s: float = start_s if start_s is not None else time.time()
        self._telemetry_timeout_reported: bool = False

    def process_telemetry(
        self, sample: Dict[str, Any], now_s: Optional[float] = None
    ) -> List[Dict[str, Any]]:
        """Xử lý 1 bản tin room1/telemetry, trả danh sách sự kiện cần publish."""
        now = time.time() if now_s is None else now_s
        ts_ms = int(sample.get("ts") or int(now * 1000))
        events: List[Dict[str, Any]] = []

        # Đã có telemetry -> reset cờ mất telemetry Node B
        self._last_telemetry_s = now
        self._telemetry_timeout_reported = False

        # --- Luật 3a: node_offline (node_a_online == False) ---
        node_a_online = sample.get("node_a_online")
        if node_a_online is False:
            if not self._node_a_offline_reported:
                self._node_a_offline_reported = True
                events.append(
                    {
                        "ts": ts_ms,
                        "type": "node_offline",
                        "level": "warning",
                        "msg": "Node A mất kết nối ESP-NOW (node_a_online = false)",
                    }
                )
        elif node_a_online is True:
            self._node_a_offline_reported = False

        # --- Luật 1: waste_energy ---
        presence = sample.get("presence")
        fan_level = sample.get("fan_level", 0)
        light_on = sample.get("light_on", False)
        device_on = (isinstance(fan_level, (int, float)) and fan_level > 0) or (
            light_on is True
        )

        if presence is False and device_on:
            if self._waste_start_s is None:
                self._waste_start_s = now
            elif (
                (now - self._waste_start_s) >= self.waste_timeout_s
                and not self._waste_reported
            ):
                self._waste_reported = True
                mins = self.waste_timeout_s / 60.0
                events.append(
                    {
                        "ts": ts_ms,
                        "type": "waste_energy",
                        "level": "warning",
                        "msg": (
                            f"Thiết bị (quạt={fan_level}, đèn={'bật' if light_on else 'tắt'}) "
                            f"bật quá {mins:.1f} phút trong khi phòng trống"
                        ),
                    }
                )
        else:
            self._waste_start_s = None
            self._waste_reported = False

        # --- Luật 2: sensor_stuck ---
        # Bỏ qua bản tin trùng seq (Node B gửi lại telemetry khi bấm quạt/đèn)
        seq = sample.get("seq")
        is_dup_seq = seq is not None and seq == self._last_seq
        if seq is not None:
            self._last_seq = seq

        if not is_dup_seq:
            # 2a. DHT20: temperature và humidity phải cùng đứng yên K mẫu liên tiếp
            temp = sample.get("temperature")
            hum = sample.get("humidity")
            if (
                temp is not None
                and not isinstance(temp, bool)
                and hum is not None
                and not isinstance(hum, bool)
            ):
                dht_val = (temp, hum)
                st = self._stuck_state["dht20"]
                if dht_val == st["val"]:
                    st["count"] += 1
                else:
                    st["val"] = dht_val
                    st["count"] = 1
                    st["reported"] = False

                if st["count"] >= self.stuck_count and not st["reported"]:
                    st["reported"] = True
                    events.append(
                        {
                            "ts": ts_ms,
                            "type": "sensor_stuck",
                            "level": "warning",
                            "msg": (
                                f"Cảm biến DHT20 (temperature={temp}, humidity={hum}) "
                                f"cùng đứng yên trong {st['count']} mẫu liên tiếp"
                            ),
                        }
                    )

            # 2b. Light: kiểm tra riêng
            light = sample.get("light")
            if light is not None and not isinstance(light, bool):
                st = self._stuck_state["light"]
                if light == st["val"]:
                    st["count"] += 1
                else:
                    st["val"] = light
                    st["count"] = 1
                    st["reported"] = False

                if st["count"] >= self.stuck_count and not st["reported"]:
                    st["reported"] = True
                    events.append(
                        {
                            "ts": ts_ms,
                            "type": "sensor_stuck",
                            "level": "warning",
                            "msg": (
                                f"Cảm biến light đứng yên ở giá trị {light} "
                                f"trong {st['count']} mẫu liên tiếp"
                            ),
                        }
                    )

        return events

    def check_timeout(self, now_s: Optional[float] = None) -> List[Dict[str, Any]]:
        """Luật 3b: không nhận được room1/telemetry quá offline_timeout_s."""
        now = time.time() if now_s is None else now_s
        if (
            (now - self._last_telemetry_s) >= self.offline_timeout_s
            and not self._telemetry_timeout_reported
        ):
            self._telemetry_timeout_reported = True
            return [
                {
                    "ts": int(now * 1000),
                    "type": "node_offline",
                    "level": "warning",
                    "msg": (
                        f"Không nhận được dữ liệu room1/telemetry quá "
                        f"{int(self.offline_timeout_s)} giây"
                    ),
                }
            ]
        return []


def create_mqtt_client() -> mqtt.Client:
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=CLIENT_ID)
    return mqtt.Client(client_id=CLIENT_ID)


def run_service(waste_s: float, stuck_k: int, offline_s: float):
    engine = RuleEngine(
        waste_timeout_s=waste_s,
        stuck_count=stuck_k,
        offline_timeout_s=offline_s,
    )
    lock = threading.Lock()
    client = create_mqtt_client()

    def publish_event(ev: Dict[str, Any]):
        logger.warning("Phát hiện [%s]: %s", ev["type"], ev["msg"])
        client.publish("room1/event", json.dumps(ev, ensure_ascii=False), qos=0)

    def on_connect(c, userdata, flags, rc, *args):
        if rc == 0:
            logger.info("Đã nối Mosquitto %s:%d, subscribe room1/telemetry", MQTT_HOST, MQTT_PORT)
            c.subscribe("room1/telemetry", qos=0)
        else:
            logger.error("Kết nối MQTT lỗi rc=%s", rc)

    def on_message(c, userdata, msg):
        if msg.topic != "room1/telemetry":
            return
        try:
            sample = json.loads(msg.payload.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return

        with lock:
            events = engine.process_telemetry(sample)
            # Chỗ ghép học máy (#66): ai_ml.check_anomaly_ml(sample)
            ml_event = check_anomaly_ml(sample)
            if ml_event is not None:
                events.append(ml_event)

        for ev in events:
            publish_event(ev)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()

    try:
        while True:
            time.sleep(1.0)
            with lock:
                timeout_events = engine.check_timeout()
            for ev in timeout_events:
                publish_event(ev)
    except KeyboardInterrupt:
        logger.info("Dừng ai_events.py")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gateway AI Rule Engine (#62)")
    parser.add_argument("--waste-s", type=float, default=120.0, help="Ngưỡng waste_energy (giây)")
    parser.add_argument("--stuck-k", type=int, default=60, help="Số mẫu trùng liên tiếp cho sensor_stuck")
    parser.add_argument("--offline-s", type=float, default=30.0, help="Ngưỡng mất telemetry (giây)")
    args = parser.parse_args()
    run_service(args.waste_s, args.stuck_k, args.offline_s)