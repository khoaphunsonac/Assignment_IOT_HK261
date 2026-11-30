// tinyml: chạy model TinyML (#30) trên Node A (T04).
//
// Model: App/IOT/ai/models/tinyml_model.h do train_tinyml.py sinh ra (mảng byte .tflite +
// hằng TINYML_* chuẩn hóa). platformio.ini thêm "-I ../../ai/models" nên firmware luôn
// dùng ĐÚNG file model trong repo: train lại -> build lại là có model mới, không phải chép
// tay file .h vào firmware (dễ quên chép -> board chạy model cũ mà không ai biết).
//
// Input model : [1, 2] float32 ĐÃ chuẩn hóa: [0] nhiệt độ, [1] độ ẩm (ml_make_input).
// Output model: [1, 1] float32, sigmoid 0..1 = anomaly_score.
//
// Chỉ task_sensor gọi tinyml_run (1 task duy nhất) nên không cần mutex.
// Nguồn: tinyml_check (lab 25/11, chạy PASS trên board), phần TFLite theo tinyml.cpp của
// thầy (08_Code/TinyML) và thư viện tanakamasayuki/TensorFlowLite_ESP32 1.0.0.
#pragma once
#include <stdint.h>
#include "node_a_logic.h"

// tinyml_init: nạp model, cấp bộ nhớ tensor. Gọi 1 lần trong setup(), TRƯỚC khi tạo task.
//   Ra : true nếu OK. false -> tinyml_run luôn trả false, Node A vẫn đo + gửi bình thường
//        với anomaly 0 / score -1 (TinyML hỏng không được làm chết cả node).
//   In : dòng "[ML] OK model ... byte, arena ... byte" (ghi báo cáo T04: RAM dùng cho model).
bool tinyml_init();

// tinyml_params: tham số chuẩn hóa + ngưỡng của model đang nạp (từ TINYML_* trong .h).
//   main.cpp truyền vào ml_decide(). Con trỏ tới biến tĩnh, luôn hợp lệ.
const MlParams *tinyml_params();

// tinyml_run: chạy model 1 lần.
//   Vào : t (°C), h (%) THÔ, hàm tự chuẩn hóa. score, us = nơi ghi kết quả.
//   Ra  : true -> *score = output model, *us = thời gian Invoke (micro giây).
//         false -> chưa init được hoặc Invoke lỗi; *score, *us không có nghĩa.
bool tinyml_run(float t, float h, float *score, uint32_t *us);

// tinyml_self_test: chạy 2 mẫu cố định giống check_model.py mục [3] lúc boot.
//   (29.0, 45.0) phải ra nhãn 0, (31.5, 95.0) phải ra nhãn 1. In PASS/FAIL từng mẫu.
//   Ra : true nếu cả 2 đúng nhãn. Dùng làm minh chứng "board ra cùng kết luận với PC":
//        số score in ra so với dòng [3] của check_model.py (lệch <= 0.01 là đúng model).
bool tinyml_self_test();
