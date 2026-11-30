# Report - Báo cáo BTL IoT nhóm 4

Báo cáo LaTeX theo đúng thứ tự và tên mục của file mẫu của thầy (`BaoCaoMau_BaiTapLon_IoT.docx`).
Mỗi người chỉ sửa file của mình trong `chapters/parts/`, push thẳng `main` (TASKS_W4 mục 7).

Hạn bản nháp + số đo: **20:00 CN 6/12**. Hạn nộp BTL: 13/12.

## 1. Biên dịch

**Overleaf (khuyên dùng):** New Project -> Upload Project -> zip thư mục `Report/` -> Menu: Compiler = **pdfLaTeX**, Main document = `main.tex`.

**Máy cá nhân:** cần TeX Live có gói tiếng Việt (`texlive-lang-other`):

```bash
cd Report
latexmk -pdf -outdir=build main.tex
```

Mục lục, số trang, `\ref` cần biên dịch 2 lần mới đúng (latexmk và Overleaf tự làm). Thấy `??` trong PDF nghĩa là `\label` chưa có hoặc gõ sai tên.

File nộp: `[Mã lớp]_[Mã nhóm]_BaoCaoIoT.pdf`.

## 2. Ai viết file nào

| File | Người | Nằm ở mục |
|---|---|---|
| `main.tex`, `chapters/00-front.tex` | Minh | Bìa, phân công, bảng tự đánh giá, mục lục, viết tắt |
| `chapters/01-gioi-thieu.tex` | Minh | Chương 1 |
| `chapters/02-phan-tich.tex` | Minh | Chương 2 (trừ các file parts bên dưới) |
| `chapters/03-hien-thuc.tex` | Minh | Chương 3: 3.1, 3.2, 3.3, 3.5, OTA (T14) cuối 3.6 |
| `chapters/04-do-dac.tex` | Minh | Chương 4: 4.1, 4.3 |
| `chapters/05-ket-luan.tex`, `06-huong-dan.tex`, `appendix.tex` | Minh | Chương 5, 6, phụ lục |
| `parts/ch2_gateway.tex`, `parts/ch3_gateway.tex` | Tuấn | 2.3.3, 3.4 (T08, T15, OTA phía Gateway, Isolation Forest) |
| `parts/ch2_ai_ui.tex`, `parts/ch3_ai_ui.tex` | Phú | 2.3.3, 3.4 (T09 sự kiện luật, T10, thu dữ liệu trên giao diện) |
| `parts/ch2_coreiot.tex` | Khoa | 2.3.5-2.3.7 (Webserver T07, LCD, CoreIOT T11-T13) |
| `parts/ch3_coreiot.tex` | Khoa | 3.6 (Webserver T07, LCD, T11, T12, T13) |
| `parts/ch4_tong_hop.tex` | script | 4.2 Bảng 4.1, sinh bởi `App/IOT/tools/summarize_measure.py`, không sửa tay |
| `parts/ch4_espnow_loss.tex`, `parts/ch4_tinyml.tex` | Minh | 4.2 |
| `parts/ch4_latency_up.tex`, `parts/ch4_ota.tex` | Tuấn | 4.2 |
| `parts/ch4_latency_cmd.tex`, `parts/ch4_recovery.tex` | Khoa | 4.2 |
| `chapters/references.tex` | ai cũng thêm được | Thêm `\bibitem` ở cuối, `git pull` trước |

Đầu mỗi file có khối comment: người viết, nằm ở mục nào, hướng dẫn của thầy cho mục đó, nội dung cần có, minh chứng, nguồn (PR liên quan). **Đọc khối đó trước khi viết.**

Thư mục:

| Đường dẫn | Nội dung |
|---|---|
| `figures/<phần>/` | Ảnh: `chung`, `firmware`, `gateway`, `ai_ui`, `coreiot`, `do_dac`. Tên không dấu, không khoảng trắng |
| `data/` | CSV số đo thô (`espnow_loss.csv`, `latency_up.csv`, ...). Không đưa `*_fake.csv` |

## 3. Quy định

- Chỉ sửa file của mình. Trước khi sửa: `git pull`. Sửa xong: biên dịch được thì push ngay.
- Giữ nguyên các dòng `\label{sec:...}` có sẵn: bảng tự đánh giá dùng `\ref` tới đó để tự điền số mục.
- Chỉ dùng ký tự gõ được trên bàn phím: `->` thay mũi tên, `-` thay gạch dài, `...` thay dấu ba chấm. Viết giọng sinh viên ("nhóm em").
- Minh chứng: ảnh/log từ code đã merge + link PR. Không dùng ảnh test lab cũ, không dùng `fake_node_b` làm minh chứng.
- Dùng công cụ AI cho phần nào thì ghi 1 dòng ở cuối file mình (đã có sẵn dòng mẫu), Minh gom vào Phụ lục.
- Trước khi nộp: tìm `\todo` (Overleaf: Ctrl+Shift+F) phải còn 0 chỗ.

## 4. Mẫu lệnh hay dùng

Ký tự đặc biệt phải thêm `\` phía trước: `\%`, `\_`, `\#`, `\&`. Ví dụ `PR \#72`, `fw\_version`, `90\%`.

**Cấp tiêu đề:** file nằm trong `\subsubsection` (ch2_gateway, ch2_ai_ui) chỉ dùng `\paragraph{...}`. File nằm trong `\subsection` (ch3_gateway, ch3_ai_ui, ch3_coreiot, ch4_*) dùng `\subsubsection{...}`.

**Nhãn bắt buộc** (ngay dưới tiêu đề mục, bảng tự đánh giá dùng `\ref`): Tuấn `sec:t08`, `sec:t15`, `sec:ota-gateway`, `sec:t09-iforest`; Phú `sec:t09`, `sec:t10`; Khoa `sec:t07`, `sec:t11`, `sec:t12`, `sec:t13`.

**Chèn ảnh** (file `figures/gateway/bridge_log.png`):

```latex
\begin{figure}[H]\centering
\includegraphics[width=0.9\linewidth]{gateway/bridge_log}
\caption{Log bridge chuyển telemetry lên CoreIOT}\label{fig:bridge-log}
\end{figure}
```

Chưa có ảnh thì dùng `\chenhinh{mô tả ảnh}` thay cho `\includegraphics` (in khung đỏ, PDF vẫn biên dịch được).

**Bảng:**

```latex
\begin{table}[H]\centering\caption{Các topic MQTT local}\label{tab:topic}
\begin{tabularx}{\linewidth}{|l|X|}
\hline Topic & Nội dung \\ \hline
room1/telemetry & JSON từ Node B \\ \hline
\end{tabularx}
\end{table}
```

`X` là cột tự giãn hết phần còn lại, `l`/`c` là cột căn trái/giữa vừa chữ.

**Đoạn code** (comment trong code viết không dấu, listings không đọc được chữ có dấu):

```latex
\begin{lstlisting}[language=Python]
client.publish("v1/gateway/telemetry", json.dumps(payload))  # gui len CoreIOT
\end{lstlisting}
```

**Danh sách:**

```latex
\begin{itemize}
  \item Ý thứ nhất.
  \item Ý thứ hai.
\end{itemize}
```

**Tham chiếu:** `Hình \ref{fig:bridge-log}`, `Bảng \ref{tab:topic}`, `Mục \ref{sec:t15}`, trích tài liệu `\cite{espnow}`, link `\href{https://github.com/khoaphunsonac/Assignment_IOT_HK261/pull/72}{PR \#72}`.

**Còn thiếu:** `\todo{ghi chú}` in chữ đỏ trong PDF.
