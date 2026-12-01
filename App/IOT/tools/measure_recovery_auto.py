"""
measure_recovery_auto.py - Giữ quy trình giống nhau giữa các lần khi đo phục hồi (Issue #83).
Phần bấm giờ là measure.run_recovery, file này chỉ thay bước "nhấn Enter" bằng thao tác cố định.
Chạy trên Windows, broker đang chạy:
    python App/IOT/tools/measure_recovery_auto.py bridge  --output Report/data/recovery_bridge_moi.csv
    python App/IOT/tools/measure_recovery_auto.py hotspot --output Report/data/recovery_hotspot_moi.csv
- bridge : KHÔNG chạy bridge trước. Script tự bật, tắt (kill) khoảng 20 s rồi bật lại.
- hotspot: bridge đang chạy. Script báo lúc tắt, đếm 20 s từ khi mất Wi-Fi rồi báo lúc bật.
Không ghi đè file đã có. Đặt các Wi-Fi khác về chế độ nối tay trước khi đo hotspot.
"""
import argparse
import builtins
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure as m

ROOT = Path(__file__).resolve().parents[3]
OFF_S, STABLE_S = 20, 30
real_input = builtins.input


def log(text: str):
    print(f"{datetime.now():%H:%M:%S.%f}"[:-3], text, flush=True)


def poll():
    return m.poll_coreiot_telemetry_ts(m.COREIOT_HOST, m.COREIOT_JWT, m.COREIOT_NODE_B_ID)


def age():
    ts = poll()
    return time.time() - ts / 1000 if ts else None


def wifi():
    """(đang nối?, SSID)."""
    out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True,
                         stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace")

    def get(key):
        for line in out.splitlines():
            if line.strip().startswith(key + " "):
                return line.split(":", 1)[1].strip()
        return ""
    return get("State") == "connected", get("SSID")


def wait_stable():
    """Chờ CoreIOT nhận dữ liệu mới liên tục STABLE_S giây."""
    log(f"Chờ ổn định {STABLE_S} s, không chạm gì...")
    begin, since = time.time(), None
    while since is None or time.time() - since < STABLE_S:
        if time.time() - begin > 300:
            raise SystemExit("Quá 5 phút chưa ổn định, dừng đo.")
        a = age()
        since = (since or time.time()) if a is not None and a < 12 else None
        time.sleep(1)


class Bridge:
    def __init__(self):
        self.proc = None
        self.count = 0
        self.log = open(Path(os.environ.get("TEMP", ".")) / "bridge_recovery.log", "ab")

    @staticmethod
    def running() -> int:
        cmd = ("(Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' "
               "-and $_.CommandLine -match 'bridge[.]py' } | Measure-Object).Count")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                             text=True, stdin=subprocess.DEVNULL).stdout.strip()
        if not out.isdigit():
            raise SystemExit("Không đếm được tiến trình bridge.")
        return int(out)

    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, "App/IOT/gateway/bridge.py"], cwd=ROOT, stdin=subprocess.DEVNULL,
            stdout=self.log, stderr=self.log, env=dict(os.environ, PYTHONIOENCODING="utf-8"))

    def stop(self):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True)
        self.proc.wait()

    def prepare(self):
        if self.running():
            raise SystemExit("Đang có bridge chạy, tắt trước rồi chạy lại.")
        self.start()

    def step(self, _prompt=""):
        self.count += 1
        if self.count % 2:
            wait_stable()
            self.stop()
            off = time.time()
            time.sleep(8)
            t1 = poll()
            time.sleep(5)
            t2 = poll()
            if self.running() or t1 is None or t1 != t2:
                raise SystemExit("Sự cố không thật: bridge còn chạy hoặc CoreIOT vẫn nhận dữ liệu.")
            # measure.run_recovery nghỉ thêm 2 s giữa hai lần hỏi Enter
            time.sleep(max(0.0, OFF_S - 2 - (time.time() - off)))
            self.off = off
        else:
            log(f"Bật lại bridge, đã tắt {time.time() - self.off:.1f} s")
            self.start()
        return ""

    def finish(self):
        if self.proc and self.proc.poll() is None:
            self.stop()
        self.log.close()


class Hotspot:
    def __init__(self):
        self.count = 0

    def prepare(self):
        ok, ssid = wifi()
        if not ok:
            raise SystemExit("Laptop chưa nối Wi-Fi.")
        log(f"Wi-Fi: {ssid}")

    def step(self, _prompt=""):
        import msvcrt
        import winsound
        self.count += 1
        if self.count % 2:
            wait_stable()
            winsound.Beep(900, 300)
            log(f"=== LẦN {(self.count + 1) // 2}: TẮT HOTSPOT (không cần Enter)")
            self.lost = None
            while self.lost is None or time.time() - self.lost < OFF_S - 4:
                if wifi()[0]:
                    self.lost = None
                else:
                    self.lost = self.lost or time.time()
                time.sleep(0.3)
        else:
            time.sleep(max(0.0, OFF_S - (time.time() - self.lost)))
            while msvcrt.kbhit():
                msvcrt.getwch()
            winsound.Beep(1400, 500)
            real_input(">>> BẬT HOTSPOT rồi nhấn ENTER NGAY: ")
            log(f"Enter, Wi-Fi đã mất {time.time() - self.lost:.1f} s, "
                f"lúc này {'đã có' if wifi()[0] else 'chưa có'} Wi-Fi")
        return ""

    def finish(self):
        pass


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Đo phục hồi với quy trình cố định")
    ap.add_argument("kind", choices=["bridge", "hotspot"])
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    out = Path(args.output).resolve()
    if out.exists():
        raise SystemExit(f"{out.name} đã có, không ghi đè.")
    if (m.jwt_seconds_left(m.COREIOT_JWT) or 0) < 40 * 60:
        raise SystemExit("COREIOT_JWT còn dưới 40 phút, lấy JWT mới.")
    runner = Bridge() if args.kind == "bridge" else Hotspot()
    try:
        runner.prepare()
        builtins.input = runner.step
        m.run_recovery(args.n, out)
    finally:
        builtins.input = real_input
        runner.finish()


if __name__ == "__main__":
    main()
