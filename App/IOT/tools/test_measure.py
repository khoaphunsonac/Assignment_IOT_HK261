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


if __name__ == "__main__":
    unittest.main()
