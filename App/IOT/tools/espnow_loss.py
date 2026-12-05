"""#81: tính tỉ lệ mất gói ESP-NOW (Node A -> Node B) từ log Serial của Node B.

Cách dùng (chạy ở thư mục gốc repo, đã activate .venv; script chỉ dùng thư viện chuẩn):
    python App/IOT/tools/espnow_loss.py Report/data/espnow_loss_log/b_20261205.log

Đầu vào:
  1. File .log: lưu từ `pio device monitor -f time -f log2file` khi Node B cắm laptop.
     Script chỉ đọc dòng thống kê Node B in 10 s/lần (node_b/src/espnow_rx.cpp, print_stats):
         09:41:02.123 > [B] === ESPNOW nhan=120 mat=0 trung=0 loss=0.00% | ghep_cap=1 A_reset=0 ...
     Phần "09:41:02.123 > " do filter `time` của PlatformIO thêm. Các dòng khác bị bỏ qua.
  2. File .txt CÙNG TÊN, cùng thư mục (b_20261205.txt). Mỗi dòng là 1 mức khoảng cách:
         <muc> <khoang_cach_m> <bat_dau> <ket_thuc> <ghi chú tùy ý, có dấu cách cũng được>
         7m       7    09:40   09:50   cung phong, nhin thay nhau
         goc_xa   11   10:00   10:10   goc cheo phong, co ban ghe chan
     Giờ theo đồng hồ laptop (cùng đồng hồ với log), HH:MM hoặc HH:MM:SS.
     Mức có số liệu sẵn (không nằm trong log này, vd lab 29/11) ghi chữ "so" ở cột 3,
     rồi 3 số nhan mat trung:
         gan 0.5 so 396 0 0 lab 29/11: Node A seq 396 sent_ok 396 resend 0
     Dòng bắt đầu bằng # là ghi chú.

Đầu ra:
  Report/data/espnow_loss.csv (đổi bằng --output), 1 dòng mỗi mức, cột:
    muc, khoang_cach_m, bat_dau, ket_thuc, thoi_gian_s,
    goi_gui   = goi_nhan + goi_mat (số seq Node A đã dùng trong khoảng đo)
    goi_nhan  = gói mới Node B nhận được (không tính gói trùng)
    goi_mat   = số seq bị nhảy cóc = gói Node A đã bỏ sau khi gửi lại hết lượt
    goi_trung = gói nhận 2 lần: dữ liệu tới B nhưng ACK về A bị mất, A gửi lại
    loss_pct  = goi_mat / goi_gui * 100  (tỉ lệ mất SAU gửi lại, mục tiêu < 1 %)
    ghi_chu
  Cột loss_pct là cột App/IOT/tools/summarize_measure.py (#83) đọc để làm Bảng 4.1.

Cách tính 1 mức:
  - Lấy dòng thống kê ĐẦU TIÊN có giờ >= bat_dau và dòng CUỐI CÙNG có giờ <= ket_thuc.
  - Bộ đếm Node B cộng dồn, nên số của mức = (dòng cuối) - (dòng đầu).
  - Node A khởi động lại (rút nguồn để dời chỗ) thì Node B tự đưa nhan/mat/trung về 0 và
    tăng A_reset (seq_on_packet, node_b_logic.cpp). Vì vậy A_reset phải GIỐNG NHAU ở mọi dòng
    trong khoảng đo; khác -> Node A đã reset giữa chừng, trừ ra số sai, script dừng.

Vì sao đo phía Node B (không phải Node A): Node B đếm theo seq nhảy cóc nên đếm đúng gói
thật sự không tới. Phía Node A chỉ biết ACK, ACK mất mà dữ liệu đã tới thì A vẫn tính lỗi.
Giới hạn: gói cuối khoảng đo nếu mất thì chỉ được đếm khi gói kế tiếp tới -> lệch tối đa vài gói
ở biên, không đáng kể với ~300 gói/mức.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

# Giờ ở đầu dòng (filter time), rồi đúng format printf ở print_stats() của node_b/src/espnow_rx.cpp.
# Bắt lỏng phần giữa (".*?") giống serial_to_csv.py, để không gãy nếu filter đổi dấu phân cách.
STAT_RE = re.compile(
    r"^(\d{1,2}):(\d{2}):(\d{2})(?:\.\d+)?.*?\[B\] === ESPNOW nhan=(\d+) mat=(\d+) trung=(\d+)"
    r" loss=[\d.]+%? \| ghep_cap=(\d+) A_reset=(\d+)"
)

# 3 bộ đếm dùng để tính, chung cho dòng log và dòng "so" trong .txt
KEYS = ["nhan", "mat", "trung"]

COLUMNS = ["muc", "khoang_cach_m", "bat_dau", "ket_thuc", "thoi_gian_s", "goi_gui", "goi_nhan",
           "goi_mat", "goi_trung", "loss_pct", "ghi_chu"]


def to_sec(text):
    """'HH:MM' hoặc 'HH:MM:SS' -> số giây từ 00:00.

    Vào: chuỗi giờ. Ra: int. Sai format -> ValueError (hàm gọi in rõ dòng nào sai).
    Giống to_sec của serial_to_csv.py để 2 script ghi giờ cùng một kiểu.
    """
    parts = [int(p) for p in text.split(":")]
    if len(parts) == 2:
        parts.append(0)
    if len(parts) != 3:
        raise ValueError(f"giờ sai format: {text!r} (cần HH:MM hoặc HH:MM:SS)")
    h, m, s = parts
    return h * 3600 + m * 60 + s


def read_stats(log_path):
    """Đọc file log -> list dict, mỗi dict là 1 dòng thống kê Node B.

    Vào: Path file .log. Ra: list theo đúng thứ tự trong file, mỗi phần tử
      {"t": giây từ 00:00, "nhan":..., "mat":..., "trung":..., "ghep_cap":..., "a_reset":...}.
    Đọc errors="replace": log USB-CDC của ESP32-S3 đôi khi rớt/lỗi byte (gặp từ lab 10/11),
    dòng hỏng thì regex không khớp và bị bỏ, không làm script chết.
    """
    stats = []
    with log_path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            m = STAT_RE.search(line)
            if not m:
                continue
            h, mi, s, nhan, mat, trung, ghep, a_reset = (int(x) for x in m.groups())
            stats.append({"t": h * 3600 + mi * 60 + s, "nhan": nhan, "mat": mat, "trung": trung,
                          "ghep_cap": ghep, "a_reset": a_reset})
    return stats


def read_levels(txt_path):
    """Đọc file .txt mô tả các mức -> list dict.

    Vào: Path file .txt. Ra: list, mỗi phần tử một trong 2 dạng:
      {"muc", "kc", "kind": "log", "start", "end", "start_s", "end_s", "note"}  mức đo trong log này
      {"muc", "kc", "kind": "so",  "counts": {nhan, mat, trung}, "note"}        mức có số sẵn
    Dòng sai format (kể cả còn chữ HH:MM:SS hay ? của file mẫu) -> dừng script, in số dòng,
    để không ra CSV thiếu mức mà không biết.
    """
    if not txt_path.exists():
        sys.exit(f"Không thấy {txt_path}. Tạo file .txt cùng tên với .log (xem đầu script).")
    levels = []
    for no, raw in enumerate(txt_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        f = line.split()
        if len(f) < 4:
            sys.exit(f"{txt_path}:{no}: cần ít nhất 4 cột 'muc khoang_cach bat_dau ket_thuc': {raw!r}")
        muc, kc = f[0], f[1]
        try:
            float(kc)
        except ValueError:
            sys.exit(f"{txt_path}:{no}: khoang_cach_m phải là số (mét): {kc!r}")
        if f[2] == "so":
            try:
                counts = dict(zip(KEYS, (int(x) for x in f[3:6])))
            except ValueError:
                counts = {}
            if len(counts) != 3:
                sys.exit(f"{txt_path}:{no}: dòng 'so' cần đủ 3 số nguyên nhan mat trung: {raw!r}")
            levels.append({"muc": muc, "kc": kc, "kind": "so", "counts": counts,
                           "note": " ".join(f[6:])})
            continue
        try:
            start_s, end_s = to_sec(f[2]), to_sec(f[3])
        except ValueError as e:
            sys.exit(f"{txt_path}:{no}: {e}")
        if end_s <= start_s:
            sys.exit(f"{txt_path}:{no}: giờ kết thúc phải sau giờ bắt đầu: {raw!r}")
        levels.append({"muc": muc, "kc": kc, "kind": "log", "start": f[2], "end": f[3],
                       "start_s": start_s, "end_s": end_s, "note": " ".join(f[4:])})
    if not levels:
        sys.exit(f"{txt_path}: chưa có dòng mức nào.")
    return levels


def delta_in_window(stats, level):
    """Lấy số của 1 mức = dòng thống kê cuối - dòng đầu trong [bat_dau, ket_thuc].

    Vào: list từ read_stats, 1 mức dạng "log". Ra: (counts {nhan, mat, trung}, số giây giữa 2 dòng).
    Dừng script nếu:
      - trong khoảng có < 2 dòng thống kê (ghi sai giờ, hoặc monitor bị ngắt);
      - A_reset đổi trong khoảng: Node A khởi động lại, Node B đã xóa bộ đếm, trừ ra vô nghĩa;
      - nhan không tăng: Node A không gửi được gói nào (mất kết nối hoặc DHT20 lỗi) ->
        không có số để tính, ghi lại trong nhận xét là "ngoài tầm".
    """
    rows = [r for r in stats if level["start_s"] <= r["t"] <= level["end_s"]]
    name = level["muc"]
    if len(rows) < 2:
        sys.exit(f"Mức {name}: chỉ có {len(rows)} dòng thống kê trong {level['start']}-{level['end']}. "
                 "Kiểm giờ trong .txt (đồng hồ laptop) và log có dòng '[B] === ESPNOW ...'.")
    resets = sorted({r["a_reset"] for r in rows})
    if len(resets) > 1:
        sys.exit(f"Mức {name}: A_reset đổi {resets} trong khoảng đo => Node A đã khởi động lại giữa chừng. "
                 "Lùi bat_dau tới sau lúc reset, hoặc đo lại mức này.")
    first, last = rows[0], rows[-1]
    counts = {k: last[k] - first[k] for k in KEYS}
    if counts["nhan"] <= 0:
        sys.exit(f"Mức {name}: Node B không nhận thêm gói nào trong khoảng đo (Node A mất kết nối "
                 "hoặc DHT20 lỗi). Ghi lại là ngoài tầm, bỏ dòng này khỏi .txt hoặc đo lại gần hơn.")
    return counts, last["t"] - first["t"]


def make_row(level, counts, seconds):
    """3 bộ đếm của 1 mức -> 1 dòng CSV (dict theo COLUMNS).

    Vào: mức, counts {nhan, mat, trung}, số giây đo (None nếu là dòng "so").
    Ra: dict. goi_gui = nhan + mat (đúng mẫu số Node B dùng ở seq_loss_pct).
    Làm tròn 2 chữ số: 300 gói thì 1 gói = 0.33 %, 2 chữ số là đủ phân biệt.
    """
    sent = counts["nhan"] + counts["mat"]
    return {
        "muc": level["muc"],
        "khoang_cach_m": level["kc"],
        "bat_dau": level.get("start", ""),
        "ket_thuc": level.get("end", ""),
        "thoi_gian_s": "" if seconds is None else seconds,
        "goi_gui": sent,
        "goi_nhan": counts["nhan"],
        "goi_mat": counts["mat"],
        "goi_trung": counts["trung"],
        "loss_pct": round(100 * counts["mat"] / sent, 2) if sent else "",
        "ghi_chu": level["note"],
    }


def main():
    """Đọc .log + .txt -> ghi CSV, in bảng tóm tắt để chụp/đối chiếu ảnh log ngay tại lab."""
    ap = argparse.ArgumentParser(description="#81: tỉ lệ mất gói ESP-NOW từ log Serial Node B")
    ap.add_argument("log", type=Path, help="file .log từ pio device monitor -f time -f log2file")
    ap.add_argument("--output", type=Path, default=Path("Report/data/espnow_loss.csv"))
    args = ap.parse_args()

    if not args.log.exists():
        sys.exit(f"Không thấy {args.log}")
    stats = read_stats(args.log)
    levels = read_levels(args.log.with_suffix(".txt"))
    print(f"Đọc {len(stats)} dòng thống kê Node B trong {args.log.name}")

    rows = []
    for lv in levels:
        if lv["kind"] == "so":
            rows.append(make_row(lv, lv["counts"], None))
            continue
        counts, seconds = delta_in_window(stats, lv)
        if seconds < 480:
            print(f"[!] Mức {lv['muc']}: chỉ đo được {seconds} s (< 8 phút).", file=sys.stderr)
        rows.append(make_row(lv, counts, seconds))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)

    print(f"{'muc':<10}{'m':>6}{'gui':>7}{'nhan':>7}{'mat':>6}{'trung':>7}{'loss%':>8}")
    for r in rows:
        print(f"{r['muc']:<10}{r['khoang_cach_m']:>6}{r['goi_gui']:>7}{r['goi_nhan']:>7}"
              f"{r['goi_mat']:>6}{r['goi_trung']:>7}{r['loss_pct']:>8}")
    print(f"Đã ghi {args.output}")


if __name__ == "__main__":
    main()
