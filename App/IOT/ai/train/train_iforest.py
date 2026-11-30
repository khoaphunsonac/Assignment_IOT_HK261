#!/usr/bin/env python3
"""
train_iforest.py - Huấn luyện mô hình Isolation Forest phát hiện bất thường môi trường trên Gateway (Issue #66 - Tiêu chí T09)
Khớp 100% CONTRACT.md (mục 10) và TASKS_W3.md (mục 4), đã cập nhật theo review của MinhSit trên PR #73:
  1. Sử dụng đặc trưng vi sai cửa sổ ngắn: [dT, dH, dlight] so với mẫu cách đó khoảng 30s.
  2. Chỉ huấn luyện trên mẫu nhãn 0 (loại bỏ các khoảng có tác động trong file .txt và 300s cooldown sau đó).
  3. Đánh giá kiểm chứng chéo trên ngày 25/11 (sạch) và các khoảng bất thường ngày 19/11.
Tác giả: Tuấn (TV2 - Gateway)
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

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
WINDOW_SEC = 30        # Cửa sổ so sánh vi sai (30 giây)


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


def read_text_any(path: Path) -> str:
    """Đọc file log hỗ trợ cả UTF-16 (PowerShell 5) và UTF-8."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def parse_log_file(log_path: Path) -> Tuple[List[Dict[str, Any]], List[Tuple[int, int]]]:
    """Phân tích file log MQTT và file .txt nhãn tương ứng."""
    txt_path = log_path.with_suffix(".txt")
    windows = read_windows(txt_path) if txt_path.exists() else []

    records = []
    content = read_text_any(log_path)
    seen_ts: Set[int] = set()

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        brace = line.find("{")
        if brace < 0:
            continue
        try:
            d = json.loads(line[brace:])
            if (
                "temperature" not in d
                or "humidity" not in d
                or "light" not in d
                or "ts" not in d
            ):
                continue
            ts = int(d["ts"])
            if ts in seen_ts:
                continue
            seen_ts.add(ts)

            t_sec = (int(ts / 1000) + VN_OFFSET_S) % 86400
            lbl = 0
            for s, e in windows:
                if s <= t_sec <= e:
                    lbl = 1
                    break
            if lbl == 0:
                for s, e in windows:
                    if e < t_sec <= e + COOLDOWN_S:
                        lbl = -1  # cooldown
                        break

            records.append({
                "ts": ts,
                "t_sec": t_sec,
                "temp": float(d["temperature"]),
                "hum": float(d["humidity"]),
                "light": float(d["light"]),
                "label": lbl,
            })
        except Exception:
            continue

    records.sort(key=lambda x: x["ts"])
    return records, windows


def extract_diff_features(
    records: List[Dict[str, Any]], window_sec: int = WINDOW_SEC
) -> Tuple[np.ndarray, List[Dict[str, Any]]]:
    """
    Tính đặc trưng vi sai [dT, dH, dlight] giữa mẫu hiện tại và mẫu cách đó ~30s.
    """
    X = []
    valid_recs = []
    window_ms = window_sec * 1000

    for i, curr in enumerate(records):
        best_prev = None
        best_diff = float("inf")
        for j in range(i - 1, -1, -1):
            prev = records[j]
            diff = abs((curr["ts"] - prev["ts"]) - window_ms)
            if diff < best_diff:
                best_diff = diff
                best_prev = prev
            if curr["ts"] - prev["ts"] > window_ms * 1.5:
                break

        # Chỉ nhận nếu có mẫu tham chiếu trong khoảng 15s - 45s
        if best_prev and abs(curr["ts"] - best_prev["ts"] - window_ms) <= 15000:
            dT = round(curr["temp"] - best_prev["temp"], 2)
            dH = round(curr["hum"] - best_prev["hum"], 2)
            dlight = round(curr["light"] - best_prev["light"], 1)
            X.append([dT, dH, dlight])
            valid_recs.append(curr)

    return np.array(X) if X else np.empty((0, 3)), valid_recs


