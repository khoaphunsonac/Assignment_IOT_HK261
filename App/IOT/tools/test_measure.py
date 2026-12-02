"""
test_measure.py - Kiểm thử tự động cho công cụ đo đạc hiệu năng measure.py (Issue #67)
Khớp 100% tài liệu TASKS_W3.md mục 4.
Tác giả: Tuấn (TV2 - Gateway)
"""

import csv
import tempfile
import unittest
from pathlib import Path

from measure import (
    calc_cmd_latencies,
    calc_latency_up,
    find_matching_local_cmd,
    jwt_seconds_left,
    load_env,
    print_stats,
    resolve_jwt,
    save_csv,
)


class TestMeasureTool(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_calc_latency_up(self):
        """Kiểm tra hàm thuần tính độ trễ dữ liệu từ thiết bị lên đích."""
        # 1. Trường hợp bình thường
        self.assertEqual(calc_latency_up(1700000000000, 1700000000045), 45)
        # 2. Trường hợp lệch giờ (seen < device) không bao giờ âm
        self.assertEqual(calc_latency_up(1700000000050, 1700000000000), 0)

    def test_calc_cmd_latencies(self):
        """Kiểm tra hàm thuần phân tách độ trễ lệnh (local vs cloud)."""
        # Tổng 85.5 ms, local từ 100.000 đến 100.012 (12 ms) -> cloud 73.5 ms
        t_total = 85.5
        t_cmd = 100.0
        t_resp = 100.012
        local_ms, cloud_ms = calc_cmd_latencies(t_total, t_cmd, t_resp)
        self.assertEqual(local_ms, 12.0)
        self.assertEqual(cloud_ms, 73.5)

        # Trường hợp không bắt được lệnh local (t_cmd = 0)
        local_ms2, cloud_ms2 = calc_cmd_latencies(50.0, 0, 0)
        self.assertEqual(local_ms2, 0.0)
        self.assertEqual(cloud_ms2, 50.0)

    def test_find_matching_local_cmd(self):
        """Kiểm tra tìm và ghép cặp lệnh local theo method và thời gian sau khi gửi REST."""
        local_cmds = [
            {"time": 100.0, "id": "tb-99", "method": "setFan", "params": 1},
            {"time": 105.1, "id": "tb-100", "method": "otherMethod", "params": 0},
            {"time": 105.3, "id": "tb-101", "method": "setFan", "params": 2},
            {"time": 106.0, "id": "tb-102", "method": "setFan", "params": 1},
        ]
        # Sau mốc 105.0, bản tin setFan đầu tiên là tb-101
        matched = find_matching_local_cmd(local_cmds, 105.0, "setFan")
        self.assertIsNotNone(matched)
        self.assertEqual(matched["id"], "tb-101")
        self.assertEqual(matched["time"], 105.3)

        # Không tìm thấy nếu mốc thời gian quá lớn
        not_found = find_matching_local_cmd(local_cmds, 200.0, "setFan")
        self.assertIsNone(not_found)

        # Không tìm thấy nếu sai method
        no_method = find_matching_local_cmd(local_cmds, 105.0, "setLight")
        self.assertIsNone(no_method)

    def test_save_csv(self):
        """Kiểm tra lưu dữ liệu đo ra file CSV đúng chuẩn."""
        csv_file = Path(self.temp_dir.name) / "test_out.csv"
        header = ["col1", "col2", "col3"]
        rows = [
            [1, 100, 20.5],
            [2, 200, 22.1],
        ]

        save_csv(csv_file, header, rows)
        self.assertTrue(csv_file.exists())

        with open(csv_file, "r", encoding="utf-8") as f:
            reader = list(csv.reader(f))
            self.assertEqual(reader[0], header)
            self.assertEqual(reader[1], ["1", "100", "20.5"])
            self.assertEqual(reader[2], ["2", "200", "22.1"])

    def test_print_stats(self):
        """Kiểm tra tính toán thống kê (không văng lỗi khi danh sách rỗng hoặc có số liệu)."""
        print_stats("test_empty", [])
        print_stats("test_valid", [10.0, 20.0, 30.0], "ms")

    def test_load_env(self):
        """Kiểm tra đọc file .env."""
        env_file = Path(self.temp_dir.name) / ".env"
        env_file.write_text("TEST_KEY=12345\n# Comment\nANOTHER=hello\n", encoding="utf-8")

        import os
        load_env(env_file)
        self.assertEqual(os.environ.get("TEST_KEY"), "12345")
        self.assertEqual(os.environ.get("ANOTHER"), "hello")

    @staticmethod
    def _fake_jwt(exp: float) -> str:
        """JWT giả (chữ ký không hợp lệ), chỉ dùng để thử đọc trường exp."""
        import base64
        import json
        body = base64.urlsafe_b64encode(json.dumps({"exp": int(exp)}).encode()).decode().rstrip("=")
        return f"eyJhbGciOiJIUzUxMiJ9.{body}.sig"

    def test_jwt_seconds_left(self):
        """Đọc thời gian còn lại của JWT; chuỗi hỏng trả None."""
        import time
        left = jwt_seconds_left(self._fake_jwt(time.time() + 600))
        self.assertTrue(590 <= left <= 600)
        self.assertLess(jwt_seconds_left(self._fake_jwt(time.time() - 10)), 0)
        self.assertIsNone(jwt_seconds_left("khong-phai-jwt"))

    def test_resolve_jwt(self):
        """COREIOT_JWT còn hạn thì dùng luôn; hết hạn hoặc chế độ fake thì trả None."""
        import time
        from unittest import mock
        import measure
        good = self._fake_jwt(time.time() + 600)
        with mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "COREIOT_JWT", good), \
             mock.patch.object(measure, "get_coreiot_jwt_token") as login:
            self.assertEqual(resolve_jwt(False), good)
            self.assertIsNone(resolve_jwt(True))
            login.assert_not_called()
        with mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "COREIOT_JWT", self._fake_jwt(time.time() - 10)):
            self.assertIsNone(resolve_jwt(False))
        with mock.patch.object(measure, "COREIOT_NODE_B_ID", ""), \
             mock.patch.object(measure, "COREIOT_JWT", good):
            self.assertIsNone(resolve_jwt(False))

    def _read(self, path):
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def _run_recovery(self, polls, timeout_s=0.5):
        """Chạy run_recovery 1 lần ở chế độ Cloud; polls(call_no) trả ts hoặc None."""
        from unittest import mock
        import measure
        out = Path(self.temp_dir.name) / "recovery.csv"
        calls = {"n": 0}

        def fake_poll(*_):
            calls["n"] += 1
            return polls(calls["n"])

        with mock.patch.object(measure.mqtt, "Client"), \
             mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "resolve_jwt", return_value="jwt"), \
             mock.patch.object(measure, "poll_coreiot_telemetry_ts", side_effect=fake_poll), \
             mock.patch.object(measure, "RECOVERY_TIMEOUT_S", timeout_s, create=True), \
             mock.patch("builtins.input", return_value=""), \
             mock.patch.object(measure.time, "sleep"):
            measure.run_recovery(1, out)
        return self._read(out)

    def test_recovery_closes_connection_after_second_enter(self):
        """Sau Enter lần 2 phải đóng kết nối HTTPS cũ (socket có thể đã chết khi mất mạng),
        trước lần hỏi telemetry đầu tiên, để không cộng thời gian chờ timeout vào số đo."""
        import time
        from unittest import mock
        import measure
        events = []
        fake_api = mock.Mock()
        fake_api.close.side_effect = lambda: events.append("close")

        def fake_input(prompt=""):
            events.append("enter")
            return ""

        def fake_poll(*_):
            events.append("poll")
            return int(time.time() * 1000) + 1

        out = Path(self.temp_dir.name) / "recovery.csv"
        with mock.patch.object(measure, "API", fake_api), \
             mock.patch.object(measure.mqtt, "Client"), \
             mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "resolve_jwt", return_value="jwt"), \
             mock.patch.object(measure, "poll_coreiot_telemetry_ts", side_effect=fake_poll), \
             mock.patch("builtins.input", side_effect=fake_input), \
             mock.patch.object(measure.time, "sleep"):
            measure.run_recovery(1, out)
        self.assertEqual(events[:4], ["enter", "enter", "close", "poll"])

    def test_recovery_ignores_old_telemetry(self):
        """Vừa bật lại, chưa có mạng (poll None): gặp bản tin cũ không được tính là phục hồi."""
        import time
        old = int(time.time() * 1000) - 30000
        rows = self._run_recovery(lambda n: None if n == 1 else old, timeout_s=0.02)
        self.assertEqual(rows[0]["status"], "timeout")
        self.assertEqual(rows[0]["recovery_time_s"], "")

    def test_recovery_new_telemetry(self):
        """Bản tin có ts sau lúc bấm giờ thì tính là đã phục hồi."""
        import time
        rows = self._run_recovery(lambda n: None if n == 1 else int(time.time() * 1000) + 1)
        self.assertEqual(rows[0]["status"], "ok")
        self.assertGreaterEqual(float(rows[0]["recovery_time_s"]), 0)

    def test_latency_cmd_failed_rpc_not_measured(self):
        """RPC lỗi (None) hoặc Node B trả ok=false không được tính là một lần đo."""
        from unittest import mock
        import measure
        out = Path(self.temp_dir.name) / "cmd.csv"
        replies = [(120.0, {"ok": True}), (7000.0, None), (5000.0, {"ok": False, "error": "timeout"})]
        with mock.patch.object(measure.mqtt, "Client"), \
             mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "resolve_jwt", return_value="jwt"), \
             mock.patch.object(measure, "warm_up"), \
             mock.patch.object(measure, "send_coreiot_rpc_twoway", side_effect=replies), \
             mock.patch.object(measure.time, "sleep"):
            measure.run_latency_cmd(3, out)
        rows = self._read(out)
        self.assertEqual([r["status"] for r in rows], ["ok", "error", "error"])
        self.assertEqual([r["total_latency_ms"] for r in rows], ["120.0", "", ""])

    def _poll(self, body):
        import json
        from unittest import mock
        import measure
        with mock.patch.object(measure.API, "request", return_value=(200, json.dumps(body).encode())) as rq:
            ts = measure.poll_coreiot_telemetry_ts("h", "jwt", "node-b")
        return ts, rq.call_args[0][2]

    def test_poll_ignores_null_value(self):
        """Key không có dữ liệu: CoreIOT trả value null kèm ts = giờ server, không phải bản tin mới."""
        ts, url = self._poll({"temperature": [{"ts": 1796095752368, "value": None}],
                              "fan_level": [{"ts": 1796095751314, "value": "0"}]})
        self.assertEqual(ts, 1796095751314)
        self.assertTrue(url.endswith("keys=fan_level"))  # temperature là key của Node A

    def test_poll_only_null_value(self):
        """Không có key nào có dữ liệu thật thì trả None."""
        self.assertIsNone(self._poll({"fan_level": [{"ts": 1796095756236, "value": None}]})[0])

    def test_poll_expired_jwt_stops(self):
        """JWT hết hạn (401) phải dừng hẳn, không được thành timeout giả."""
        from unittest import mock
        import measure
        with mock.patch.object(measure.API, "request", return_value=(401, b"{}")):
            with self.assertRaises(SystemExit):
                measure.poll_coreiot_telemetry_ts("h", "jwt", "node-b")
            with self.assertRaises(SystemExit):
                measure.send_coreiot_rpc_twoway("h", "jwt", "node-b", "setFan", 1)

    def _fake_https(self, fail_on=()):
        """HTTPSConnection giả: đếm số lần mở kết nối, request thứ k trong fail_on thì lỗi."""
        from unittest import mock
        import measure
        log = {"open": 0, "req": []}

        class Conn:
            def __init__(self, host, timeout=None):
                log["open"] += 1
                self.sock = mock.Mock()

            def request(self, method, path, body=None, headers=None):
                log["req"].append((method, path))
                if len(log["req"]) in fail_on:
                    raise ConnectionResetError("dut")

            def getresponse(self):
                return mock.Mock(status=200, read=lambda: b'{"ok": true}', will_close=False)

            def close(self):
                self.sock = None

        return log, mock.patch.object(measure.http.client, "HTTPSConnection", Conn)

    def test_api_keeps_one_connection(self):
        """Nhiều request (GET và POST) chỉ mở một kết nối."""
        import measure
        log, patch = self._fake_https()
        with patch:
            api = measure.CoreIotApi()
            for _ in range(3):
                api.request("h", "GET", "/a", "jwt")
            api.request("h", "POST", "/b", "jwt", b"{}")
        self.assertEqual(log["open"], 1)
        self.assertEqual(len(log["req"]), 4)

    def test_api_reopens_after_error(self):
        """Lỗi kết nối: lần đó báo lỗi, lần sau mở kết nối mới."""
        import measure
        log, patch = self._fake_https(fail_on=(2,))
        with patch:
            api = measure.CoreIotApi()
            api.request("h", "GET", "/a", "jwt")
            with self.assertRaises(OSError):
                api.request("h", "GET", "/a", "jwt")
            self.assertEqual(api.request("h", "GET", "/a", "jwt")[0], 200)
        self.assertEqual(log["open"], 2)

    def test_rpc_not_resent_on_error(self):
        """RPC lỗi không được tự gửi lại: quạt sẽ nhận lệnh hai lần."""
        from unittest import mock
        import measure
        log, patch = self._fake_https(fail_on=(1,))
        with patch, mock.patch.object(measure, "API", measure.CoreIotApi()):
            _, resp = measure.send_coreiot_rpc_twoway("h", "jwt", "node-b", "setFan", 1)
        self.assertIsNone(resp)
        self.assertEqual(len(log["req"]), 1)

    def test_latency_cmd_warms_up_before_timing(self):
        """Có 1 request làm nóng trước lệnh đầu tiên."""
        from unittest import mock
        import measure
        log, patch = self._fake_https()
        out = Path(self.temp_dir.name) / "cmd.csv"
        with patch, mock.patch.object(measure, "API", measure.CoreIotApi()), \
             mock.patch.object(measure.mqtt, "Client"), \
             mock.patch.object(measure, "COREIOT_NODE_B_ID", "node-b"), \
             mock.patch.object(measure, "resolve_jwt", return_value="jwt"), \
             mock.patch.object(measure.time, "sleep"):
            measure.run_latency_cmd(2, out)
        self.assertEqual([m for m, _ in log["req"]], ["GET", "POST", "POST"])
        self.assertEqual(log["open"], 1)

    def test_summary_shows_failed_runs(self):
        """Bảng tổng hợp ghi 1/2 khi có lần đo không đạt, không lặng lẽ bỏ."""
        from unittest import mock
        import summarize_measure
        save_csv(Path(self.temp_dir.name) / "recovery_bridge.csv",
                 ["iteration", "recovery_time_s", "timestamp", "status"],
                 [[1, 12.5, "t", "ok"], [2, "", "t", "timeout"]])
        with mock.patch.object(summarize_measure, "DATA", Path(self.temp_dir.name)):
            row = summarize_measure.summarize(
                "x", ["recovery_bridge.csv"], ["recovery_time_s"], "stats", "< 60", False)
        self.assertEqual(row, ["x", "1/2", "12.5", "12.5 / 12.5", "< 60"])


if __name__ == "__main__":
    unittest.main()
