# S4 · Claude Code

Input: tối đa ba card dev rút gọn và cấu hình v0; không có dữ liệu val, test chấm, budget hay ngưỡng trong prompt. Claude chạy `claude -p`, không có công cụ đọc repo. Lệnh và phản hồi gốc ở `stretch/s4/results/`.

Ứng viên do Claude đề xuất; diff được tạo bởi `make_candidate`, không chỉnh tay. Kiểm bằng mock, cùng model/PREREG và guard → lock → val ghép cặp → gate của core, trong workspace riêng. Dừng tại cổng đầu tiên không đạt. Không release.

Quyết định S4: **GUARD_REJECT**, mã 2. Lý do: ["REF_FROZEN"].

So sánh: proposer core có quyết định REJECT, b=4, c=4. Ứng viên Claude bị guard chặn trước khi khóa/đo val; không có điểm val hay quyết định gate thống kê cho S4. Không sửa lại nội dung Claude để vượt guard. Đây là so sánh trong mock; không suy rộng thành chất lượng model live.

```diff
--- a/system_prompt.md
+++ b/system_prompt.md
@@ -6,4 +6,9 @@
 Pagination must return empty past the end. Convert timestamps with timezone to UTC.
 Use Decimal and ROUND_HALF_UP for money. Normalize names with NFC and casefold.
 Keep explicit None distinct from a missing key when combining settings.
+Passing the visible example is not enough. Hidden tests check edge cases, so check these before you answer:
+- Chunking: an empty input must return an empty list ([]), not [[]], and must not raise. Do not emit empty trailing chunks.
+- Deduplication: keep the first occurrence of each item and keep the original input order. Do not use set() or sorted() to build the result.
+- Moving average or other sliding windows: handle a window larger than the input, a window equal to the input length, and a window of 1 or less exactly as the issue states. Produce one value per full window (len - window + 1 values, or none). Never index past the end.
+Before you answer, mentally run the function on the empty input and on the smallest and largest boundary inputs.
 Check that the repair addresses the cause in the report and preserves its other stated expectations.

```
