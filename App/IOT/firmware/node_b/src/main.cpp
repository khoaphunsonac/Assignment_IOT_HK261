// Node B (#42): nhận ESP-NOW từ Node A, đẩy lên MQTT local, nhận lệnh, điều khiển quạt/đèn.
// Thay fake_node_b.py: tắt fake, cắm Node B thật, Gateway/CoreIOT/UI không sửa gì (CONTRACT 1).
//
// 3 task FreeRTOS:
//   task_espnow  (ưu tiên 3) : gói ESP-NOW -> seq/nhiệt TB -> control -> xin gửi telemetry
//   task_net     (ưu tiên 2) : WiFi watchdog, MQTT (lệnh, ngưỡng, telemetry). Chỉ task này
//                              được gọi PubSubClient (net.h).
//   task_control (ưu tiên 2) : 200 ms/lần: Node A timeout, phòng trống, hết giờ manual.
// Vì sao task_espnow ưu tiên cao nhất: callback ESP-NOW đẩy vào queue 20 phần tử; task
// xử lý chậm thì queue đầy và mất gói (đếm ở qfull). Việc của nó lại rất ngắn.
//
// task_web (#59, ưu tiên 1): webserver cổng 80, xem web.h.
// task_lcd (#60, ưu tiên 1): LCD 16x2, xem lcd.h.
// task_ota (#58, ưu tiên 1): OTA qua room1/ota, xem ota.h.
// W4: chế độ offline (control_tick, CONTRACT 13) + Task Watchdog (esp_task_wdt) cho
// task_net, task_espnow, task_control.
#include <Arduino.h>
#include <esp_system.h>    // esp_reset_reason
#include <esp_task_wdt.h>  // Task Watchdog (TWDT), ESP-IDF v4.4

#include "config_store.h"
#include "control_ext.h"
#include "espnow_rx.h"
#include "lcd.h"
#include "net.h"
#include "ota.h"
#include "version.h"
#include "web.h"

#define CONTROL_PERIOD_MS 200

// ===== W4: Task Watchdog =====
// TWDT là bộ đếm phần cứng: task đã "đăng ký" (esp_task_wdt_add) phải gọi esp_task_wdt_reset()
// ít nhất 1 lần mỗi WDT_TIMEOUT_S giây. Quá hạn -> in tên task bị treo, rồi khởi động lại
// chip (panic = true). Board treo (vd task_net kẹt) tự sống lại thay vì đứng im tới khi
// có người bấm RST.
//
// Vì sao 30 s (core Arduino mặc định 5 s): task_net có lúc chặn lâu hợp lệ:
// s_mqtt.connect() chờ CONNACK tối đa 15 s (MQTT_SOCKET_TIMEOUT của PubSubClient) + WiFiClient
// connect ~3 s. 5 s sẽ reset oan mỗi lần broker tắt. 30 s > 18 s, vẫn đủ nhanh.
//
// Task KHÔNG đăng ký (cố ý):
//   task_ota : tải firmware HTTP có lúc chậm, đã có timeout + rollback riêng (#58).
//   task_web, task_lcd: ưu tiên 1, treo thì không ảnh hưởng điều khiển; thêm vào chỉ tăng
//                       rủi ro reset oan.
// Nguồn: ESP-IDF v4.4 API reference "Watchdogs" (Task Watchdog Timer); task_wdt.c v4.4.7:
// esp_task_wdt_init gọi lần 2 thì chỉ đổi timeout/panic (core Arduino đã init sẵn 5 s).
#define WDT_TIMEOUT_S 30

// Tên lý do khởi động lại (esp_reset_reason). In lúc boot để biết lần trước là do
// watchdog, do panic (lỗi code) hay do cắm điện / bấm RST.
static const char *reset_reason_str(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "POWERON (cam dien)";
    case ESP_RST_EXT:      return "EXT (chan reset ngoai)";
    case ESP_RST_SW:       return "SW (esp_restart, vd sau OTA)";
    case ESP_RST_PANIC:    return "PANIC (loi code / abort)";
    case ESP_RST_INT_WDT:  return "INT_WDT (ngat bi khoa qua lau)";
    case ESP_RST_TASK_WDT: return "TASK_WDT (task bi treo)";
    case ESP_RST_WDT:      return "WDT (watchdog khac)";
    case ESP_RST_BROWNOUT: return "BROWNOUT (sut ap)";
    default:               return "KHAC";
  }
}

