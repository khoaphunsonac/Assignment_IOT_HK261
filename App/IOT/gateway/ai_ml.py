#!/usr/bin/env python3
"""
ai_ml.py - Module phát hiện bất thường môi trường bằng Isolation Forest trên Gateway (Issue #66 - Tiêu chí T09)
Khớp 100% CONTRACT.md (mục 10) và TASKS_W3.md (mục 4), đã cập nhật theo review của MinhSit trên PR #73:
  - Sử dụng đặc trưng vi sai cửa sổ ngắn: [dT, dH, dlight] so với mẫu cách đó khoảng 30s.
  - Loại bỏ hoàn toàn lỗi báo sai khi đổi ngày/phòng thí nghiệm khác.
Tác giả: Tuấn (TV2 - Gateway)
"""

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib

logger = logging.getLogger("gateway_ai_ml")

DEFAULT_MODEL_FILE = (
    Path(__file__).resolve().parent.parent / "ai" / "models" / "iforest.joblib"
)

# Trạng thái theo dõi bất thường và lịch sử telemetry gần nhất để tính vi sai
_is_currently_anomaly: bool = False
_consecutive_anomalies: int = 0
CONSECUTIVE_ANOMALY_THRESHOLD: int = 5  # Bắt buộc 5 mẫu bất thường liên tiếp (~10s) mới phát sự kiện
_loaded_model = None
_telemetry_history: List[Dict[str, Any]] = []
WINDOW_MS = 30000  # 30 giây


def load_model(path: Optional[Union[str, Path]] = None):
    """Nạp mô hình Isolation Forest từ file joblib."""
    global _loaded_model
    target_path = Path(path).resolve() if path else DEFAULT_MODEL_FILE
    if not target_path.is_file():
        logger.warning("Chưa tìm thấy file mô hình tại %s. Đang nạp None.", target_path)
        _loaded_model = None
        return None

    try:
        _loaded_model = joblib.load(target_path)
        logger.info("Đã nạp mô hình Isolation Forest từ: %s", target_path)
        return _loaded_model
    except Exception as e:
        logger.error("Lỗi khi nạp mô hình %s: %s", target_path, e)
        _loaded_model = None
        return None


def reset_anomaly_state():
    """Reset cờ trạng thái bất thường và lịch sử vi sai (dùng cho unit test hoặc khi khởi động lại)."""
    global _is_currently_anomaly, _consecutive_anomalies, _telemetry_history
    _is_currently_anomaly = False
    _consecutive_anomalies = 0
    _telemetry_history.clear()


def get_diff_features(sample: Dict[str, Any], now_ms: int) -> Tuple[float, float, float]:
    """
    Tính đặc trưng vi sai [dT, dH, dlight] so với mẫu cách đó khoảng 30s.
    Nếu sample truyền trực tiếp 'dT', 'dH', 'dlight' thì ưu tiên sử dụng (dùng cho test).
    """
    global _telemetry_history

    if "dT" in sample and "dH" in sample and "dlight" in sample:
        return float(sample["dT"]), float(sample["dH"]), float(sample["dlight"])

    temp = float(sample["temperature"])
    hum = float(sample["humidity"])
    light = float(sample["light"])

    # Dọn dẹp các mẫu quá 90s
    _telemetry_history = [s for s in _telemetry_history if now_ms - s["ts"] <= 90000]

    # Tìm mẫu trong quá khứ gần now_ms - WINDOW_MS nhất
    best_sample = None
    best_diff = float("inf")

    for prev in _telemetry_history:
        diff = abs((now_ms - prev["ts"]) - WINDOW_MS)
        if diff < best_diff:
            best_diff = diff
            best_sample = prev

    # Lưu mẫu hiện tại vào buffer
    _telemetry_history.append({
        "ts": now_ms,
        "temp": temp,
        "hum": hum,
        "light": light,
    })

    # Nếu chưa có mẫu trong khoảng 15s - 45s (chưa đủ lịch sử), coi biến thiên là 0 (bình thường)
    if best_sample is None or abs((now_ms - best_sample["ts"]) - WINDOW_MS) > 15000:
        return (0.0, 0.0, 0.0)

    dT = round(temp - best_sample["temp"], 2)
    dH = round(hum - best_sample["hum"], 2)
    dlight = round(light - best_sample["light"], 1)
    return (dT, dH, dlight)


