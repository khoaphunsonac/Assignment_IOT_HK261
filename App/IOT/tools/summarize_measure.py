"""Gom CSV do dac trong Report/data/ thanh bang "Tong hop ket qua do dac" (chuong 4, #83).

Chay:
    python App/IOT/tools/summarize_measure.py          # dung CSV that
    python App/IOT/tools/summarize_measure.py --fake   # thu voi *_fake.csv (khong dua vao bao cao)

Ket qua ghi vao Report/chapters/parts/ch4_tong_hop.tex (04-do-dac.tex \\input file nay).
File CSV nao chua co thi dong do giu \\todo{...}. Chi dung thu vien chuan.

Thoi gian phuc hoi: chay measure.py recovery 2 lan, moi loai mot file:
    python App/IOT/tools/measure.py recovery --n 5 --output Report/data/recovery_hotspot.csv
    python App/IOT/tools/measure.py recovery --n 5 --output Report/data/recovery_bridge.csv
Neu chi co recovery.csv thi dong "tat hotspot" dung file do.
"""
import argparse
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "Report" / "data"
OUT = ROOT / "Report" / "chapters" / "parts" / "ch4_tong_hop.tex"

# (ten chi so, file CSV, cac ten cot co the co, cach tinh, muc tieu)
# cach tinh: "stats" = so lan / TB / min-max; "rate" = ti le % gia tri dung (1/true/ok)
# Muc tieu: Minh chot 30/11 (muc 1.3 bao cao). Do khong dat cung KHONG sua so nay.
METRICS = [
    ("Độ trễ Node B -> dashboard (ms)", ["latency_up.csv"], ["latency_ms"], "stats", "< 2000"),
    ("Độ trễ lệnh dashboard -> quạt đổi (ms)", ["latency_cmd.csv"], ["total_latency_ms"], "stats", "< 3000"),
    ("Phục hồi khi tắt hotspot (s)", ["recovery_hotspot.csv", "recovery.csv"], ["recovery_time_s"], "stats", "< 60"),
    ("Phục hồi khi tắt bridge (s)", ["recovery_bridge.csv"], ["recovery_time_s"], "stats", "< 60"),
    ("Tỉ lệ mất gói ESP-NOW (\\%)", ["espnow_loss.csv"], ["loss_pct", "loss_percent", "loss"], "stats", "< 1"),
    ("Độ chính xác TinyML (\\%)", ["tinyml.csv"], ["accuracy_pct", "accuracy"], "stats", ">= 90"),
    ("Thời gian suy luận TinyML (ms)", ["tinyml.csv"], ["inference_ms", "infer_ms"], "stats", "< 10"),
    ("Thời gian 1 lần OTA (s)", ["ota.csv"], ["duration_s", "ota_time_s", "time_s"], "stats", "< 120"),
    ("Tỉ lệ OTA thành công (\\%)", ["ota.csv"], ["success", "ok", "result"], "rate", "100 (5/5)"),
]

TRUE_WORDS = {"1", "true", "ok", "success", "updated", "yes"}


def fmt(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 100 else f"{x:.2f}".rstrip("0").rstrip(".")


def read_column(path: Path, candidates):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
        key = next((cols[c] for c in candidates if c in cols), None)
        if key is None:
            return None, list(cols)
        return [(row.get(key) or "").strip() for row in reader], None


def summarize(name, files, candidates, kind, target, fake):
    todo = "\\todo{...}"
    tgt = target if target else "\\todo{mục 13}"
    for fn in files:
        if fake:
            fn = fn.replace(".csv", "_fake.csv")
        path = DATA / fn
        if not path.exists():
            continue
        values, cols = read_column(path, candidates)
        if values is None:
            print(f"[!] {fn}: khong thay cot {candidates}, co: {cols}", file=sys.stderr)
            return [name, todo, todo, todo, tgt]
        total = len(values)  # ke ca lan do loi (o trong)
        values = [v for v in values if v]
        if not values:
            print(f"[!] {fn}: khong co lan do nao thanh cong", file=sys.stderr)
            return [name, f"0/{total}", todo, todo, tgt]
        if kind == "rate":
            ok = sum(v.lower() in TRUE_WORDS for v in values)
            print(f"[ok] {fn}: {ok}/{len(values)} thanh cong")
            return [name, str(len(values)), fmt(100 * ok / len(values)), f"{ok}/{len(values)}", tgt]
        nums = [float(v) for v in values]
        print(f"[ok] {fn}: n={len(nums)} tb={statistics.mean(nums):.3f} min={min(nums)} max={max(nums)}")
        # tinyml.csv de trong o la binh thuong; chi cac phep do co lan loi moi ghi x/y
        count = str(len(nums))
        if len(nums) < total and fn.startswith(("recovery", "latency_cmd")):
            count = f"{len(nums)}/{total}"
        return [name, count, fmt(statistics.mean(nums)), f"{fmt(min(nums))} / {fmt(max(nums))}", tgt]
    print(f"[-] chua co {files}", file=sys.stderr)
    return [name, todo, todo, todo, tgt]


def build(rows, fake):
    lines = [
        "% Sinh tu dong boi App/IOT/tools/summarize_measure.py (#83), dung sua tay: chay lai script.",
        "% Nguon: Report/data/*.csv" + (" (FAKE, khong dua vao bao cao)" if fake else ""),
        "\\begin{table}[H]\\centering\\caption{Tổng hợp kết quả đo đạc}",
        "\\begin{tabularx}{\\linewidth}{|c|X|c|c|c|c|}",
        "\\hline STT & Chỉ số đo & Số lần & TB & Min / Max & Mục tiêu \\\\ \\hline",
    ]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i} & " + " & ".join(r) + " \\\\ \\hline")
    lines += ["\\end{tabularx}", "\\end{table}", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake", action="store_true", help="doc *_fake.csv de thu")
    ap.add_argument("--stdout", action="store_true", help="in ra man hinh, khong ghi file")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mac dinh cp1252
    rows = [summarize(*m, fake=args.fake) for m in METRICS]
    tex = build(rows, args.fake)
    if args.stdout:
        print(tex)
    else:
        OUT.write_text(tex, encoding="utf-8")
        print(f"Da ghi {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
