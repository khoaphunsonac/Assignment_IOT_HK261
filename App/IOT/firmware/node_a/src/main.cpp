// Node A (#26): đọc cảm biến 2 s/lần, gửi PKT_DATA tới Node B bằng ESP-NOW unicast.
// task_sensor --(sample_queue, 1 phần tử, luôn giữ mẫu MỚI NHẤT)--> task_espnow_tx
// T04: task_sensor chạy TinyML (model #30) cho mỗi mẫu hợp lệ, gửi anomaly/anomaly_score thật.
// W4: Task Watchdog 30 s cho task_sensor. Không gắn task_espnow_tx vì lúc mất hotspot nó quét
// channel, có thể chặn lâu hơn 30 s mà vẫn là hoạt động đúng.
//
// Vì sao 2 task: đọc cảm biến (nhịp 2 s đều) tách khỏi gửi/ghép cặp/quét channel (có thể
// chặn vài giây). Quét hotspot hay chờ Node B thì dòng cảm biến vẫn in đều (lab 13/11, L1).
// Vì sao queue 1 phần tử + xQueueOverwrite: chỉ cần mẫu mới nhất; lúc task gửi đang
// bận (ghép lại) thì mẫu cũ bị ghi đè thay vì dồn hàng rồi gửi số đã cũ.
#include <Arduino.h>
#include "sensors.h"
#include "espnow_link.h"
#include "node_a_logic.h"
#include "tinyml.h"

#include <esp_system.h>    // esp_reset_reason
#include <esp_task_wdt.h>  // Task Watchdog
#define WDT_TIMEOUT_S 30

// ===== W4: Task Watchdog =====
// Gắn watchdog cho task_sensor (nhịp 2 s). Nếu treo quá WDT_TIMEOUT_S (30 s)
// không gọi esp_task_wdt_reset(), board tự reset và in reset_reason khi boot lại.
static const char *reset_reason_str(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:   return "POWERON";
    case ESP_RST_EXT:       return "EXT";
    case ESP_RST_SW:        return "SW";
    case ESP_RST_PANIC:     return "PANIC";
    case ESP_RST_INT_WDT:   return "INT_WDT";
    case ESP_RST_TASK_WDT:  return "TASK_WDT";
    case ESP_RST_WDT:       return "WDT";
    case ESP_RST_DEEPSLEEP: return "DEEPSLEEP";
    case ESP_RST_BROWNOUT:  return "BROWNOUT";
    case ESP_RST_SDIO:      return "SDIO";
    default:                return "UNKNOWN";
  }
}

#define LED_PIN GPIO_NUM_48
#define SENSOR_PERIOD_MS 2000
#define PAIR_TIMEOUT_MS 1000
#define PAIR_TRIES_BEFORE_SCAN 5  // ghép cặp hụt 5 lần liền -> quét lại channel
#define ML_STATS_EVERY 5          // T04: 5 mẫu (~10 s) in 1 dòng thống kê thời gian suy luận

QueueHandle_t sample_queue;

// task_sensor: mỗi 2 s đọc 1 mẫu, chạy TinyML, in log, đẩy vào queue.
// In cả mẫu lỗi (valid: 0) để thấy được lúc DHT20 hỏng; lọc mẫu lỗi là việc của task gửi.
// T04: TinyML chạy Ở ĐÂY (không ở task gửi) vì: mỗi mẫu đo đều có score kể cả lúc chưa
// ghép cặp (log đều 2 s/dòng, dễ chụp minh chứng); Invoke ~0,15 ms nên không làm lệch nhịp.
// Dòng "[A] T: ..." GIỮ NGUYÊN định dạng (serial_to_csv.py bắt đúng dòng này), kết quả
// TinyML in ở dòng "[ML] ..." riêng.
void task_sensor(void *pvParameters) {
  SensorSample s;
  MlTiming timing;
  ml_timing_init(&timing);
  esp_task_wdt_add(NULL);   // đăng ký task_sensor với watchdog
  while (1) {
    esp_task_wdt_reset();   // "còn sống", mỗi vòng 2 s
    sensors_read(&s);
    Serial.printf("[A] T: %.1f H: %.1f light: %u presence: %u valid: %d dht_fail: %u\n",
                  s.temperature, s.humidity, s.light, s.presence, s.valid, s.dht_fail);

    if (s.valid) {
      // Ca 1: mẫu hợp lệ -> chạy model
      float score = 0.0f;
      uint32_t us = 0;
      bool ran = tinyml_run(s.temperature, s.humidity, &score, &us);

      ml_decide(tinyml_params(), ran, score, &s.anomaly, &s.anomaly_score);

      if (ran) {
        ml_timing_add(&timing, us);
        Serial.printf("[ML] score %.3f anomaly %u (%lu us)\n",
                      s.anomaly_score, s.anomaly, (unsigned long)us);

        if (timing.count % ML_STATS_EVERY == 0) {
          Serial.printf("[ML] thong ke: n=%lu tb=%lu us max=%lu us\n",
                        (unsigned long)timing.count,
                        (unsigned long)ml_timing_avg_us(&timing),
                        (unsigned long)timing.max_us);
        }
      } else {
        Serial.println("[ML] khong chay duoc model -> gui score -1");
      }
    } else {
      // Ca 2: DHT20 lỗi -> không có số để chạy model
      s.anomaly = 0;
      s.anomaly_score = -1.0f;
    }

    xQueueOverwrite(sample_queue, &s);  // queue 1 phần tử: ghi đè mẫu cũ chưa gửi
    vTaskDelay(SENSOR_PERIOD_MS);
  }
}

