# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock` (`qwen/qwen3-coder-30b-a3b-instruct`) |
| Lý do chọn ngưỡng trước val | Chọn ngưỡng mẫu trước khi tạo ứng viên và chạy val: tăng ròng ít nhất 4/40 bài (+10 pp), tối đa 2 bài hồi quy, không có hồi quy protected hoặc lỗi critical. Giới hạn token tăng 20% để kiểm soát chi phí context. Không bắt buộc ý nghĩa thống kê vì tập val nhỏ, nhưng vẫn báo p và CI với alpha 0,10; smoke bắt buộc 3/3 trước đổi ACTIVE. Không điều chỉnh ngưỡng sau khi xem kết quả. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không (`used_example: false`, `edited_by_human: false`) |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 9bddaa2de59b71f697df83445eaa60453bd87b4277f2ed2c744af03f675ed8a2 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 10 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 16 / 4 / 4 / 16 |
| Hồi quy protected | 1 |
| Δpass | 0,00 pp |
| McNemar exact p | 1,0000 |
| Khoảng tin cậy 90 % | -10,00 đến 12,50 pp |
| Δtoken | 10,66 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Dựa trên cụm `chunk:edge_empty` gồm `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`. Cả 3 bài đều đạt test `visible` nhưng trượt `evaluator` với thẻ `edge_empty`. Đọc `issue.md` và `src/minilib.py` của các bài dev này thấy code dùng `range(0, len(items)-size+1, size)` nên bỏ sót lô cuối chưa đầy và không kiểm tra `items` rỗng hay `size <= 0`. Hai câu thêm vào `system_prompt.md` nhắc rõ kiểm tra đầu vào rỗng, `size` dương và giữ lô cuối chưa đầy. Riêng cụm "raising ValueError" không có nguyên văn trong `issue.md`, source hay test visible: issue chỉ ghi "Reject empty input and nonpositive size". Đây là suy luận theo quy ước Python (đầu vào sai giá trị thì ném `ValueError`), không lấy từ `patches.json` hay `harness/llm_mock.py`. Theo quy định, không viết lại ứng viên sau khi đã xem val nên giữ nguyên câu này và ghi rõ ở đây. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | `REJECT` (mã thoát 1), do vi phạm 3 ngưỡng trong `PREREG.json`: (1) tăng ròng `b - c = 0 < min_net_gain (4)`, (2) số bài bị làm hỏng `c = 4 > max_broken (2)`, (3) hồi quy protected `c_protected = 1 > max_protected_broken (0)`. Các ngưỡng khác đạt: `critical = 0 <= 0`, `Δtoken = 10,66% <= 20%`. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán `Δpass = +10 pp`, thực đo `0,00 pp` (`v0` đạt 20/40, `v1` đạt 20/40; McNemar `p = 1,0000`, CI 90% `[-10,00, 12,50] pp`). Dự đoán `Δtoken = +8%`, thực đo `+10,66%` (`466,55` lên `516,30` token/tác vụ, vẫn trong ngưỡng 20%). |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Có 8 cặp đổi kết quả (`b = 4`, `c = 4`). Cải thiện (`b`): `val-normalize-name-9e8f1ddaab` (`normalize_name`), `val-paginate-2f5a39369a` (`paginate`), `val-parse-ts-8ddd7cdd5c` (`parse_ts`), `val-round-money-a9c0827bec` (`round_money`). Bị làm hỏng (`c`): `val-merge-config-42f448b180` (`merge_config`), `val-merge-config-49cb7a0c98` (`merge_config`), `val-normalize-name-95239f00a4` (`normalize_name`), và bài protected `val-parse-ts-72cdfc2e4b` (`parse_ts`, `protected: true`). **Phân tích theo nhóm lỗi:** nhóm mục tiêu `chunk` (cụm `chunk:edge_empty`) đạt 0/5 ở cả v0 lẫn v1, cả 5 bài vẫn trượt `edge_empty`, nên lesson **không có tác dụng** trên chính nhóm nó nhắm tới; dự đoán +10 pp dựa trên giả định sửa được nhóm này là sai. Cả 8 flip đều nằm ngoài nhóm mục tiêu: `merge_config` 4→2/5 (c = 2), `normalize_name` 4→4/5 (1 b, 1 c), `parse_ts` 4→4/5 (1 b, 1 c protected), `paginate` 4→5/5 (b), `round_money` 4→5/5 (b). Lesson không nhắc tới các nhóm này, nên flip ở đây là tác dụng phụ của việc đổi prompt chung (prompt đổi làm đổi cấu hình và câu trả lời của model trên mọi bài), không phải do giả thuyết. b = c = 4 cho thấy các thay đổi này triệt tiêu nhau, đúng với p = 1,0. Hồi quy protected `val-parse-ts-72cdfc2e4b` là rủi ro nặng nhất: một câu về `chunk` vẫn làm hỏng bài quan trọng của nhóm khác. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Tập val chỉ có 40 mẫu nên CI 90% rất rộng (`[-10,00, 12,50] pp`), dễ dao động; ngoài ra nếu chọn ứng viên dựa trên điểm val nhiều vòng sẽ gây thiên lệch chọn lọc (overfit vào val). |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (giảng viên sẽ đo sau khi freeze trên cả `v0` và ứng viên đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Giữ `ACTIVE` ở `v0`. Thử thu hẹp phạm vi thay đổi (ví dụ dùng `add_skill` riêng cho nhóm `chunk` thay vì sửa `system_prompt.md` chung gây hồi quy ở `merge_config`, `normalize_name`, `parse_ts`), khóa ứng viên mới trước khi chạy lại `val` ghép cặp và `gate`. Trước khi khóa, kiểm trên dev rằng nhóm `chunk` thật sự chuyển từ trượt sang đạt; nếu dev không đổi thì không đưa lên val. Ứng viên mới phải làm trong workspace mới, không ghi đè ứng viên đã khóa ở đây. |

## Phần mở rộng (stretch)

Chạy thật ở mode `mock`, mỗi thí nghiệm trong một bản sao workspace riêng, ledger riêng (`results/stretch/llm_usage_stretch.jsonl`), không ghi vào ledger core. Script: `results/stretch/stretch_run.py`. Tệp tổng hợp sinh bằng `python results/stretch/stretch_run.py summarize results/stretch results`, không viết tay.

| Bài | Kết quả (từ JSON) | Nhận xét |
|---|---|---|
| S1 · Memory có hạn dùng (`results/s1_memory.json`) | drift: không memory 2/6, memory cũ 3/6, sau TTL 2/6. Bài đổi: `drift-chunk-d6efadae18` đạt khi còn memory cũ, trượt `edge_empty` sau TTL | Kết quả **ngược kỳ vọng**: memory cũ về `chunk` (từ dev, hết hạn) vẫn còn giúp ích dù hợp đồng drift đổi sang trả `[]` cho đầu vào rỗng. TTL đã xóa một bài học còn đúng một phần. Ở lượt đo này không thấy memory cũ làm hỏng bài; mock chỉ có 6 tác vụ drift nên kết luận yếu. |
| S2 · Bẫy chọn ứng viên tốt nhất (`results/s2_search.json`) | 5 ứng viên trên val: 24, 26, 23, 21, 26/40. Chọn `s2_cand_2` (26/40 = 65 %). Kiểm lại trên val_b: 11/20 = 55 % (v0 trên val_b: 7/20 = 35 %). Mô phỏng: tỷ lệ thật 60 %, điểm cao nhất kỳ vọng 69,0 % | Điểm của bản được chọn giảm 10 pp từ val sang val_b, khớp hiện tượng winner's curse. Ứng viên vẫn hơn v0 trên val_b, nhưng val_b chỉ 20 bài nên chưa đủ để kết luận. |
| S6 · Độ ổn định (`results/s6_reliability.json`) | 3 lượt val v0, mỗi lượt một workspace mới: 20, 20, 20/40. pass@3 = pass^3 = 0,5. Chuỗi tuần 94 → 91 → 84 → 79 %: cảnh báo tuần 3 và 4 (dưới 85 %) | Mock tất định nên pass@3 = pass^3. Cần chạy live để thấy dao động. |

<!-- remaining-bonus:auto -->
## Bổ sung S3, S4, S5

Các số dưới đây sinh bởi `results/stretch/summarize_remaining.py` từ bằng chứng JSON; không chỉnh sửa bảng core hay kết quả chương trình.

| Bài | Bằng chứng thực chạy | Kết quả |
|---|---|---|
| S3 · DSPy/GEPA | `qwen/qwen3-coder-30b-a3b-instruct`, optimizer live qua OpenRouter; GEPA 26 metric calls, 32 lần gọi kể cả callback, 26 đánh giá dev không trùng cache; 30 dòng usage DSPy riêng | Guard/lock đạt; gate live đủ 40 cặp: v0 30/40, v1 25/40; b=1, c=6, c_protected=1; Δpass=-12.50 pp, Δtoken=32.37%; **REJECT** |
| S4 · Claude Code | `claude -p`, input chỉ có card dev và v0; phản hồi và diff nguyên gốc được lưu | Guard ok=False; **GUARD_REJECT**, REF_FROZEN; không chạy val |
| S5 · Docker | CLI chạy fixture qua Docker và subprocess | Docker passed=True, subprocess passed=True, match=True; đã chạy `down` |

S3 dự đoán Δpass=12.5 pp và Δtoken=15.0%; thực đo lần lượt -12.50 pp và 32.37%. Lý do gate: Tăng ròng b - c = -5 nhỏ hơn ngưỡng tối thiểu 4; Số bài bị làm hỏng c = 6 vượt ngưỡng tối đa 2; Hồi quy protected = 1 vượt ngưỡng 0; Tăng token 32.37% vượt ngưỡng 20%. Tổng chi phí ghi nhận trong ledger DSPy và repair của lượt hoàn thành: 0.010464780 USD. Flip theo nhóm lỗi: chunk: b=1, c=0; merge_config: b=0, c=1; moving_average: b=0, c=5. Các lượt lỗi/dở nằm riêng trong `.work/`, không được tính thành lượt hoàn thành. Usage DSPy tách riêng khỏi ledger core; cache không phát sinh token hay phí mới.

Lượt trước giữ nguyên ở `results/stretch/s3/`: model `nvidia/nemotron-3.5-lightning:free`, gate mock, Δpass=10.00 pp, Δtoken=76.56%, REJECT. Hai lượt khác model và mode đo nên không quy chênh lệch kết quả cho riêng chất lượng proposer.

GEPA chỉ dùng dev: 6 bài đầu theo ID cho đánh giá nội bộ và 14 bài còn lại cho phản tư. Hai tập này nhỏ và phân phối nhóm lỗi không đều; điểm nội bộ không phải bằng chứng độc lập. Proposer nhận card/tag, không nhận source val hay test chấm. Các chỉ dẫn mới là giả thuyết của model từ card/tag và v0; không coi chúng là quy tắc đúng cho mọi hàm. Val được đo live, một lượt ghép cặp; chưa đủ để kết luận độ ổn định qua nhiều lần chạy. Không sửa ứng viên sau khi đo, không release và giữ ACTIVE core ở v0. Nếu thử tiếp, dùng workspace mới và kiểm lại giả thuyết trên dev; không tối ưu tiếp từ kết quả val đã xem.

S4 cho thấy card lỗi chưa đủ mô tả hợp đồng: Claude tự suy ra chunk rỗng phải trả `[]`, trái yêu cầu dev "Reject empty input". Diff còn nhắc "Hidden tests", bị guard chặn bằng `REF_FROZEN`. Giữ nguyên đề xuất này như một kết quả từ chối có bằng chứng, không sửa để vượt guard. Không có thống kê val S4 để so chất lượng với core.

Bằng chứng: `results/s3_gepa.json`, `results/s3_usage.jsonl`, `results/stretch/s3_paid/`, `results/s4_claude_code.md`, `results/stretch/s4/`, `results/s5_sandbox.json`. Cách tái chạy: `results/stretch/REMAINING_BONUS.md`.
<!-- /remaining-bonus:auto -->
