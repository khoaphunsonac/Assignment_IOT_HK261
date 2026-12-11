# TASKS tuần W4 (30/11 - CN 6/12/2026): Đóng code + đo đạc + báo cáo

> Tuần này **đóng hết code** và **viết báo cáo**. Sau tuần này không nhận tính năng mới; W5 (7/12 - 13/12) chỉ ghép báo cáo, dựng video, sửa và nộp.
> **Tồn W3: sửa xong trước 20:00 T3 1/12.**
> **Hạn mở PR việc mới W4: 20:00 T5 3/12.**
> **Hạn minh chứng (test board, số đo, video) + báo cáo phần mình: 20:00 CN 6/12.** Bản báo cáo này coi như **bản nộp được** (đủ ảnh, log, link PR, biên dịch được): nếu trường cho nộp sớm, Minh ghép và nộp luôn, không còn vòng sửa.
> **Không gia hạn.** Trễ bất kỳ hạn nào ở trên thì việc chuyển cho Khoa và Minh, giảm % đóng góp người bị chuyển.
> Lab mở cả tuần T2 30/11 - CN 6/12, ai cần thì lên (đo đạc, test board, quay video).
> Issue có ghi "Cần lên lab: có" chỉ merge khi có minh chứng board thật.
> Quy trình Git, cài Mosquitto/Python: giữ như [`TASKS_W1.md`](TASKS_W1.md) mục 1 và 3. Cách chạy cả hệ thống: [`HUONG_DAN_CHAY_HE_THONG.md`](HUONG_DAN_CHAY_HE_THONG.md).

Mục tiêu tuần (kế hoạch mục 15): TinyML trên Node A, Node B tự chạy khi mất mạng, đo đủ 6 phép đo chương 4 trên hệ thống thật, mỗi người có bản nháp báo cáo lớp mình giữ và đoạn video phần mình.

---

## 1. Trước khi làm

```bash
git checkout main
git pull origin main
git checkout -b <số issue>-<tên ngắn>
```

Code: branch + PR như cũ. Báo cáo (`Report/`) là docs: **push thẳng main**, nhưng mỗi người chỉ sửa file của mình (mục 7) để không conflict.

---

## 2. Tồn W3 (hạn sửa 20:00 T3 1/12)

| # | PR | Việc | Người | Trạng thái 29/11 |
|---|---|---|---|---|
| 45 | #56 | OTA phía Gateway | Tuấn | Comment lần 3 (29/11): log minh chứng không khớp code, chụp lại terminal thật. **Chặn #65** |
| 64 | #72 | Bridge lưu tạm, gửi bù (T15) | Tuấn | Code đạt, còn minh chứng lab |
| 66 | #73 | Isolation Forest (T09) | Tuấn | Chưa đạt: conflict, đặc trưng model, log không khớp code |
| 67 | #74 | Script đo đạc chương 4 | **Khoa** (chuyển từ Tuấn 30/11, không trừ %) | Chưa đạt: lỗi `latency_cmd` (id), CSV fake sửa tay. **Chặn mục 6 (đo đạc)** |
| 68 | #75 | `gateway.md` | Tuấn | Bỏ phần `ai_ml_run.py` |
| 65 | - | Test OTA thật + đo thời gian OTA | Tuấn | Chưa làm, cần #56 merge, làm ở lab W4 (mục 6) |
| 62 | #77 | AI Gateway 3 sự kiện luật (T09) | Phú | Mở PR 29/11 (trễ hạn 26/11), chờ review |
| 63 | #78 | Giao diện nhật ký sự kiện (T10) | Phú | Mở PR 29/11 (trễ hạn 26/11), chờ review |
| 68 | - | `ai_ui.md` | Phú | Chưa có |

Sửa theo comment trong từng PR. Sửa xong thì **comment mới** trong PR (không chỉ sửa mô tả) để Minh biết mà review lại.

---

## 3. Phân chia W4

