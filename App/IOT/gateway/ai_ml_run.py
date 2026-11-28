#!/usr/bin/env python3
"""
ai_ml_run.py - Runner độc lập lắng nghe telemetry và phát hiện bất thường bằng Isolation Forest (Issue #66)
Tác giả: Tuấn (TV2 - Gateway)

Nhiệm vụ:
  1. Subscribe room1/telemetry trên Mosquitto local.
  2. Gọi check_anomaly_ml(sample) từ ai_ml.py.
  3. Khi có bất thường, publish room1/event đúng CONTRACT mục 10.
  4. bridge.py sẽ tự động chuyển tiếp room1/event lên CoreIOT qua _handle_local_event.
"""

import json
import logging
import os
import signal
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt

from ai_ml import check_anomaly_ml, load_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [AI-Run] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ai_ml_run")

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
CLIENT_ID = "room1-gateway-ai-ml"


def main():
    logger.info("=== Khởi động AI Isolation Forest Runner (Tuấn - TV2) ===")
    model = load_model()
    if model is None:
        logger.error("Không tìm thấy mô hình. Vui lòng chạy python App/IOT/ai/train/train_iforest.py trước!")
        sys.exit(1)

    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=CLIENT_ID)
    else:
        client = mqtt.Client(client_id=CLIENT_ID)

    def on_connect(c, userdata, flags, rc):
        if rc == 0:
            logger.info("Đã kết nối tới Local Broker (%s:%d)", MQTT_HOST, MQTT_PORT)
            c.subscribe("room1/telemetry", qos=0)
            logger.info("Đã subscribe [room1/telemetry], sẵn sàng phát hiện bất thường môi trường...")
        else:
            logger.error("Kết nối Local Broker thất bại (rc=%s)", rc)

    def on_message(c, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return

        event = check_anomaly_ml(payload, model=model)
        if event:
            payload_event = json.dumps(event, ensure_ascii=False)
            c.publish("room1/event", payload_event, qos=0)
            logger.warning("ĐÃ PHÁT HIỆN BẤT THƯỜNG -> Publish [room1/event]: %s", payload_event)

    client.on_connect = on_connect
    client.on_message = on_message

    def handle_exit(sig, frame):
        logger.info("Đang dừng AI Isolation Forest Runner...")
        client.loop_stop()
        client.disconnect()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    try:
        client.connect(MQTT_HOST, MQTT_PORT, 60)
        client.loop_forever()
    except KeyboardInterrupt:
        handle_exit(None, None)
    except Exception as e:
        logger.error("Lỗi chạy AI Runner: %s", e)


if __name__ == "__main__":
    main()