// task_control: áp luật CONTRACT 13 theo thời gian (không cần lệnh nào tới).
void task_control(void *pvParameters) {
  (void)pvParameters;
  esp_task_wdt_add(NULL);  // W4: NULL = task đang chạy (task_control)
  while (1) {
    esp_task_wdt_reset();  // "tui còn sống", mỗi 200 ms
#ifdef WDT_DEMO
    // Chỉ để quay video minh chứng watchdog: sau 60 s giả treo (chờ mãi, KHÔNG busy-loop:
    // busy-loop ở ưu tiên 2 sẽ làm IDLE0 đói và báo lỗi khác). 30 s sau TWDT khởi động lại,
    // boot in "reset_reason=TASK_WDT". Build: thêm -DWDT_DEMO vào build_flags. KHÔNG nộp bản này.
    if (millis() > 60000) {
      Serial.println("[WDT] DEMO: task_control gia treo");
      vTaskDelay(portMAX_DELAY);
    }
#endif
    Thresholds th = config_store_get();
    // W4: link_ok = broker đang nối VÀ Gateway báo online (CONTRACT 13: mất 1 trong 2 > 30 s
    // là offline). Chỉ đọc 2 biến volatile, không đụng PubSubClient.
    bool link_ok = net_mqtt_connected() && net_gateway_online();
    bool changed = control_tick(&th, link_ok);
    if (changed) {
      net_request_telemetry();
      uint8_t f;
      bool l;
      LMode m;
      control_get_lstate(&f, &l, &m);
      Serial.printf("[CTRL] fan=%u light=%d mode=%s node_a_online=%d\n", f, l, lmode_str(m), control_get_node_a().online);
    }
    vTaskDelay(CONTROL_PERIOD_MS);
  }
}

// Thứ tự khởi động:
//   1. Serial + chờ USB CDC (2 s, như Node A).
//   2. config_store_init: có ngưỡng (NVS hoặc mặc định) TRƯỚC khi luật chạy.
//   3. control_init: mutex + quạt/đèn tắt hết.
//   4. net_init: WiFi STA (ESP-NOW cần radio ở STA, và PAIR_RESP cần channel của hotspot).
//   5. espnow_rx_init: sau WiFi.
//   6. Tạo 3 task. Stack 4096: bài học LAB3 14/11 (2048 tràn stack, board reset liên tục);
//      task_net lớn hơn vì có bộ đệm JSON 512 byte + ArduinoJson trên stack.
void setup() {
  Serial.begin(115200);
  delay(2000);
  Serial.printf("===== NODE B fw %s =====\n", FW_VERSION);
  Serial.printf("[WDT] reset_reason=%s\n", reset_reason_str(esp_reset_reason()));
  esp_task_wdt_init(WDT_TIMEOUT_S, true);  // W4: 30 s, panic -> khởi động lại

  config_store_init();
  control_init();
  net_init();
  if (!espnow_rx_init()) {
    Serial.println("[B] FAIL espnow_rx_init");
    return;
  }

  xTaskCreate(task_espnow, "task_espnow", 4096, NULL, 3, NULL);
  xTaskCreate(task_net, "task_net", 8192, NULL, 2, NULL);
  xTaskCreate(task_control, "task_control", 4096, NULL, 2, NULL);
  ota_start();  // #58: task_ota, gọi SAU task_net để xác nhận bản mới qua MQTT
  web_start();  // #59: task_web, tự chờ WiFi rồi mới mở cổng 80
  lcd_start();  // #60: task_lcd, LCD 16x2 I2C 0x21
}

void loop() {}