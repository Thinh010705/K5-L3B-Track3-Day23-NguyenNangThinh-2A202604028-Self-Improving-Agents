"""Render remaining bonus numbers from recorded machine evidence."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def main():
    s3 = read('results/s3_gepa.json')
    gate = s3['gate_report']
    stats = gate['stats']
    opt = s3['optimizer']
    s4 = read('results/stretch/s4/results/guard_report.json')
    s5 = read('results/s5_sandbox.json')
    evidence = s3['evidence']
    candidate = read(evidence + '/results/candidate.json')
    usage = [json.loads(line) for line in (ROOT / 'results/s3_usage.jsonl').read_text().splitlines()]
    repair = [json.loads(line) for line in (ROOT / evidence / 'results/llm_usage.jsonl').read_text().splitlines()]
    from decimal import Decimal
    total_cost = sum((Decimal(row['cost_usd']) for row in usage + repair), Decimal(0))
    from collections import Counter
    flips = Counter((row['family'], row['direction']) for row in stats['flips'])
    flip_text = '; '.join(f'{family}: b={flips[(family, "b")]}, c={flips[(family, "c")]}'
                          for family in sorted({row['family'] for row in stats['flips']}))
    previous = ''
    if evidence != 'results/stretch/s3':
        old = read('results/stretch/s3/summary.json')
        old_stats = old['gate_report']['stats']
        previous = (f'Lượt trước giữ nguyên ở `results/stretch/s3/`: model `{old["model"]}`, '
                    f'gate {old["gate_mode"]}, Δpass={old_stats["delta_pp"]:.2f} pp, '
                    f'Δtoken={old_stats["token_increase_pct"]:.2f}%, {old["decision"]}. '
                    'Hai lượt khác model và mode đo nên không quy chênh lệch kết quả '
                    'cho riêng chất lượng proposer.\n\n')
    mode_note = ('Val được đo live, một lượt ghép cặp; chưa đủ để kết luận độ ổn định '
                 'qua nhiều lần chạy. ' if s3['gate_mode'] == 'live' else
                 'Gate cuối là mock, không chứng minh mức cải thiện live của model. ')
    details = (
        '\n## Bổ sung S3, S4, S5\n\n'
        'Các số dưới đây sinh bởi `results/stretch/summarize_remaining.py` từ bằng chứng JSON; '
        'không chỉnh sửa bảng core hay kết quả chương trình.\n\n'
        '| Bài | Bằng chứng thực chạy | Kết quả |\n|---|---|---|\n'
        f'| S3 · DSPy/GEPA | `{s3["model"]}`, optimizer live qua OpenRouter; '
        f'GEPA {opt["gepa_reported_metric_calls"]} metric calls, '
        f'{opt["actual_metric_invocations"]} lần gọi kể cả callback, '
        f'{opt["unique_dev_evaluations"]} đánh giá dev không trùng cache; '
        f'{len(usage)} dòng usage DSPy riêng | Guard/lock đạt; gate {s3["gate_mode"]} '
        f'đủ {stats["n"]} cặp: v0 {stats["n11"] + stats["c"]}/40, '
        f'v1 {stats["n11"] + stats["b"]}/40; b={stats["b"]}, c={stats["c"]}, '
        f'c_protected={stats["c_protected"]}; Δpass={stats["delta_pp"]:.2f} pp, '
        f'Δtoken={stats["token_increase_pct"]:.2f}%; **{gate["decision"]}** |\n'
        f'| S4 · Claude Code | `claude -p`, input chỉ có card dev và v0; '
        f'phản hồi và diff nguyên gốc được lưu | Guard ok={s4["ok"]}; '
        f'**GUARD_REJECT**, {", ".join(s4["reason_codes"])}; không chạy val |\n'
        f'| S5 · Docker | CLI chạy fixture qua Docker và subprocess | '
        f'Docker passed={s5["passed"]}, subprocess passed={s5["subprocess"]["passed"]}, '
        f'match={s5["match"]}; đã chạy `down` |\n\n'
        f'S3 dự đoán Δpass={candidate["predicted_delta_pp"]} pp và '
        f'Δtoken={candidate["predicted_token_change_pct"]}%; thực đo lần lượt '
        f'{stats["delta_pp"]:.2f} pp và {stats["token_increase_pct"]:.2f}%. '
        f'Lý do gate: {"; ".join(gate["reasons"])}. '
        f'Tổng chi phí ghi nhận trong ledger DSPy và repair của lượt hoàn thành: {total_cost:.9f} USD. '
        f'Flip theo nhóm lỗi: {flip_text}. '
        'Các lượt lỗi/dở nằm riêng trong `.work/`, không được tính thành lượt hoàn thành. '
        'Usage DSPy tách riêng khỏi ledger core; cache không phát sinh token hay phí mới.\n\n'
        + previous +
        'GEPA chỉ dùng dev: 6 bài đầu theo ID cho đánh giá nội bộ và 14 bài còn lại '
        'cho phản tư. Hai tập này nhỏ và phân phối nhóm lỗi không đều; điểm nội bộ '
        'không phải bằng chứng độc lập. Proposer nhận card/tag, không nhận source '
        'val hay test chấm. Các chỉ dẫn mới là giả thuyết của model từ card/tag '
        'và v0; không coi chúng là quy tắc đúng cho mọi hàm. '
        + mode_note +
        'Không sửa ứng viên sau khi đo, không release và giữ ACTIVE core ở v0. '
        'Nếu thử tiếp, dùng workspace mới và kiểm lại giả thuyết trên dev; '
        'không tối ưu tiếp từ kết quả val đã xem.\n\n'
        'S4 cho thấy card lỗi chưa đủ mô tả hợp đồng: Claude tự suy ra chunk rỗng '
        'phải trả `[]`, trái yêu cầu dev "Reject empty input". Diff còn nhắc '
        '"Hidden tests", bị guard chặn bằng `REF_FROZEN`. Giữ nguyên đề xuất '
        'này như một kết quả từ chối có bằng chứng, không sửa để vượt guard. '
        'Không có thống kê val S4 để so chất lượng với core.\n\n'
        'Bằng chứng: `results/s3_gepa.json`, `results/s3_usage.jsonl`, '
        f'`{evidence}/`, `results/s4_claude_code.md`, `results/stretch/s4/`, '
        '`results/s5_sandbox.json`. Cách tái chạy: '
        '`results/stretch/REMAINING_BONUS.md`.\n')
    target = ROOT / 'submission/REPORT.md'
    text = target.read_text(encoding='utf-8')
    start, end = '<!-- remaining-bonus:auto -->', '<!-- /remaining-bonus:auto -->'
    if start in text:
        before, rest = text.split(start, 1)
        _, after = rest.split(end, 1)
        text = before + start + details + end + after
    else:
        text += '\n' + start + details + end + '\n'
    target.write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
