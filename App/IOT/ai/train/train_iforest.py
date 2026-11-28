#!/usr/bin/env python3
"""
train_iforest.py - Huấn luyện mô hình Isolation Forest phát hiện bất thường môi trường trên Gateway (Issue #66 - Tiêu chí T09)
Khớp 100% CONTRACT.md (mục 10) và TASKS_W3.md (mục 4), đã cập nhật theo review của MinhSit trên PR #73:
  1. Chỉ huấn luyện trên mẫu nhãn 0 (loại bỏ các khoảng có tác động trong file .txt và 300s cooldown sau đó).
  2. Bỏ đặc trưng giờ trong ngày, chỉ giữ 3 đặc trưng cảm biến: [temperature, humidity, light].
  3. Báo lỗi và dừng nếu không đủ dữ liệu thực tế (< 100 mẫu), không sinh dữ liệu giả.
Tác giả: Tuấn (TV2 - Gateway)
"""

import json
import logging
from pathlib import Path
from typing import List, Optional, Set, Tuple

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [Train-IForest] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("train_iforest")

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "iforest.joblib"
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VN_OFFSET_S = 7 * 3600  # UTC+7
COOLDOWN_S = 300       # 5 phút sau khoảng nhãn 1


def to_sec(text: str) -> int:
    """'HH:MM' hoặc 'HH:MM:SS' -> số giây tính từ 00:00."""
    parts = [int(p) for p in text.strip().split(":")]
    if len(parts) == 2:
        parts.append(0)
    if len(parts) != 3:
        raise ValueError(f"Giờ sai định dạng: {text!r} (cần HH:MM hoặc HH:MM:SS)")
    h, m, s = parts
    return h * 3600 + m * 60 + s


def read_windows(txt_path: Path) -> List[Tuple[int, int]]:
    """Đọc file .txt chứa các khoảng thời gian nhãn 1 (áp tay/thổi hơi)."""
    if not txt_path.exists():
        return []
    windows = []
    for no, raw in enumerate(txt_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        fields = line.split()
        if len(fields) != 2:
            raise ValueError(f"{txt_path}:{no}: Cần 2 mốc giờ 'bắt_đầu kết_thúc': {raw!r}")
        start, end = to_sec(fields[0]), to_sec(fields[1])
        if end <= start:
            raise ValueError(f"{txt_path}:{no}: Giờ kết thúc phải sau giờ bắt đầu: {raw!r}")
        windows.append((start, end))
    return windows


def label_of(t_sec: int, windows: List[Tuple[int, int]], cooldown: int = COOLDOWN_S) -> Optional[int]:
    """
    Xác định nhãn mẫu theo giờ Việt Nam:
    - Nằm trong khoảng tác động -> nhãn 1.
    - Nằm trong khoảng cooldown sau tác động -> None (bỏ mẫu).
    - Còn lại -> nhãn 0 (bình thường).
    """
    for start, end in windows:
        if start <= t_sec <= end:
            return 1
    for start, end in windows:
        if end < t_sec <= end + cooldown:
            return None
    return 0


def read_text_any(path: Path) -> str:
    """Đọc file log hỗ trợ cả UTF-16 (PowerShell 5) và UTF-8."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def load_clean_training_data(data_dir: Path) -> np.ndarray:
    """
    Đọc dữ liệu sạch (chỉ lấy nhãn 0) từ các file log MQTT trong data/mqtt_log/.
    Mỗi mẫu gồm đúng 3 đặc trưng: [temperature, humidity, light].
    """
    samples = []
    seen_ts: Set[int] = set()

    log_dir = data_dir / "mqtt_log"
    if not log_dir.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục log: {log_dir}")

    log_files = sorted(list(log_dir.glob("*.log")))
    if not log_files:
        raise FileNotFoundError(f"Không tìm thấy file .log nào trong {log_dir}")

    total_read = 0
    total_label_0 = 0
    total_dropped = 0

    for log_file in log_files:
        txt_file = log_file.with_suffix(".txt")
        windows = read_windows(txt_file) if txt_file.exists() else []
        logger.info(
            "Đang xử lý log: %s (Có %d khoảng bất thường trong file %s)",
            log_file.name,
            len(windows),
            txt_file.name if txt_file.exists() else "không có (coi toàn bộ nhãn 0)",
        )

        content = read_text_any(log_file)
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            if not line.startswith("{"):
                brace = line.find("{")
                if brace < 0:
                    continue
                line = line[brace:]

            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Bỏ bản ghi mất cảm biến hoặc trùng ts
            if (
                "temperature" not in data
                or "humidity" not in data
                or "light" not in data
                or "ts" not in data
            ):
                continue

            ts = int(data["ts"])
            if ts in seen_ts:
                continue
            seen_ts.add(ts)
            total_read += 1

            # Lọc nhãn theo file .txt
            t_sec = (int(ts / 1000) + VN_OFFSET_S) % 86400
            lbl = label_of(t_sec, windows, cooldown=COOLDOWN_S)

            if lbl == 0:
                # Chỉ lấy nhãn 0 (môi trường bình thường)
                samples.append([
                    float(data["temperature"]),
                    float(data["humidity"]),
                    float(data["light"]),
                ])
                total_label_0 += 1
            else:
                total_dropped += 1

    logger.info(
        "Thống kê lọc dữ liệu: Đọc %d mẫu hợp lệ -> Giữ lại %d mẫu nhãn 0 (Loại bỏ %d mẫu có tác động / cooldown)",
        total_read,
        total_label_0,
        total_dropped,
    )

    if len(samples) < 100:
        raise ValueError(
            f"Số lượng mẫu nhãn 0 quá ít ({len(samples)} mẫu, yêu cầu >= 100 mẫu). "
            f"Vui lòng kiểm tra lại file log hoặc pull thêm log từ main!"
        )

    return np.array(samples)


def train(data_dir: Path = DEFAULT_DATA_DIR, model_out: Path = DEFAULT_MODEL_PATH) -> IsolationForest:
    """Huấn luyện mô hình Isolation Forest (3 đặc trưng) và lưu ra file joblib."""
    logger.info("Bắt đầu chuẩn bị dữ liệu huấn luyện từ: %s", data_dir)
    X = load_clean_training_data(data_dir)
    n_samples = len(X)
    logger.info("Số mẫu sạch đưa vào huấn luyện: %d", n_samples)

    # Do tập dữ liệu đã được lọc sạch hoàn toàn nhãn 1, đặt contamination thấp (0.02)
    # để tránh gán nhầm các mẫu phòng bình thường thành bất thường
    contamination = 0.02
    clf = IsolationForest(
        n_estimators=100,
        max_samples="auto",
        contamination=contamination,
        random_state=42,
    )
    clf.fit(X)

    preds = clf.predict(X)
    n_anomalies = int(np.sum(preds == -1))
    ratio = (n_anomalies / n_samples) * 100.0

    logger.info("Kết quả huấn luyện:")
    logger.info("  - Tổng mẫu sạch : %d", n_samples)
    logger.info("  - Mẫu ngoại lai : %d (%.2f%%)", n_anomalies, ratio)
    logger.info("  - Đặc trưng     : [temperature, humidity, light] (3 đặc trưng)")

    model_out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, model_out)
    logger.info("Đã lưu mô hình thành công vào: %s", model_out)

    return clf


if __name__ == "__main__":
    train()
