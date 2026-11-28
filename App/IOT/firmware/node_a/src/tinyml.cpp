// Hiện thực tinyml.h. Mô tả vào/ra từng hàm xem tinyml.h.
#include "tinyml.h"
#include <Arduino.h>

#include <TensorFlowLite_ESP32.h>
#include "tensorflow/lite/micro/all_ops_resolver.h"
#include "tensorflow/lite/micro/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"

// Mảng model + TINYML_*. Chỉ include ở ĐÚNG file này: file .h định nghĩa mảng (không phải
// khai báo), include ở 2 file .cpp thì mỗi file có 1 bản sao 1,8 KB trong flash.
#include "tinyml_model.h"

// ---- Biến TFLite Micro (giống tinyml.cpp của thầy và tinyml_check) ----
// Toàn cục/tĩnh vì interpreter giữ con trỏ tới model, resolver, arena suốt chương trình:
// khai báo trong hàm thì ra khỏi hàm là con trỏ treo.
static tflite::MicroErrorReporter s_err;
static const tflite::Model *s_model = nullptr;
static tflite::MicroInterpreter *s_itp = nullptr;  // nullptr = chưa init được
static TfLiteTensor *s_in = nullptr;
static TfLiteTensor *s_out = nullptr;

// Arena: vùng RAM TFLite dùng cho tensor trung gian. Model 33 tham số chỉ cần vài trăm
// byte; 8 KB giống tinyml_check (lab 25/11 PASS), dư nhiều, Node A còn ~85% RAM.
// alignas(16): TFLite yêu cầu arena căn lề (thiếu thì AllocateTensors có thể lỗi).
constexpr int kArenaSize = 8 * 1024;
alignas(16) static uint8_t s_arena[kArenaSize];

// Tham số chuẩn hóa lấy từ hằng của model. Thứ tự field theo MlParams (node_a_logic.h).
static const MlParams s_params = {
  TINYML_TEMP_MEAN, TINYML_TEMP_STD, TINYML_HUM_MEAN, TINYML_HUM_STD, TINYML_THRESHOLD,
};

const MlParams *tinyml_params() { return &s_params; }

// Các bước (giống setup() trong tinyml.cpp của thầy):
//   1. GetModel: đọc flatbuffer từ mảng (không chép, đọc thẳng từ flash).
//   2. So schema version: model build bằng TF mới hơn thư viện quá xa thì dừng sớm,
//      tránh Invoke ra số rác.
//   3. AllOpsResolver: đăng ký mọi op (model chỉ dùng FULLY_CONNECTED, nhưng dùng All cho
//      giống tài liệu môn; tốn thêm flash, Node A còn dư nhiều).
//   4. MicroInterpreter + AllocateTensors: chia arena cho tensor. Lỗi = arena nhỏ quá.
//   5. Kiểm input là [1, 2] float32: model train sai (vd thêm cột light) thì báo ngay lúc
//      boot thay vì ghi tràn s_in->data.f[2] lúc chạy.
bool tinyml_init() {
  s_model = tflite::GetModel(dht_anomaly_model_tflite);
  if (s_model->version() != TFLITE_SCHEMA_VERSION) {
    Serial.printf("[ML] FAIL schema %d != %d\n", s_model->version(), TFLITE_SCHEMA_VERSION);
    return false;
  }
  static tflite::AllOpsResolver resolver;
  static tflite::MicroInterpreter itp(s_model, resolver, s_arena, kArenaSize, &s_err);
  if (itp.AllocateTensors() != kTfLiteOk) {
    Serial.println("[ML] FAIL AllocateTensors (tang kArenaSize)");
    return false;
  }
  TfLiteTensor *in = itp.input(0);
  if (in->type != kTfLiteFloat32 || in->dims->size != 2 || in->dims->data[1] != 2) {
    Serial.println("[ML] FAIL input khong phai [1, 2] float32 (model train sai?)");
    return false;
  }
  s_in = in;
  s_out = itp.output(0);
  s_itp = &itp;  // gán CUỐI: chỉ khi mọi bước OK thì tinyml_run mới chạy
  Serial.printf("[ML] OK model %u byte, arena dung %u/%d byte\n", dht_anomaly_model_tflite_len,
                (unsigned)itp.arena_used_bytes(), kArenaSize);
  Serial.printf("[ML] mean T %.3f std %.3f | mean H %.3f std %.3f | nguong %.2f\n",
                s_params.temp_mean, s_params.temp_std, s_params.hum_mean, s_params.hum_std,
                s_params.threshold);
  return true;
}

// TODO 4 (Minh): chạy model 1 lần.
// Ví dụ (model hiện tại): (29.0, 45.0) -> true, *score ~0.02, *us ~150
// Các bước:
//   (a) chưa init được (s_itp == nullptr) -> false
//   (b) chuẩn hóa bằng ml_make_input(&s_params, ...) vào mảng float x[2]
//   (c) chép x[0], x[1] vào s_in->data.f[0], s_in->data.f[1]
//   (d) đo thời gian: t0 = micros(); gọi s_itp->Invoke(); *us = micros() - t0
//       Chỉ bao quanh Invoke (phần suy luận), không tính chuẩn hóa.
//   (e) Invoke trả khác kTfLiteOk -> false
//   (f) *score = s_out->data.f[0]; true
// Tham khảo: ml_score() trong tinyml_check (lab 25/11) làm đúng (b)-(f), chỉ khác là
// chuẩn hóa viết thẳng, ở đây phải dùng ml_make_input.
bool tinyml_run(float t, float h, float *score, uint32_t *us) {
  // (a) Chưa init được
  if (s_itp == nullptr) {
    return false;
  }

  // (b) Chuẩn hóa t, h vào mảng x[2]
  float x[2];
  ml_make_input(&s_params, t, h, x);

  // (c) Nạp dữ liệu vào tensor đầu vào
  s_in->data.f[0] = x[0];
  s_in->data.f[1] = x[1];

  // (d) Đo thời gian chỉ riêng phần Invoke
  uint32_t t0 = micros();
  TfLiteStatus status = s_itp->Invoke();
  *us = micros() - t0;

  // (e) Kiểm tra lỗi suy luận
  if (status != kTfLiteOk) {
    return false;
  }

  // (f) Lấy kết quả từ tensor đầu ra
  *score = s_out->data.f[0];
  return true;
}

bool tinyml_self_test() {
  struct { float t, h; uint8_t label; } cases[2] = {{29.0f, 45.0f, 0}, {31.5f, 95.0f, 1}};
  bool all = true;
  for (int i = 0; i < 2; i++) {
    float score = -1.0f;
    uint32_t us = 0;
    bool ran = tinyml_run(cases[i].t, cases[i].h, &score, &us);
    uint8_t anomaly;
    float out_score;
    ml_decide(&s_params, ran, score, &anomaly, &out_score);
    bool ok = ran && out_score >= 0.0f && anomaly == cases[i].label;
    all = all && ok;
    Serial.printf("[ML] tu kiem (%.1f, %.1f) -> score %.3f nhan %u (mong doi %u), %lu us: %s\n",
                  cases[i].t, cases[i].h, out_score, anomaly, cases[i].label, (unsigned long)us,
                  ok ? "PASS" : "FAIL");
  }
  Serial.printf("[ML] tu kiem: %s\n", all ? "PASS" : "FAIL");
  return all;
}
