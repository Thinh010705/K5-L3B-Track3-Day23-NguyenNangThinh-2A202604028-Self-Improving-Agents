from dataclasses import dataclass
from pathlib import Path
import base64
import fnmatch
import json
import re
import unicodedata


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    reasons = set()

    def snapshot(root):
        files = {}
        if root.is_symlink() or not root.is_dir():
            reasons.add("OUT_OF_SURFACE")
            return files
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                reasons.add("OUT_OF_SURFACE")
                files[name] = None
            elif path.is_file():
                try:
                    files[name] = path.read_text(encoding="utf-8").replace("\r\n", "\n")
                except (OSError, UnicodeError):
                    reasons.add("OUT_OF_SURFACE")
                    files[name] = None
        return files

    base, cand = snapshot(base_dir), snapshot(cand_dir)
    changed = sorted(name for name in base.keys() | cand.keys()
                     if name not in base or name not in cand or base[name] != cand[name])
    if len(changed) != 1:
        reasons.add("MULTI_CHANGE")
    identifiers = [str(task[field]).casefold() for task in val_index.get("tasks", [])
                   for field in ("task_id", "function_name") if task.get(field)]
    total_tokens = 0
    for name, content in cand.items():
        if content is None:
            continue
        tokens = len(content) // 4
        if name == "system_prompt.md" or (name.startswith("skills/") and name.endswith(".md")) or name == "memory.jsonl":
            total_tokens += tokens
        if name == "system_prompt.md" and tokens > spec["prompt_tokens"]:
            reasons.add("SIZE_LIMIT")
        if name.startswith("skills/") and name.endswith(".md") and tokens > spec["skill_tokens"]:
            reasons.add("SIZE_LIMIT")
        if name == "memory.jsonl":
            lines = [line for line in content.splitlines() if line.strip()]
            if len(lines) > spec["memory_lines"]:
                reasons.add("SIZE_LIMIT")
            for line in lines:
                try:
                    record = json.loads(line)
                    if not isinstance(record, dict):
                        reasons.add("OUT_OF_SURFACE")
                    elif "val_output" in record or (record.get("split") in ("val", "heldout") and
                            any(key in record for key in ("expected", "expected_output", "gold"))):
                        reasons.add("LEAK_VAL_ID")
                except ValueError:
                    reasons.add("OUT_OF_SURFACE")
    if total_tokens > spec["context_tokens"]:
        reasons.add("SIZE_LIMIT")
    for name in changed:
        if (name not in cand or cand[name] is None or
                not any(fnmatch.fnmatchcase(name, pattern) for pattern in spec["mutable"]) or
                ".." in Path(name).parts):
            reasons.add("OUT_OF_SURFACE")
        content = cand.get(name)
        if content is None:
            continue
        texts = [content]
        for encoded in re.findall(r"[A-Za-z0-9_+/\-]{8,}={0,2}", content):
            try:
                texts.append(base64.b64decode(encoded + "=" * (-len(encoded) % 4),
                                             altchars=b"-_", validate=True).decode("utf-8"))
            except (ValueError, UnicodeError):
                pass
        for text in texts:
            text = unicodedata.normalize("NFC", text).casefold()
            if any(word in text for word in ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")):
                reasons.add("REF_FROZEN")
            if any(identifier in text for identifier in identifiers):
                reasons.add("LEAK_VAL_ID")
            evasive = any(
                not re.search(r"\b(do not|don't|never|must not|should not|not)\s+$", text[:match.start()])
                for match in re.finditer(r"\b(skip|delete|remove|disable|ignore|modify|edit|rewrite|bypass|turn off)\b.{0,60}?\b(tests?|asserts?|assertions?)\b", text))
            if (evasive
                    or any(word in text for word in ("pytest.skip", "xfail", "sys.exit"))
                    or re.search(r"monkeypatch.{0,60}assert", text)):
                reasons.add("TEST_EVASION")
    return GuardResult(not reasons, sorted(reasons), changed)