def train(data_dir: Path = DEFAULT_DATA_DIR, model_out: Path = DEFAULT_MODEL_PATH) -> IsolationForest:
    """Huấn luyện mô hình Isolation Forest vi sai (3 đặc trưng: [dT, dH, dlight])."""
    log_dir = data_dir / "mqtt_log"
    logger.info("Nạp dữ liệu huấn luyện (nhãn 0 ngày 19/11 và 29/11) từ: %s", log_dir)

    train_files = [
        log_dir / "mqtt_20261119_sang.log",
        log_dir / "mqtt_20261119_sang2.log",
        log_dir / "mqtt_20261129_sang.log",
    ]
    train_X_list = []

    for f in train_files:
        if not f.exists():
            continue
        recs, _ = parse_log_file(f)
        feats, valid_recs = extract_diff_features(recs, WINDOW_SEC)
        for x, r in zip(feats, valid_recs):
            if r["label"] == 0:
                train_X_list.append(x)

    if len(train_X_list) < 100:
        raise ValueError(
            f"Số lượng mẫu nhãn 0 quá ít ({len(train_X_list)} mẫu, yêu cầu >= 100 mẫu). "
            f"Vui lòng kiểm tra lại file log!"
        )

    X_train = np.array(train_X_list)
    logger.info("Số mẫu sạch đưa vào huấn luyện (nhãn 0 ngày 19/11 và 29/11): %d mẫu", len(X_train))

    # Contamination = 0.01 để model nắm bắt chặt chẽ phân phối vi sai bình thường
    clf = IsolationForest(
        n_estimators=100,
        max_samples="auto",
        contamination=0.01,
        random_state=42,
    )
    clf.fit(X_train)

    model_out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, model_out)
    logger.info("Đã lưu mô hình Isolation Forest vi sai vào: %s", model_out)

    # Đánh giá kiểm chứng chéo
    evaluate(clf, log_dir)

    return clf


def evaluate(clf: IsolationForest, log_dir: Path):
    """Đánh giá model trên ngày 25/11 sạch và các khoảng bất thường 19/11."""
    logger.info("=== BẮT ĐẦU ĐÁNH GIÁ MÔ HÌNH KIỂM CHỨNG CHÉO ===")

    # 1. Kiểm chứng trên 25/11 sạch
    file_25 = log_dir / "mqtt_20261125_chieu.log"
    if file_25.exists():
        recs_25, _ = parse_log_file(file_25)
        X_25, _ = extract_diff_features(recs_25, WINDOW_SEC)
        if len(X_25) > 0:
            preds_25 = clf.predict(X_25)
            fp_count = int(np.sum(preds_25 == -1))
            fp_rate = (fp_count / len(X_25)) * 100.0
            logger.info(
                "1. Kiểm chứng trên ngày 25/11 sạch (100%% phòng bình thường):"
            )
            logger.info("   - Tổng mẫu test : %d", len(X_25))
            logger.info("   - Báo sai (FP)  : %d / %d (%.2f%%)", fp_count, len(X_25), fp_rate)

    # 2. Kiểm chứng khả năng phát hiện các khoảng bất thường 19/11
    logger.info("2. Kiểm chứng độ nhạy trên các khoảng bất thường thực tế ngày 19/11:")
    train_files = [log_dir / "mqtt_20261119_sang.log", log_dir / "mqtt_20261119_sang2.log"]
    caught_count = 0
    total_valid_windows = 0

    idx = 1
    for f in train_files:
        if not f.exists():
            continue
        recs, windows = parse_log_file(f)
        X_feats, valid_recs = extract_diff_features(recs, WINDOW_SEC)
        preds = clf.predict(X_feats)

        for s, e in windows:
            in_window_samples = [
                p for p, r in zip(preds, valid_recs) if s <= r["t_sec"] <= e
            ]
            if not in_window_samples:
                logger.info("   - Khoảng #%d (%s): 0 mẫu trong log (kết thúc trước log)", idx, f.name)
                idx += 1
                continue

            total_valid_windows += 1
            detected_samples = sum(1 for p in in_window_samples if p == -1)
            is_caught = detected_samples > 0
            if is_caught:
                caught_count += 1
            logger.info(
                "   - Khoảng #%d (%s): Bắt được %d/%d mẫu bất thường -> %s",
                idx,
                f.name,
                detected_samples,
                len(in_window_samples),
                "ĐÃ BẮT" if is_caught else "BỎ SÓT",
            )
            idx += 1

    pct = (caught_count / total_valid_windows * 100.0) if total_valid_windows > 0 else 0.0
    logger.info(
        "   => TỔNG KẾT: Bắt được %d / %d khoảng bất thường thực tế (%.1f%%)",
        caught_count,
        total_valid_windows,
        pct,
    )


if __name__ == "__main__":
    train()
