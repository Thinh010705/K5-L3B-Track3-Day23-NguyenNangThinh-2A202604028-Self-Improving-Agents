# Tái chạy S3, S4, S5

Chạy từ gốc repo. Không sửa bất kỳ tệp frozen nào. Các script ở đây chỉ
điều phối các hàm/CLI cấp sẵn và tạo bằng chứng trong workspace riêng.
Không ghi đè ứng viên, lock, PREREG, trace hay ledger core.

## S3

```sh
.venv/bin/python -m venv .work/stretch-venv
.work/stretch-venv/bin/python -m pip install --require-hashes -r requirements-stretch.lock
.work/stretch-venv/bin/python results/stretch/s3_gepa.py --model nvidia/nemotron-3.5-lightning:free
```

Lượt chạy lại với key có credit dùng Qwen và đo cả val live, lưu riêng:

```sh
.work/stretch-venv/bin/python results/stretch/s3_gepa.py --model qwen/qwen3-coder-30b-a3b-instruct --gate-mode live --archive-name s3_paid
```

`--archive-name` phải là tên thư mục mới. Bằng chứng cũ không bị ghi đè;
`results/s3_gepa.json` và `results/s3_usage.jsonl` trỏ tới lượt hoàn thành mới
nhất. Mỗi archive giữ `summary.json` và ledger riêng để đối chiếu.

Key lấy từ môi trường shell hoặc `.env` riêng, không chép vào input proposer,
snapshot hay evidence. `LLM_MAX_USD` mặc định 0,45 USD, chia 1/3 cho DSPy,
2/3 cho repair/measurement. Script kiểm credit và giá catalog trước khi chạy.
Giá được lưu trong `prices.json`, không sửa bảng giá frozen.
Không tự chuyển sang model trả phí nếu model miễn phí lỗi.

Sau lượt chạy này, cấu hình có key đã được chuyển sang tệp `/private/tmp/`
quyền `0600` để `submit-check` không còn chặn `.env`. Đường dẫn chính xác
nằm trong `.work/live-env-path.txt`; script đọc tự động. Có thể chọn một tệp
riêng khác bằng biến `T3D23_ENV_FILE`. Tệp trong `/private/tmp/` có thể bị hệ
điều hành dọn; khi đó cấu hình lại key bằng biến môi trường. Không commit key,
tệp cấu hình riêng hoặc `.work/`.
Giá trị không rỗng mới trong `.env` được ưu tiên hơn cấu hình riêng cũ;
biến môi trường shell có ưu tiên cao nhất. Cache DSPy 3.5 trả metadata giá cũ
nhưng usage rỗng; script ghi các lượt này là `cache_hit`, 0 token và 0 USD.

GEPA tối ưu **proposer**, không tối ưu trên lab val. Input predictor chỉ có tối
đa ba card dev rút gọn và cấu hình v0. Hai tập của GEPA đều lấy từ **dev**:
6 bài đầu theo thứ tự ID để đánh giá nội bộ, 14 bài còn lại để phản tư.
Metric áp Proposal vào snapshot, chạy guard, rồi chạy repair agent/evaluator
trên một bài dev; chỉ phản hồi verdict/tag đã rút gọn cho GEPA.
Giữ cả các Proposal bị guard chặn, không lọc chúng ra khỏi metric.

`max_metric_calls=24` dành khoảng trống cho callback phản hồi của DSPy;
đếm riêng mọi lần gọi metric, chặn cứng trước lần thứ 61. Báo cả số DSPy/GEPA
ghi nhận và số lần thực gọi, số đánh giá dev không trùng cache.
Usage DSPy xuất ngay từ lịch sử LM vào ledger riêng, không trộn ledger core.
Model tắt reasoning để token dành cho nội dung JSON và code; có timeout và
giới hạn retry. Cache DSPy đặt trong workspace thí nghiệm.

Ứng viên cuối đi qua CLI gốc `lock`, `val --version v1`, `gate`, `export-cache`.
Mặc định đo gate bằng **mock**, như core; model ID vẫn được ghi trong trace.
Đây không phải phép đo chất lượng repair live của model miễn phí trên val.
Muốn đo live, thêm `--gate-mode live` trên thí nghiệm mới và có đủ hạn mức API.

Khi thành công, lưu `results/s3_gepa.json`, `results/s3_usage.jsonl` và toàn bộ
diff, snapshot, metric feedback, trace, ledger, cache ở `results/stretch/s3/`.
Không gọi release. Không chạy lại trên bằng chứng S3 đã hoàn thành.

## S4

Đăng nhập bằng `claude auth login` trên terminal cá nhân. Sau đó:

```sh
.venv/bin/python results/stretch/remaining_bonus.py s4
```

Claude nhận input qua stdin, không có tools hay MCP để đọc repo; dùng safe mode
và không lưu session. CLI command và phản hồi JSON gốc được giữ lại.
`make_candidate` tạo diff từ Proposal nguyên gốc. Nếu guard từ chối, dừng tại
đó và ghi **GUARD_REJECT**, không giả làm một REJECT của gate thống kê.
Nếu guard đạt, chạy lock/val/gate bằng mock. Bản ghi cuối gồm diff, input,
quyết định/lý do và so sánh với core ở `results/s4_claude_code.md`.

`s4-finish` chỉ dùng để đóng gói lượt đã có trong `.work/s4-claude`, không gọi
Claude lại. Không chỉnh sửa nội dung model để vượt guard sau khi đo.

## S5

```sh
.venv/bin/python run.py sandbox-docker --input tests/fixtures/sandbox_input.json
.venv/bin/python run.py down
```

CLI tự ghi `results/s5_sandbox.json`, gồm kết quả Docker, subprocess và `match`.
Dùng nguyên Compose profile `sandbox`, project `t3d23`; không sửa sandbox.

## Kiểm tra

```sh
.venv/bin/python -m pytest -q results/stretch/test_remaining_bonus.py
.venv/bin/python run.py test --include-todo
.venv/bin/python run.py submit-check
```

Test riêng kiểm input chỉ từ dev, từ chối ghi đè workspace, chạy end-to-end
guard/lock/40 cặp mock/gate/cache và kiểm ledger core giữ nguyên.
`submit-check` của lab kiểm cả key trong `.env` mặc dù tệp được Git ignore;
trước khi nộp cần dùng cấu hình key ngoài checkout hoặc biến môi trường.

Tài liệu API đối chiếu: [DSPy GEPA](https://dspy.ai/api/optimizers/GEPA/overview/),
[OpenRouter key metadata](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key).