// Không gắn watchdog cho task_espnow_tx: lúc hotspot tắt, task này quét channel và chờ mãi
// (chuyện bình thường); gắn watchdog thì board sẽ bị reset oan.
// task_espnow_tx: ghép cặp, lấy mẫu, đóng gói, gửi (có gửi lại), in thống kê.
// Mỗi vòng while(1) làm theo thứ tự:
//   (1) Chưa ghép cặp -> thử ghép 1 lần rồi quay lại đầu vòng. Hụt 5 lần liền thì quét
//       lại channel (hotspot có thể đã đổi channel). Ghép được thì tx_init.
//   (2) Chờ mẫu mới (portMAX_DELAY: ngủ tới khi có, nhịp 2 s do task_sensor quyết định).
//       Mẫu lỗi (valid = false) -> bỏ, KHÔNG tăng seq. Node B đếm mất gói dựa vào seq
//       nhảy cóc; tăng seq cho mẫu không gửi thì B tưởng mất gói, espnow_loss báo sai.
//   (3) Đóng gói PktData MỘT lần cho mẫu này (gửi lại thì gửi y nguyên, cùng seq).
//   (4) Vòng gửi: gửi -> tx_on_result quyết định. RESEND thì quay lại gửi tiếp;
//       DONE / GIVE_UP / REPAIR thì seq++ và thoát vòng trong. Vòng trong tối đa
//       TX_MAX_RETRY + 1 = 4 lần, con số này do tx_on_result quyết định, không đếm ở đây.
//       GIVE_UP/REPAIR vẫn seq++ để B thấy seq nhảy và tự đếm là mất 1 gói.
//   (1b) #43: lấy PKT_CONFIG (nếu có) và đổi thời gian chờ phòng trống.
//   (5) Khoảng 10 s in 1 dòng thống kê (không dùng vTaskDelay vì sẽ chặn việc gửi).
// seq là trạng thái của cả task (sống từ lúc boot), pd.seq chỉ là bản chụp lúc gửi.
void task_espnow_tx(void *pvParameters) {
  uint32_t seq = 0;
  bool paired = false;
  int pair_fail = 0;
  TxState tx;
  tx_init(&tx);
  uint32_t sent_ok = 0, resend = 0, give_up = 0, repair = 0;  // in ra để làm minh chứng PR
  uint32_t cfg_rx = 0;  // #43: số lần nhận PKT_CONFIG hợp lệ (B gửi lại 30 s/lần -> tăng đều)
  unsigned long last = millis();  // mốc lần in thống kê trước

  while (1) {
    // (1) Ghép cặp
    if(!paired) {
      if(!espnow_link_pair(PAIR_TIMEOUT_MS)){
        pair_fail++;
        if(pair_fail == PAIR_TRIES_BEFORE_SCAN){
          espnow_link_scan_channel();
          pair_fail = 0;
        }
      } else {
        paired = true;
        tx_init(&tx);
        pair_fail = 0;
      }
      continue;
    }

    // (1b) #43: nhận PKT_CONFIG (Node B gửi sau ghép cặp, khi đổi, và 30 s/lần)
    // Ví dụ: đang 60, nhận 30  -> cfg_rx++, đổi sang 30, in "[A] PKT_CONFIG empty_timeout 60 -> 30 s"
    //        đang 30, nhận 30  -> cfg_rx++, không in (B gửi lại 30 s/lần, in mỗi lần thì rác log)
    {
      uint16_t new_s;
      if (espnow_link_poll_config(&new_s)) {
        cfg_rx++;
        uint16_t old_s = sensors_get_empty_timeout_s();
        if(new_s != old_s) {
          sensors_set_empty_timeout_s(new_s);
          Serial.printf("[A] PKT_CONFIG empty_timeout %u -> %u s\n", old_s, new_s);
        }
      }
    }

    // (2) Lấy mẫu, bỏ mẫu lỗi
    SensorSample s;
    xQueueReceive(sample_queue, &s, portMAX_DELAY);
    if(!s.valid) continue;

    // (3) Đóng gói theo CONTRACT mục 3 (PktData 28 byte)
    PktData pd;
    pd.hdr.magic = ESPNOW_MAGIC;
    pd.hdr.version = ESPNOW_VERSION;
    pd.hdr.type = PKT_DATA;
    pd.seq = seq;
    pd.temperature = s.temperature;
    pd.humidity = s.humidity;
    pd.light = s.light;
    pd.presence = s.presence;
    pd.anomaly = s.anomaly;
    pd.anomaly_score = s.anomaly_score;
    pd.dht_fail = s.dht_fail;

    // (4) Gửi, gửi lại theo tx_on_result. Mỗi lần gửi gọi tx_on_result đúng 1 lần.
    while(true){
      bool ok = espnow_link_send(&pd);
      TxAction status = tx_on_result(&tx, ok, millis());
      if(status == TX_DONE) {
        seq++;
        sent_ok++;
        digitalWrite(LED_PIN, !digitalRead(LED_PIN));  // LED nháy theo mỗi gói gửi được
        break;
      } else if (status == TX_RESEND) {
        resend++;  // không break: quay lại gửi đúng gói pd này
      } else if (status == TX_GIVE_UP) {
        seq++;
        give_up++;
        break;
      } else if (status == TX_REPAIR) {
        seq++;
        repair++;
        espnow_link_unpair();
        paired = false;  // vòng sau quay về bước (1) để ghép lại
        break;
      }
    }

    // (5) Thống kê ~10 s/lần. Đặt sau bước (2) nên nếu DHT20 lỗi liên tục thì dòng này
    // cũng tạm không in (chấp nhận ở W1).
    if (millis() - last >= 10000) {
      Serial.printf("[A] ch: %d paired: %d seq: %u sent_ok: %u resend: %u give_up: %u repair: %u free: %u "
                    "| empty: %us cfg_rx: %lu\n",
      espnow_link_channel(), paired, seq, sent_ok, resend, give_up, repair, ESP.getMinFreeHeap(),
      sensors_get_empty_timeout_s(), (unsigned long)cfg_rx);
      last = millis();
    }
  }
}