Số issue mới (#79 trở đi) là số dự kiến theo thứ tự tạo. Lệch thì đặt tên nhánh theo **số thật** trên GitHub.

| # | Việc | Người | Giờ | Lên lab | Hạn PR | Hạn test board |
|---|---|---|---|---|---|---|
| 79 | TinyML trên Node A (T04) + watchdog Node A | Minh | 1h (code xong) | có | T2 30/11 | đã có (lab 29/11) |
| 80 | Node B chế độ offline + watchdog | Minh | 1h (code xong) | có | T2 30/11 | đã có (lab 29/11) |
| 81 | Đo tỉ lệ mất gói ESP-NOW theo khoảng cách | Minh | 1h | có | - | CN 6/12 |
| 82 | Đo độ trễ Node B -> dashboard | Tuấn | 1-2h | có | - | CN 6/12 |
| 83 | Đo độ trễ lệnh + thời gian tự phục hồi; tổng hợp bảng số liệu chương 4 | Khoa | 3h | có | - | CN 6/12 |
| 84 | Báo cáo: khung + chương 1, 2 (phần chung) | Minh | 5-6h | không | - | - |
| 85 | Báo cáo phần mình giữ | Tuấn, Phú, Khoa | 4-5h/người | không | - | - |
| 86 | Quay đoạn video phần mình | cả nhóm | 1-2h/người | có | - | CN 6/12 |

Hạn là **20:00** ngày ghi. #65 (Tuấn, OTA thật) làm ở buổi lab W4.

Tổng giờ W4 (tính cả tồn W3, ước của Claude): Minh 11-15h (cả review PR), Tuấn 12-15h, Phú 7-9h, Khoa 8-10h.

**Lab:** mở cả tuần T2 30/11 - CN 6/12, ai muốn lên thì lên, nhắn nhóm trước 1 buổi để ai cần thì lên cùng (vd quay video cần nhiều người). Thứ tự phụ thuộc:
- #65 (OTA thật) chỉ làm sau khi #56 merge.
- #82, #83 (đo độ trễ, phục hồi) chỉ làm sau khi #74 merge.
- Hạn test board / đo xong: **20:00 CN 6/12**. Nên xong trước T7 5/12 để còn đo bù hoặc quay lại đoạn hỏng.

Trước khi rút board mỗi buổi: rà lại bảng trên, mục nào chưa PASS thì ghi lại.

---

## 4. Minh (TV1 - Lead + Firmware)

### #79 TinyML trên Node A (T04) + watchdog Node A
Code xong, test board PASS ở lab 29/11. Cần lên lab: **có** (đã có minh chứng). Nhánh hiện tại trên máy: `77-node-a-tinyml` (chưa push).
- Model `.h` của #30, chuẩn hóa bằng `TINYML_*_MEAN/STD`, đầu ra > `TINYML_THRESHOLD` thì `anomaly = 1`; gửi `anomaly`, `anomaly_score` thật trong `PktData`, DHT20 lỗi thì gửi `-1`.
- Đo thời gian 1 lần suy luận (`micros()`), in `[ML]` ra Serial.
- Model train lại với data 29/11 (commit 22f8a28).
- Kèm Task Watchdog cho `task_sensor` của Node A.

**Xong khi:** PR có `pio test -e native` 24/24, output train + `check_model`, RAM/Flash trước/sau, ảnh lab 29/11 (`anh/T04`: boot model mới, nắm tay score 0.952 -> `anomaly 1`, về 0, rút DHT20, thống kê n=395 tb 142 us max 166 us). Merge xong: điền mục TinyML trong `docs/huong_dan/firmware.md`.

### #80 Node B chế độ offline + watchdog
Code xong, test board PASS ở lab 29/11. Cần lên lab: **có** (đã có minh chứng). Nhánh hiện tại trên máy: `78-node-b-offline` (chưa push, tách từ main).
- Mất broker hoặc Gateway offline liên tục 30 s -> `mode = "offline"`, Node B tự chạy luật quạt/đèn (cùng hysteresis RuleChain #47) với ngưỡng trong NVS; có lại mạng thì ra ngay.
- "Chế độ nền": phòng trống / hết giờ manual / `setMode auto` về `auto` khi có mạng, `offline` khi mất mạng.
- Task Watchdog 30 s cho `task_net`, `task_espnow`, `task_control`.

**Xong khi:** PR có `pio test -e native` 60/60 (+ test OTA 32/32), RAM/Flash trước/sau, ảnh lab 29/11 (`anh/offline`: tắt bridge 10:30:21 -> 10:30:51 vào offline, luật tự bật quạt, manual giữ khi có mạng lại, WDT demo `reset_reason=TASK_WDT`). Merge xong: `docs/huong_dan/firmware.md` mục 2 (`test_logic` 44 -> 60); sửa câu CONTRACT mục 13 "phòng trống về auto" thành "về chế độ nền" nếu Minh chốt.

### #81 Đo tỉ lệ mất gói ESP-NOW theo khoảng cách
Cần lên lab: **có**. Không có code mới, dùng log thống kê sẵn có của Node A (`seq`, `sent_ok`, `resend`). Tài liệu dự án mục 13.
- Mức gần: dùng luôn log lab 29/11 trên firmware thật (`seq 396 sent_ok 396 resend 0`, khoảng cách đặt board bình thường).
- Đo thêm 2 mức xa (vd 7 m, khác phòng), mỗi mức chạy khoảng 10 phút, chụp log thống kê đầu và cuối.
- Ghi: số gói gửi, số gửi thành công, số lần gửi lại, tỉ lệ mất trước và sau gửi lại. Số liệu thô `Report/data/espnow_loss.csv`.
- Kết quả test lab 11/11 (firmware test) không dùng.

**Xong khi:** comment issue có CSV + ảnh log mỗi mức.

### #84 Báo cáo: khung + chương 1, 2 (phần chung)
Cần lên lab: **không**. File `Report/chapters/01-gioi-thieu.tex`, `02-phan-tich.tex` (mục kiến trúc tổng thể, phân rã chức năng, ánh xạ tính năng - yếu tố, danh sách thiết bị). Tạo sẵn các file trống ở mục 7 và dòng `\input` trong chương 2-4 trước **T2 30/11** để mọi người viết vào.

Kéo từ W5 lên W4 (Minh, hạn 20:00 CN 6/12): chương 3 phần firmware (Node A, Node B, ESP-NOW, OTA phía thiết bị, TinyML trên chip), chương 5, chương 6 (gộp từ `docs/huong_dan/`), bìa, phân công, bảng tự đánh giá.

---

## 5. Tuấn, Phú, Khoa

Ưu tiên **tồn W3 (mục 2) trước**, rồi mới tới mục 6-8.

- **Tuấn:** #56, #72, #73, #75 theo comment; #65 ở lab; #82; báo cáo phần Gateway.
- **Phú:** sửa #77, #78 theo review; `ai_ui.md`; báo cáo phần AI trên Gateway + giao diện.
- **Khoa:** #74 (sửa tiếp trên nhánh `67-measure-scripts` theo comment PR, xong thì làm luôn #83), #83 (gom bảng số liệu chương 4); báo cáo phần Webserver + CoreIOT; nhận dựng video ở W5 nên quay thử trước 1-2 đoạn để thống nhất khung hình.

---

## 6. Đo đạc chương 4 (#65, #81, #82, #83)

Tài liệu dự án mục 13. Dùng `App/IOT/tools/measure.py` của #67 (**#74 phải merge trước**). Mỗi phép đo ít nhất 5 lần, ghi trung bình và lớn nhất. Laptop đồng bộ giờ Internet trước khi đo. Số liệu thô CSV trong `Report/data/`, đặt tên đúng bảng dưới. File `*_fake.csv` không đưa vào báo cáo.

| Phép đo | File CSV | Người | Lệnh / cách |
|---|---|---|---|
| Tỉ lệ mất gói ESP-NOW | `espnow_loss.csv` | Minh (#81) | mục 4 |
| Độ trễ Node B -> dashboard | `latency_up.csv` | Tuấn (#82) | `measure.py latency_up --n 5` |
| Độ trễ lệnh -> quạt đổi | `latency_cmd.csv` | Khoa (#83) | `measure.py latency_cmd --n 5` |
| Thời gian tự phục hồi | `recovery_hotspot.csv`, `recovery_bridge.csv` | Khoa (#83) | `measure.py recovery --n 5 --output Report/data/recovery_<loại>.csv`, tắt hotspot và tắt bridge, mỗi loại 5 lần |
| Thời gian 1 lần OTA, tỉ lệ thành công | `ota.csv` | Tuấn (#65) | Mục #65 trong TASKS_W3: 5 lần + 1 ca sai sha256, có video |
| Độ chính xác TinyML, thời gian suy luận | `tinyml.csv` | Minh (có sẵn từ #30, #79) | Ma trận nhầm lẫn tập test + log `[ML]` lab 29/11 |

**#83 Khoa thêm:** chạy `App/IOT/tools/summarize_measure.py` sinh bảng "Tổng hợp kết quả đo đạc" vào `Report/chapters/parts/ch4_tong_hop.tex` (số lần, trung bình, min/max, mục tiêu), không sửa tay. Minh duyệt bảng trước khi chốt.

**Xong khi:** mỗi issue có CSV trong `Report/data/` (push main), ảnh lúc đo, 1-2 dòng nhận xét trong comment issue.

---

## 7. Báo cáo phần mình (#84, #85)

Mỗi người tự viết phần báo cáo về lớp mình giữ (tài liệu dự án mục 14), Minh ghép và sửa cho thống nhất ở W5. Mỗi người **chỉ sửa file của mình** trong `Report/chapters/parts/`, Minh thêm `\input` vào chương.

| File | Người | Nội dung (theo `\todo` của chương tương ứng) |
|---|---|---|
| `ch2_gateway.tex`, `ch3_gateway.tex` | Tuấn | Lớp IoT Gateway: broker, bridge, T08, T15 gửi bù, OTA phía Gateway, Isolation Forest (phần học máy của T09) |
| `ch2_ai_ui.tex`, `ch3_ai_ui.tex` | Phú | Lớp AI trên Gateway: 3 sự kiện luật (T09), giao diện local (T10), thu dữ liệu TinyML trên giao diện |
| `ch2_coreiot.tex`, `ch3_coreiot.tex` | Khoa | Webserver Node B (T07), LCD, dashboard (T11), RuleChain (T12), notification (T13) |
| `ch4_espnow_loss.tex`, `ch4_tinyml.tex` | Minh | Cách đo, bảng/biểu đồ, nhận xét ngắn cho phép đo mình giữ |
| `ch4_latency_up.tex`, `ch4_ota.tex` | Tuấn | như trên |
| `ch4_latency_cmd.tex`, `ch4_recovery.tex` | Khoa | như trên |

Đầu mỗi file đã có comment hướng dẫn (mục nào, cần viết gì, nhãn `\label` phải giữ). Bảng đầy đủ ai viết file nào: `Report/README.md`.

Quy định:
- Ảnh trong `Report/figures/<tên phần>/`, tên file không dấu, không khoảng trắng. Ảnh/log lấy từ PR đã merge (firmware/code thật trong repo), không dùng ảnh test lab cũ.
- Mỗi yếu tố T mình giữ: ít nhất 1 ảnh hoặc log minh chứng + link PR. Ghi luôn link vào bảng tự đánh giá (`00-front.tex`, cột link) - gửi Minh nếu không muốn sửa file chung.
- Chỉ dùng lệnh LaTeX có trong mẫu (`\subsection`, `figure`, `table`, `tabularx`). Kiểm biên dịch được trên Overleaf trước khi push.
- Chỉ dùng ký tự gõ được trên bàn phím (`->` thay mũi tên, `-` thay gạch dài). Viết giọng sinh viên.
- Ai dùng công cụ AI cho phần nào thì ghi 1 dòng ở cuối file mình để Minh đưa vào phụ lục.

**Xong khi:** file của mình đã push main, biên dịch được, đủ minh chứng cho các yếu tố mình giữ.

---

## 8. #86 Quay đoạn video phần mình (cả nhóm)

Có 2 loại video, đừng nhầm:

- **Video demo chung của nhóm** (5-10 phút): **Minh quay toàn bộ** theo kịch bản `KICH_BAN_DEMO.pdf`, mỗi cảnh 1 file quay màn hình `<cảnh>_mt.mp4` (vd `2.11_mt.mp4`) và nếu có thì 1 file điện thoại `<cảnh>_dt.mp4`. Đầu mỗi shot điện thoại quay bảng đồng hồ Windows (Win+Alt+D, có giây) để ghép hai nguồn. Clip gốc để ở `D:\demo_iot` trên máy Minh, Minh dựng (Claude kiểm clip, tua nhanh/làm chậm, ghép).
- **Đoạn video phần mình** (bảng dưới): mỗi thành viên tự quay phần mình, mỗi dòng 30-60 giây, theo bảng kịch bản mục 5 tài liệu dự án (hạn CN 6/12). Phần Phú (T09, T10) chưa quay, xử lý riêng.

| Đoạn | Người quay | Chứng minh |
|---|---|---|
| Phòng trống, Node A gửi đều; vào phòng bật đèn; nóng bật quạt 1 -> 2 | Khoa | T06, T08, T11, T12 |
| Tắt quạt trên điện thoại (manual) | Khoa | T07 |
| Hơ nóng cảm biến -> TinyML báo bất thường -> notification | Minh | T04, T13 |
| Hết người -> tự tắt, báo "đã tự tắt" | Khoa | T12, T13 |
| AI Gateway phát hiện sự kiện, gửi CoreIOT | Phú | T09 |
| Giao diện Gateway giám sát, điều khiển | Phú | T10 |
| Đổi ngưỡng trên dashboard -> Node B dùng ngưỡng mới | Tuấn | T15 |
| Phát hành firmware trên CoreIOT -> Node B tự cập nhật | Tuấn | T14 |
| Tắt hotspot -> Node B vẫn tự chạy (offline) | Minh | tình huống lỗi |

File quay để trong thư mục chung của nhóm (Drive/Zalo), **không commit video vào repo**. Đặt tên `<số thứ tự>_<nội dung>.mp4`.

---

## 9. Issue cần tạo (Minh)

Tạo milestone **W4**, hạn CN 6/12. **Tạo theo đúng thứ tự bảng** để số khớp (#79 trở đi). Nội dung mỗi issue: `Chi tiết: docs/TASKS_W4.md mục <số>. Cần lên lab: có/không. Hạn PR: ... Hạn test board: ...`
| Tiêu đề | Người | Label | Mục |
|---|---|---|---|
| TinyML trên Node A + watchdog Node A | Minh | firmware | 4 |
| Node B chế độ offline + watchdog | Minh | firmware | 4 |
| Đo tỉ lệ mất gói ESP-NOW theo khoảng cách | Minh | test | 4, 6 |
| Đo độ trễ Node B -> dashboard | Tuấn | test | 6 |
| Đo độ trễ lệnh, thời gian tự phục hồi, tổng hợp bảng chương 4 | Khoa | test | 6 |
| Báo cáo: khung + chương 1, 2 | Minh | report | 4, 7 |
| Báo cáo phần mình giữ | Tuấn, Phú, Khoa | report | 7 |
| Quay đoạn video phần mình | cả nhóm | report | 8 |

#45, #62-#68 giữ milestone cũ.


---

## 10. W5 (7/12 - 13/12) dự kiến

| Việc | Người |
|---|---|
| Ghép báo cáo, sửa cho thống nhất, có bản nộp được khoảng T4 9/12 | Minh |
| Quay và dựng video demo chung 5-10 phút (xem mục 8) | Minh |
| Sửa phần báo cáo của mình theo góp ý Minh (**chỉ làm nếu còn thời gian**; bị hối nộp thì bỏ) | Tuấn, Phú, Khoa |
| README, kiểm repo, nộp LMS | Minh |

Hạn nộp: 13/12 (ThongBao_BaiTapLon_IoT.docx, "Tuần 16"; giờ chính xác xem LMS).
