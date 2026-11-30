"""
test_ai_ml.py - Kiểm thử tự động cho module AI Isolation Forest trên Gateway (Issue #66 - Tiêu chí T09)
Khớp 100% CONTRACT mục 10 và TASKS_W3 mục 4, đã cập nhật theo review MinhSit:
  - Đặc trưng vi sai [dT, dH, dlight]
  - Bắt buộc 5 mẫu bất thường liên tiếp mới kích hoạt sự kiện (chống nhiễu)
Tác giả: Tuấn (TV2 - Gateway)
"""

import time
import unittest
from pathlib import Path

from ai_ml import CONSECUTIVE_ANOMALY_THRESHOLD, check_anomaly_ml, load_model, reset_anomaly_state


class TestGatewayAIML(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Đảm bảo mô hình được nạp sẵn
        cls.model = load_model()
        if cls.model is None:
            from train_iforest import train
            cls.model = train()

    def setUp(self):
        reset_anomaly_state()

    def test_missing_sensor_keys_returns_none(self):
        """Khi Node A mất kết nối (thiếu key nhiệt độ, độ ẩm hoặc ánh sáng) -> trả về None."""
        # 1. Thiếu temperature
        res1 = check_anomaly_ml({"humidity": 50.0, "light": 1000, "ts": 1700000000000}, model=self.model)
        self.assertIsNone(res1)

        # 2. Thiếu humidity
        res2 = check_anomaly_ml({"temperature": 29.0, "light": 1000, "ts": 1700000000000}, model=self.model)
        self.assertIsNone(res2)

        # 3. Thiếu light
        res3 = check_anomaly_ml({"temperature": 29.0, "humidity": 50.0, "ts": 1700000000000}, model=self.model)
        self.assertIsNone(res3)

        # 4. Khi Node A offline (chỉ có key actuator của Node B)
        res_offline = check_anomaly_ml({"node_a_online": False, "fan_level": 1, "light_on": True}, model=self.model)
        self.assertIsNone(res_offline)

    def test_normal_classroom_sample_returns_none(self):
        """Mẫu dữ liệu phòng bình thường ổn định -> không bắn sự kiện (None)."""
        normal_sample = {
            "ts": 1795058815430,
            "temperature": 29.3,
            "humidity": 45.9,
            "light": 1119,
        }
        event = check_anomaly_ml(normal_sample, model=self.model)
        self.assertIsNone(event)

    def test_normal_sample_at_15h_afternoon_returns_none(self):
        """Kiểm tra mẫu phòng bình thường vào buổi chiều 15h vẫn ra None (không bị lỗi ngoài giờ lab)."""
        sample_15h = {
            "ts": 1795075200000,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }
        event = check_anomaly_ml(sample_15h, model=self.model)
        self.assertIsNone(event, "Mẫu phòng bình thường lúc 15h chiều phải trả về None!")

    def test_require_five_consecutive_anomalies(self):
        """Kiểm tra chỉ bắn sự kiện khi có đúng 5 mẫu bất thường liên tiếp (chống nhiễu)."""
        t0 = 1764014370000
        # Mẫu nền ban đầu
        check_anomaly_ml({
            "ts": t0,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }, model=self.model)

        # Đưa 4 mẫu bất thường đầu tiên -> Chưa đủ 5 mẫu, phải trả về None
        for i in range(1, 5):
            evt = check_anomaly_ml({
                "ts": t0 + 30000 + i * 2000,
                "temperature": 48.0,
                "humidity": 10.0,
                "light": 3500,
                "dT": 15.0,
                "dH": -35.0,
                "dlight": 2500,
            }, model=self.model)
            self.assertIsNone(evt, f"Mẫu bất thường thứ {i}/5 chưa được phép bắn sự kiện!")

        # Mẫu bất thường thứ 5 liên tiếp -> Phải bắn sự kiện!
        evt5 = check_anomaly_ml({
            "ts": t0 + 30000 + 5 * 2000,
            "temperature": 48.0,
            "humidity": 10.0,
            "light": 3500,
            "dT": 15.0,
            "dH": -35.0,
            "dlight": 2500,
        }, model=self.model)
        self.assertIsNotNone(evt5, "Mẫu bất thường thứ 5 liên tiếp phải bắn sự kiện!")
        self.assertEqual(evt5["type"], "anomaly_ml")
        self.assertEqual(evt5["level"], "warning")
        self.assertIn("Nhiệt độ: 48.0°C", evt5["msg"])

    def test_report_once_until_recovered(self):
        """Chỉ bắn sự kiện 1 lần khi bắt đầu bất thường, không bắn lặp lại ở mẫu thứ 6, 7; khi hết thì cho báo lại."""
        t0 = 1764014370000
        # Mẫu nền
        check_anomaly_ml({
            "ts": t0,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }, model=self.model)

        # 4 mẫu bất thường đầu
        for i in range(1, 5):
            check_anomaly_ml({
                "ts": t0 + 30000 + i * 2000,
                "temperature": 50.0,
                "humidity": 10.0,
                "light": 4000,
                "dT": 15.0,
                "dH": -35.0,
                "dlight": 2500,
            }, model=self.model)

        # Mẫu thứ 5: Bắt đầu kích hoạt sự kiện
        evt5 = check_anomaly_ml({
            "ts": t0 + 30000 + 5 * 2000,
            "temperature": 50.0,
            "humidity": 10.0,
            "light": 4000,
            "dT": 15.0,
            "dH": -35.0,
            "dlight": 2500,
        }, model=self.model)
        self.assertIsNotNone(evt5)

        # Mẫu thứ 6: Vẫn bất thường -> Không bắn lặp lại (trả về None)
        evt6 = check_anomaly_ml({
            "ts": t0 + 30000 + 6 * 2000,
            "temperature": 50.0,
            "humidity": 10.0,
            "light": 4000,
            "dT": 15.0,
            "dH": -35.0,
            "dlight": 2500,
        }, model=self.model)
        self.assertIsNone(evt6)

        # Trở về trạng thái ổn định bình thường
        evt_norm = check_anomaly_ml({
            "ts": t0 + 60000,
            "temperature": 50.0,
            "humidity": 10.0,
            "light": 4000,
            "dT": 0.0,
            "dH": 0.0,
            "dlight": 0.0,
        }, model=self.model)
        self.assertIsNone(evt_norm)

        # Đợt bất thường mới: lại cần 5 mẫu liên tiếp
        for i in range(1, 5):
            check_anomaly_ml({
                "ts": t0 + 90000 + i * 2000,
                "temperature": 55.0,
                "humidity": 5.0,
                "light": 4500,
                "dT": 15.0,
                "dH": -35.0,
                "dlight": 2500,
            }, model=self.model)

        evt_new = check_anomaly_ml({
            "ts": t0 + 90000 + 5 * 2000,
            "temperature": 55.0,
            "humidity": 5.0,
            "light": 4500,
            "dT": 15.0,
            "dH": -35.0,
            "dlight": 2500,
        }, model=self.model)
        self.assertIsNotNone(evt_new)


if __name__ == "__main__":
    unittest.main()