// setup: Serial -> cảm biến -> TinyML -> ESP-NOW -> quét hotspot -> tạo queue + 2 task.
//   T04: tinyml_init + tự kiểm TRƯỚC khi quét hotspot, để dòng "[ML] tu kiem: PASS" luôn
//   in ngay sau boot (quét hotspot có thể chặn lâu). Init lỗi thì vẫn chạy tiếp: Node A
//   gửi score -1, Node B bỏ key anomaly_score (CONTRACT mục 5).
//   delay(2000) chờ USB CDC của ESP32-S3 sẵn sàng, đồng thời giúp lần đọc DHT20 đầu
//   không dính DHT20_ERROR_LASTREAD (millis() > 1000).
//   espnow_link_scan_channel() chặn tới khi thấy hotspot: hotspot tắt thì chưa có task
//   nào chạy, chỉ thấy "Quet tim...".
//   loop() để trống: mọi việc nằm trong 2 task FreeRTOS.
void setup() {
  Serial.begin(115200);
  delay(2000);  // chờ USB CDC
  pinMode(LED_PIN, OUTPUT);
  Serial.println("===== NODE A =====");
  Serial.printf("[WDT] reset_reason=%s\n", reset_reason_str(esp_reset_reason()));
  esp_task_wdt_init(WDT_TIMEOUT_S, true);

  sensors_init();
  if (tinyml_init()) tinyml_self_test();
  if (!espnow_link_init()) {
    Serial.println("[A] FAIL espnow_link_init");
    return;
  }
  espnow_link_scan_channel();

  sample_queue = xQueueCreate(1, sizeof(SensorSample));
  // T04: stack task_sensor 4096 -> 8192. Invoke của TFLite Micro + printf float dùng thêm
  // stack; LAB3 đã gặp tràn stack 2048 với printf float. RAM còn dư nhiều (Node A ~13%).
  xTaskCreate(task_sensor, "task_sensor", 8192, NULL, 2, NULL);
  xTaskCreate(task_espnow_tx, "task_espnow_tx", 4096, NULL, 2, NULL);
}

void loop() {}