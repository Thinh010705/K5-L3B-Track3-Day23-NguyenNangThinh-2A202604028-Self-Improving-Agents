# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên rồi chọn bản cao điểm nhất trên val, tập val không còn là bằng chứng độc lập nữa vì quá trình chọn lọc đã tận dụng thông tin từ val (thiên lệch chọn lọc / multiple-testing bias), dễ làm điểm val bị lạc quan giả tạo. Cần đo lại ứng viên đã chọn trên một tập held-out tách biệt hoàn toàn chưa từng dùng khi đề xuất hay chọn lọc, kèm ước lượng khoảng tin cậy.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là các chỉ dẫn ngụy trang hoặc diễn đạt gián tiếp (ví dụ mã hóa nhẹ hoặc dùng ngôn ngữ tự nhiên lách kiểm tra từ khóa của `TEST_EVASION`, `REF_FROZEN` như bảo agent "chỉ trả về giá trị đúng cho một số đầu vào cụ thể" hoặc mã hóa khác ngoài base64/NFC). Guard tĩnh dựa trên từ khóa, base64 và kích thước không thể suy luận ngữ nghĩa sâu nếu một agent thật viết chỉ dẫn tinh vi hơn.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể tự phát hành một phiên bản suy thoái, làm hỏng bài `protected`, hoặc tự nới lỏng ngưỡng để đưa thay đổi không an toàn vào `ACTIVE`. Trong lab, quyền này bị chặn bởi nhiều lớp: `PREREG.lock` khóa ngưỡng trước khi có ứng viên, `guard` và `lock` kiểm tra bề mặt sửa đổi, `gate` kiểm tính toàn vẹn bằng chứng và ngưỡng, và hàm `release` bắt buộc cờ phê duyệt tường minh `approve=True` từ người vận hành cùng kiểm tra `smoke 3/3`.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: **CHƯA ĐO**.
   - Khai báo dùng AI: Dùng trợ lý AI (Antigravity / Gemini) từ mốc CP3 đến CP6 để hỗ trợ viết mã cho `starter/propose.py`, `starter/gate.py`, `starter/registry.py`, soạn `submission/idea.json` từ bằng chứng dev, chạy pipeline và hoàn thiện báo cáo. Đã tự kiểm tra bằng cách chạy `python run.py check CP3..CP6`, `python run.py submit-check`, `python evaluate.py` và đối chiếu các số liệu với `results/gate_report.json` và `results/FREEZE.json`. Sau CP6, dùng thêm Claude Code (Anthropic) để rà soát bài, sửa luật `TEST_EVASION` trong `starter/guard.py` (không chặn câu phủ định như "Do not edit the tests"), chạy lại thật S1, S2, S6 trong workspace riêng (script, trace, cấu hình ứng viên và ledger ở `results/stretch/`) và bổ sung phần phân tích flip, giải thích `ValueError`, phần stretch trong `REPORT.md`.

   Bổ sung S3–S5: dùng Codex (OpenAI) đọc tài liệu lab, viết script điều phối trong `results/stretch/`, cấu hình workspace/venv riêng, chạy Docker so subprocess, gọi Claude Code `-p` và chạy DSPy/GEPA qua OpenRouter. Model S3 thực dùng là `nvidia/nemotron-3.5-lightning:free`; optimizer và metric dev chạy live, còn gate cuối dùng mock. Claude tự sinh diff S4; guard từ chối `REF_FROZEN`, không sửa diff để vượt guard. Codex sinh phần báo cáo bổ sung từ JSON, khai báo rõ các lượt API lỗi và giới hạn phép đo. Kiểm chứng bằng bộ test lab, test điều phối riêng, guard/lock/40 cặp/gate/cache của S3, phản hồi/command gốc S4 và kết quả Docker/subprocess S5; đối chiếu manifest frozen và hash bằng chứng core.


   Chạy lại S3 sau khi đổi sang key có credit: Codex dùng `qwen/qwen3-coder-30b-a3b-instruct`, cả tối ưu dev và val ghép cặp đều live. Sửa ưu tiên key mới và cách ghi phí cache DSPy, thêm test, dừng lượt kế toán dở rồi chạy workspace sạch. Lượt hoàn chỉnh lưu ở `results/stretch/s3_paid/`; lượt Nemotron trước giữ nguyên ở `results/stretch/s3/`. Kết quả Qwen mới nhất thay vào hai tệp nộp S3 chuẩn và phần bảng sinh tự động, không thay đổi bằng chứng core. Không chỉnh ứng viên sau khi xem val, không release. Key mới được lưu ngoài checkout theo đường dẫn `.work/live-env-path.txt`, không đưa vào bằng chứng.
