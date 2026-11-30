"""
test_ai_ml.py - Kiểm thử tự động cho module AI Isolation Forest trên Gateway (Issue #66 - Tiêu chí T09)
Khớp 100% CONTRACT mục 10 và TASKS_W3 mục 4.
Tác giả: Tuấn (TV2 - Gateway)
"""

import time
import unittest
from pathlib import Path

from ai_ml import check_anomaly_ml, load_model, reset_anomaly_state


class TestGatewayAIML(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Đảm bảo mô hình được nạp sẵn
        cls.model = load_model()
        if cls.model is None:
            import sys
            sys.path.append(str(Path(__file__).resolve().parent.parent / "ai" / "train"))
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
        """Mẫu dữ liệu phòng bình thường (29.3 độ C, 45% ẩm, 1100 ADC lúc 10h sáng) -> không bắn sự kiện (None)."""
        normal_sample = {
            "ts": 1795058815430,  # Khoảng 10h sáng
            "temperature": 29.3,
            "humidity": 45.9,
            "light": 1119,
        }
        event = check_anomaly_ml(normal_sample, model=self.model)
        self.assertIsNone(event)

    def test_normal_sample_at_15h_afternoon_returns_none(self):
        """Kiểm tra mẫu phòng bình thường vào buổi chiều 15h vẫn ra None (không bị lỗi ngoài giờ lab - review MinhSit)."""
        # Mẫu baseline lúc 14:59:30
        check_anomaly_ml({
            "ts": 1795075170000,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }, model=self.model)

        # Mẫu lúc 15:00:00 (nhiệt độ/ẩm ổn định, dT=0, dH=0)
        sample_15h = {
            "ts": 1795075200000,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }
        event = check_anomaly_ml(sample_15h, model=self.model)
        self.assertIsNone(event, "Mẫu phòng bình thường lúc 15h chiều phải trả về None!")

    def test_abnormal_sample_triggers_event(self):
        """Mẫu thay đổi đột ngột (tăng vọt lên 48 độ C, giảm ẩm còn 10%) -> bắn sự kiện anomaly_ml."""
        # Baseline lúc t0
        t0 = 1764014370000
        check_anomaly_ml({
            "ts": t0,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }, model=self.model)

        # Sau 30s: nhiệt độ nhảy vọt lên 48 độ C
        abnormal_sample = {
            "ts": t0 + 30000,
            "temperature": 48.0,
            "humidity": 10.0,
            "light": 3500,
        }
        event = check_anomaly_ml(abnormal_sample, model=self.model)

        self.assertIsNotNone(event)
        self.assertEqual(event["type"], "anomaly_ml")
        self.assertEqual(event["level"], "warning")
        self.assertEqual(event["ts"], t0 + 30000)
        self.assertIn("Nhiệt độ: 48.0°C", event["msg"])
        self.assertIn("ADC", event["msg"])

    def test_report_once_until_recovered(self):
        """Chỉ bắn sự kiện 1 lần khi bắt đầu bất thường, không bắn liên tục mỗi 2s, khi hết thì cho báo lại."""
        t0 = 1764014370000
        baseline_sample = {
            "ts": t0,
            "temperature": 29.0,
            "humidity": 45.0,
            "light": 1000,
        }
        abnormal_sample1 = {
            "ts": t0 + 30000,
            "temperature": 50.0,
            "humidity": 10.0,
            "light": 4000,
        }
        abnormal_sample2 = {
            "ts": t0 + 32000,
            "temperature": 50.2,
            "humidity": 10.1,
            "light": 4010,
        }
        normal_recovery_sample = {
            "ts": t0 + 62000,
            "temperature": 50.2,
            "humidity": 10.1,
            "light": 4010,
            "dT": 0.0,
            "dH": 0.0,
            "dlight": 0.0,
        }
        new_abnormal_sample = {
            "ts": t0 + 92000,
            "temperature": 25.0,
            "humidity": 90.0,
            "light": 100,
            "dT": -25.0,
            "dH": +70.0,
            "dlight": -3900.0,
        }

        # Baseline
        check_anomaly_ml(baseline_sample, model=self.model)

        # Lần 1: Bắt đầu bất thường -> Phải bắn sự kiện
        event1 = check_anomaly_ml(abnormal_sample1, model=self.model)
        self.assertIsNotNone(event1)

        # Lần 2: Vẫn tiếp tục bất thường -> Không bắn lặp lại (trả về None)
        event2 = check_anomaly_ml(abnormal_sample2, model=self.model)
        self.assertIsNone(event2)

        # Lần 3: Trở về ổn định -> Trả về None và reset cờ trạng thái
        event3 = check_anomaly_ml(normal_recovery_sample, model=self.model)
        self.assertIsNone(event3)

        # Lần 4: Lại xảy ra đợt biến đổi bất thường mới -> Bắn sự kiện mới
        event4 = check_anomaly_ml(new_abnormal_sample, model=self.model)
        self.assertIsNotNone(event4)


if __name__ == "__main__":
    unittest.main()