def check_anomaly_ml(sample: Dict[str, Any], model=None) -> Optional[Dict[str, Any]]:
    """
    Kiểm tra bất thường môi trường bằng học máy Isolation Forest (đặc trưng vi sai [dT, dH, dlight]).
    - Đầu vào: bản tin telemetry local (room1/telemetry) có chứa temperature, humidity, light, ts.
    - Điều kiện bỏ qua: thiếu một trong các key cảm biến (vd khi Node A mất kết nối) -> trả về None.
    - Đầu ra: Bản tin sự kiện room1/event đúng CONTRACT mục 10:
        {"ts": ..., "type": "anomaly_ml", "level": "warning", "msg": "..."}
      hoặc None nếu bình thường / đã báo rồi.
    """
    global _is_currently_anomaly, _consecutive_anomalies, _loaded_model

    clf = model or _loaded_model
    if clf is None:
        clf = load_model()
        if clf is None:
            return None

    # 1. Kiểm tra đủ key cảm biến (Node A mất thì bỏ qua)
    temp = sample.get("temperature")
    hum = sample.get("humidity")
    light = sample.get("light")

    if temp is None or hum is None or light is None:
        return None

    try:
        temp_val = float(temp)
        hum_val = float(hum)
        light_val = float(light)
    except (ValueError, TypeError):
        return None

    ts_ms = sample.get("ts")
    ts_event = int(ts_ms) if ts_ms is not None else int(time.time() * 1000)

    # 2. Tính đặc trưng vi sai [dT, dH, dlight]
    dT, dH, dlight = get_diff_features(sample, ts_event)

    # 3. Dự đoán bất thường bằng mô hình Isolation Forest
    try:
        features = [[dT, dH, dlight]]
        pred = clf.predict(features)[0]  # 1: bình thường, -1: bất thường
    except Exception as e:
        logger.error("Lỗi khi dự đoán Isolation Forest: %s", e)
        return None

    # 4. Quản lý trạng thái thông báo: Chỉ bắn sự kiện khi có ít nhất 5 mẫu bất thường liên tiếp
    if pred == -1:
        _consecutive_anomalies += 1
        if _consecutive_anomalies >= CONSECUTIVE_ANOMALY_THRESHOLD:
            if not _is_currently_anomaly:
                _is_currently_anomaly = True
                event = {
                    "ts": ts_event,
                    "type": "anomaly_ml",
                    "level": "warning",
                    "msg": (
                        f"Bất thường môi trường phát hiện bởi Isolation Forest "
                        f"(Nhiệt độ: {temp_val:.1f}°C, Độ ẩm: {hum_val:.1f}%, Ánh sáng: {int(light_val)} ADC)"
                    ),
                }
                logger.warning(
                    "AI Gateway phát hiện bất thường liên tiếp %d mẫu: %s (dT=%.2f, dH=%.2f, dlight=%.1f)",
                    _consecutive_anomalies,
                    event["msg"],
                    dT,
                    dH,
                    dlight,
                )
                return event
            else:
                # Đang trong đợt bất thường, không báo lặp lại mỗi chu kỳ
                return None
        else:
            logger.debug(
                "Phát hiện mẫu bất thường (%d/%d mẫu liên tiếp)",
                _consecutive_anomalies,
                CONSECUTIVE_ANOMALY_THRESHOLD,
            )
            return None
    else:
        # Trở về trạng thái bình thường -> reset chuỗi bất thường liên tiếp
        _consecutive_anomalies = 0
        if _is_currently_anomaly:
            logger.info("Chỉ số môi trường đã trở về trạng thái bình thường.")
            _is_currently_anomaly = False
        return None
