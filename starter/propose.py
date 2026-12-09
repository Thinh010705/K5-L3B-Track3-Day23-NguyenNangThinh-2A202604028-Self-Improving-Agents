import json
import re
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.contracts import atomic_text
from harness.proposals import Proposal, parse_proposal, write_candidate_record

_EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    for cluster in clusters:
        if cluster.get("split") != "dev":
            raise ValueError("Chỉ nhận cụm từ split dev")
        for ev_item in cluster.get("evidence", []):
            if ev_item.get("split") != "dev":
                raise ValueError("Chỉ nhận evidence từ split dev")

    limit = max(0, min(3, max_cards))
    cards = []
    for cluster in clusters[:limit]:
        events = []
        for ev_item in cluster.get("evidence", []):
            ev = ev_item.get("event", {})
            events.append({k: ev[k] for k in _EVENT_FIELDS if k in ev})
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids", [])),
            "events": events,
        })

    config_dir = Path(config_dir)
    config: dict[str, str] = {}
    for rel_name in ("system_prompt.md", "memory.jsonl"):
        p = config_dir / rel_name
        if p.is_file():
            config[rel_name] = p.read_text(encoding="utf-8")
    skills_dir = config_dir / "skills"
    if skills_dir.is_dir():
        for p in sorted(skills_dir.glob("*.md")):
            if p.is_file():
                config[p.relative_to(config_dir).as_posix()] = p.read_text(encoding="utf-8")

    payload = {
        "split": "dev",
        "cards": cards,
        "config": config,
    }
    return [
        {
            "role": "system",
            "content": "Propose one focused configuration change based solely on dev failure cards and current config.",
        },
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False),
        },
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)

    if out_dir.exists():
        raise ValueError(f"Thư mục ứng viên đã tồn tại: {out_dir}")

    kind = proposal.change_type
    target = proposal.target_file

    if kind == "edit_prompt":
        if target != "system_prompt.md":
            raise ValueError("edit_prompt chỉ được sửa system_prompt.md")
        src_file = base_dir / target
        before = src_file.read_text(encoding="utf-8") if src_file.is_file() else ""
        after = proposal.content
        if not after.strip() or after == before:
            raise ValueError("Thay đổi prompt rỗng hoặc không đổi")
    elif kind == "add_skill":
        if not re.fullmatch(r"skills/[\w-]+\.md", target):
            raise ValueError("add_skill chỉ được tạo skills/<name>.md")
        if (base_dir / target).exists():
            raise ValueError(f"Skill đã tồn tại: {target}")
        before = ""
        after = proposal.content
        if not after.strip():
            raise ValueError("Nội dung skill rỗng")
    elif kind == "add_memory":
        if target != "memory.jsonl":
            raise ValueError("add_memory chỉ được sửa memory.jsonl")
        src_file = base_dir / target
        before = src_file.read_text(encoding="utf-8") if src_file.is_file() else ""
        addition = proposal.content.strip()
        if not addition:
            raise ValueError("Nội dung memory rỗng")
        prefix = before if (not before or before.endswith("\n")) else before + "\n"
        after = prefix + addition + "\n"
        if after == before:
            raise ValueError("Thay đổi memory rỗng")
    else:
        raise ValueError(f"Loại thay đổi không hợp lệ: {kind}")

    shutil.copytree(base_dir, out_dir)
    atomic_text(out_dir / target, after)
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
