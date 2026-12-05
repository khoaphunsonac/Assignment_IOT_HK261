"""
test_ai_events.py - Unit test cho 3 luật sự kiện AI trên Gateway (#62 - T09).
Chạy: python App/IOT/gateway/test_ai_events.py
"""

import unittest

from ai_events import RuleEngine


class TestRuleEngine(unittest.TestCase):
    # --- 1. waste_energy ---
    def test_waste_energy_triggers_once_and_resets(self):
        eng = RuleEngine(waste_timeout_s=120.0, start_s=0.0)
        sample_waste = {
            "ts": 1000,
            "presence": False,
            "fan_level": 1,
            "light_on": False,
        }

        # Bắt đầu t=0 -> chưa bắn
        self.assertEqual(eng.process_telemetry(sample_waste, now_s=0.0), [])
        # t=119s -> chưa đủ 120s
        self.assertEqual(eng.process_telemetry(sample_waste, now_s=119.0), [])

        # t=120s -> bắn đúng 1 lần
        evs = eng.process_telemetry(sample_waste, now_s=120.0)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["type"], "waste_energy")
        self.assertEqual(evs[0]["level"], "warning")

        # t=122s vẫn lãng phí -> không bắn lặp
        self.assertEqual(eng.process_telemetry(sample_waste, now_s=122.0), [])

        # Hết điều kiện (có người lại) -> reset
        sample_ok = {"ts": 2000, "presence": True, "fan_level": 1, "light_on": False}
        self.assertEqual(eng.process_telemetry(sample_ok, now_s=130.0), [])

        # Lặp lại đợt mới -> cho phép bắn lại
        self.assertEqual(eng.process_telemetry(sample_waste, now_s=200.0), [])
        evs2 = eng.process_telemetry(sample_waste, now_s=320.0)
        self.assertEqual(len(evs2), 1)
        self.assertEqual(evs2[0]["type"], "waste_energy")

    def test_waste_energy_not_triggered_when_occupied_or_off(self):
        eng = RuleEngine(waste_timeout_s=10.0, start_s=0.0)
        # Có người và quạt bật -> không lãng phí
        s1 = {"presence": True, "fan_level": 2, "light_on": True}
        self.assertEqual(eng.process_telemetry(s1, now_s=0.0), [])
        self.assertEqual(eng.process_telemetry(s1, now_s=60.0), [])

        # Phòng trống nhưng thiết bị đều tắt -> không lãng phí
        s2 = {"presence": False, "fan_level": 0, "light_on": False}
        self.assertEqual(eng.process_telemetry(s2, now_s=70.0), [])
        self.assertEqual(eng.process_telemetry(s2, now_s=200.0), [])

    # --- 2. sensor_stuck ---
    def test_sensor_stuck_triggers_once_and_resets(self):
        eng = RuleEngine(stuck_count=3, start_s=0.0)
        s = {"temperature": 30.0, "humidity": 60.0, "light": 1000}

        # Mẫu 1, 2: chưa đủ 3
        self.assertEqual(eng.process_telemetry({**s, "seq": 1}, now_s=2.0), [])
        self.assertEqual(eng.process_telemetry({**s, "seq": 2}, now_s=4.0), [])

        # Mẫu trùng seq=2 -> bỏ qua, chưa đủ 3
        self.assertEqual(eng.process_telemetry({**s, "seq": 2}, now_s=5.0), [])

        # Mẫu 3 (seq=3) -> cả DHT20 (temp+hum) và light đều đủ 3 lần trùng -> 2 sự kiện
        evs = eng.process_telemetry({**s, "seq": 3}, now_s=6.0)
        self.assertEqual(len(evs), 2)
        self.assertTrue(all(e["type"] == "sensor_stuck" for e in evs))

        # Mẫu 4 vẫn giống -> không báo lặp
        self.assertEqual(eng.process_telemetry({**s, "seq": 4}, now_s=8.0), [])

        # Nhiệt độ đổi -> reset riêng DHT20, kẹt lại 3 lần mới báo lại
        self.assertEqual(
            eng.process_telemetry({**s, "temperature": 30.5, "seq": 5}, now_s=10.0), []
        )
        self.assertEqual(
            eng.process_telemetry({**s, "temperature": 30.5, "seq": 6}, now_s=12.0), []
        )
        evs2 = eng.process_telemetry({**s, "temperature": 30.5, "seq": 7}, now_s=14.0)
        self.assertEqual(len(evs2), 1)
        self.assertIn("DHT20", evs2[0]["msg"])

    def test_sensor_stuck_temp_same_humidity_changes(self):
        """Nhiệt độ đứng yên nhưng độ ẩm đổi -> không báo sensor_stuck."""
        eng = RuleEngine(stuck_count=3, start_s=0.0)
        for i in range(10):
            s = {
                "seq": i,
                "temperature": 29.5,
                "humidity": 60.0 + i * 0.2,
                "light": 1000 + i * 5,
            }
            self.assertEqual(eng.process_telemetry(s, now_s=float(i * 2)), [])

    def test_sensor_stuck_not_triggered_when_changing(self):
        eng = RuleEngine(stuck_count=3, start_s=0.0)
        for i in range(10):
            s = {
                "seq": i,
                "temperature": 28.0 + i * 0.1,
                "humidity": 50.0 + i,
                "light": 1000 + i * 10,
            }
            self.assertEqual(eng.process_telemetry(s, now_s=float(i * 2)), [])

    # --- 3. node_offline ---
    def test_node_a_offline_triggers_once_and_resets(self):
        eng = RuleEngine(start_s=0.0)
        self.assertEqual(eng.process_telemetry({"node_a_online": True}, now_s=2.0), [])

        evs = eng.process_telemetry({"node_a_online": False}, now_s=4.0)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["type"], "node_offline")

        # Vẫn offline -> không báo lại
        self.assertEqual(eng.process_telemetry({"node_a_online": False}, now_s=9.0), [])

        # Online lại rồi offline lần nữa -> báo lại
        self.assertEqual(eng.process_telemetry({"node_a_online": True}, now_s=14.0), [])
        evs2 = eng.process_telemetry({"node_a_online": False}, now_s=16.0)
        self.assertEqual(len(evs2), 1)

    def test_telemetry_timeout_triggers_once_and_resets(self):
        eng = RuleEngine(offline_timeout_s=30.0, start_s=0.0)
        self.assertEqual(eng.check_timeout(now_s=29.0), [])

        evs = eng.check_timeout(now_s=30.0)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["type"], "node_offline")

        # Quá tiếp 35s -> không báo lặp
        self.assertEqual(eng.check_timeout(now_s=35.0), [])

        # Có telemetry lại ở t=40s -> reset timeout
        self.assertEqual(eng.process_telemetry({"node_a_online": True}, now_s=40.0), [])
        self.assertEqual(eng.check_timeout(now_s=69.0), [])
        evs2 = eng.check_timeout(now_s=70.0)
        self.assertEqual(len(evs2), 1)


if __name__ == "__main__":
    unittest.main()