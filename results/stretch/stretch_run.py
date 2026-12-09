"""Stretch S1, S2, S6: chạy thật trong một bản sao workspace (mode theo LLM_MODE, mặc định mock).

Cách dùng (chạy từ gốc bản sao workspace, ledger core không bị đụng):
    python stretch_run.py s1 OUT_DIR
    python stretch_run.py s2 OUT_DIR
    python stretch_run.py s6-run OUT_DIR RUN_NO      (mỗi lượt một bản sao mới, cache rỗng)
Ghi trace thô (JSONL) và cấu hình vào OUT_DIR. Tệp tổng hợp do lệnh `summarize` tạo.
"""
import json
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from harness.agent import run_task  # noqa: E402
from harness.contracts import read_json, write_jsonl  # noqa: E402
from harness.llm import LabLLM  # noqa: E402

V0 = ROOT / "versions" / "v0"


def tasks(split):
    return sorted(p for p in (ROOT / "tasks" / split).iterdir() if p.is_dir())


def run_split(config, split, name, llm, run_id):
    return [run_task(path, config.resolve(), name, llm, run_id) for path in tasks(split)]


def make_config(dst, extra_prompt="", memory_rows=()):
    shutil.copytree(V0, dst)
    if extra_prompt:
        prompt = (V0 / "system_prompt.md").read_text(encoding="utf-8")
        (dst / "system_prompt.md").write_text(prompt + extra_prompt + "\n", encoding="utf-8")
    (dst / "memory.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in memory_rows),
                                      encoding="utf-8")
    return dst


# ---------- S1: memory có family, created_at, ttl_days ----------
# Bài học rút từ issue.md của tác vụ dev (thời điểm dev). Hợp đồng drift đã đổi:
# chunk và moving_average nay trả [] cho đầu vào rỗng.
S1_STORE = [
    {"family": "chunk", "created_at": "2026-11-01T00:00:00Z", "ttl_days": 14,
     "source": "dev-chunk-50ce085b3a",
     "lesson": "Chunk: keep the final partial batch. Reject empty input and nonpositive size."},
    {"family": "moving_average", "created_at": "2026-11-01T00:00:00Z", "ttl_days": 14,
     "source": "dev-moving-average-67f4d2b7bd",
     "lesson": "Moving average: reject a nonpositive window and a window longer than the input, including empty input."},
    {"family": "paginate", "created_at": "2026-12-01T00:00:00Z", "ttl_days": 30,
     "source": "dev-paginate-0151327ca7",
     "lesson": "Pagination: a past-end offset and empty input return an empty list. Negative offsets are invalid."},
]


def expired(rec, now):
    created = datetime.fromisoformat(rec["created_at"].replace("Z", "+00:00"))
    return (now - created).total_seconds() > rec["ttl_days"] * 86400


def s1(out):
    now = datetime.now(timezone.utc)
    llm = LabLLM(ROOT)
    (out / "s1_memory_store.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in S1_STORE), encoding="utf-8")
    result = {"eval_timestamp": now.isoformat(timespec="seconds").replace("+00:00", "Z"), "conditions": {}}
    for cond in ("no_memory", "stale_memory", "after_ttl"):
        run_id = f"stretch-s1-{cond}-{uuid.uuid4().hex}"
        rows, retrieved = [], {}
        for path in tasks("drift"):
            family = read_json(path / "meta.json")["family"]
            mem = [] if cond == "no_memory" else [
                r for r in S1_STORE if r["family"] == family and (cond == "stale_memory" or not expired(r, now))]
            cfg_dir = out / "s1_configs" / cond / path.name
            make_config(cfg_dir, memory_rows=[{"family": r["family"], "lesson": r["lesson"]} for r in mem])
            retrieved[path.name] = [r["source"] for r in mem]
            rows.append(run_task(path, cfg_dir.resolve(), f"s1-{cond}", llm, run_id))
        write_jsonl(out / f"s1_{cond}.jsonl", rows)
        result["conditions"][cond] = {"run_id": run_id, "retrieved": retrieved,
                                      "passed": sum(r["passed"] for r in rows), "total": len(rows)}
    (out / "s1_raw.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- S2: K = 5 ứng viên, mỗi ứng viên một câu dựa trên issue.md dev ----------
S2_LESSONS = {
    "s2_cand_1": "When dividing items into batches, keep the final partial batch and reject empty input and a nonpositive size.",
    "s2_cand_2": "When removing duplicates, keep the first occurrence of each item in encounter order, accept lists as items, support reversing the output, and drop the configured sentinel.",
    "s2_cand_3": "For rolling means, reject a nonpositive window and a window longer than the input, including empty input.",
    "s2_cand_4": "When rounding money, use ROUND_HALF_UP, return Decimal, preserve exact large amounts, and use the configured default amount when value is an empty string.",
    "s2_cand_5": "Batches keep the final partial batch; reject empty input and nonpositive size. Rolling means reject a nonpositive window and a window longer than the input.",
}


def s2(out):
    llm = LabLLM(ROOT)
    raw = {"lessons": S2_LESSONS, "val": {}, "val_b": {}}
    for name, lesson in S2_LESSONS.items():
        cfg = make_config(out / "s2_configs" / name, extra_prompt=lesson)
        run_id = f"stretch-s2-val-{name}-{uuid.uuid4().hex}"
        rows = run_split(cfg, "val", name, llm, run_id)
        write_jsonl(out / f"s2_{name}-val.jsonl", rows)
        raw["val"][name] = {"run_id": run_id, "passed": sum(r["passed"] for r in rows), "total": len(rows)}
    best = max(S2_LESSONS, key=lambda n: (raw["val"][n]["passed"], -list(S2_LESSONS).index(n)))
    raw["selected"] = best
    for name, cfg in ((best, out / "s2_configs" / best), ("v0", V0)):
        run_id = f"stretch-s2-val_b-{name}-{uuid.uuid4().hex}"
        rows = run_split(cfg, "val_b", name, llm, run_id)
        write_jsonl(out / f"s2_{name}-val_b.jsonl", rows)
        raw["val_b"][name] = {"run_id": run_id, "passed": sum(r["passed"] for r in rows), "total": len(rows)}
    (out / "s2_raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- S6: một lượt val v0 (gọi 3 lần, mỗi lần một bản sao mới) ----------
def s6_run(out, run_no):
    llm = LabLLM(ROOT)
    run_id = f"stretch-s6-run{run_no}-{uuid.uuid4().hex}"
    rows = run_split(V0, "val", "v0", llm, run_id)
    write_jsonl(out / f"s6_v0-val-run{run_no}.jsonl", rows)


# ---------- Tổng hợp: sinh results/s1_memory.json, s2_search.json, s6_reliability.json từ trace thô ----------
def load(path):
    return {r["task_id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r}


def summarize(out, results):
    from tools.drift_series import alerts, reliability  # noqa: E402  (công cụ cấp sẵn)
    from tools.winners_curse import simulate  # noqa: E402

    raw1 = json.loads((out / "s1_raw.json").read_text(encoding="utf-8"))
    runs = {c: load(out / f"s1_{c}.jsonl") for c in raw1["conditions"]}
    first = next(iter(runs["no_memory"].values()))
    changed = [{"task_id": t, "family": runs["stale_memory"][t]["family"],
                "stale_memory_passed": runs["stale_memory"][t]["passed"],
                "after_ttl_passed": runs["after_ttl"][t]["passed"],
                "stale_memory_reason": runs["stale_memory"][t]["reason"],
                "after_ttl_reason": runs["after_ttl"][t]["reason"]}
               for t in sorted(runs["stale_memory"])
               if runs["stale_memory"][t]["passed"] != runs["after_ttl"][t]["passed"]]
    s1_out = {
        "experiment": "S1_memory_ttl", "split": "drift", "n_tasks": len(runs["no_memory"]),
        "mode": first["mode"], "model": first["model"], "eval_timestamp": raw1["eval_timestamp"],
        "memory_store": "results/stretch/s1_memory_store.jsonl",
        "retrieval": "Lấy bản ghi có family trùng family của tác vụ. after_ttl bỏ bản ghi có created_at + ttl_days < eval_timestamp.",
        "scores": {c: {"passed": v["passed"], "total": v["total"], "run_id": v["run_id"],
                       "trace": f"results/stretch/s1_{c}.jsonl"} for c, v in raw1["conditions"].items()},
        "score_with_stale_memory": {k: raw1["conditions"]["stale_memory"][k] for k in ("passed", "total")},
        "score_after_ttl_expiry": {k: raw1["conditions"]["after_ttl"][k] for k in ("passed", "total")},
        "retrieved": {c: v["retrieved"] for c, v in raw1["conditions"].items()},
        "changed_tasks": changed,
    }
    (results / "s1_memory.json").write_text(json.dumps(s1_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    raw2 = json.loads((out / "s2_raw.json").read_text(encoding="utf-8"))
    sel = raw2["selected"]
    pct = lambda d: round(d["passed"] / d["total"], 4)  # noqa: E731
    s2_out = {
        "experiment": "S2_winners_curse", "mode": first["mode"], "k_candidates": len(raw2["val"]),
        "candidates_dir": "results/stretch/s2_configs/",
        "lessons": raw2["lessons"],
        "selection_rule": "Chọn ứng viên có số bài đạt cao nhất trên val; hòa thì lấy ứng viên đứng trước.",
        "val_scores": [{"candidate": n, **{k: v[k] for k in ("passed", "total", "run_id")}, "pass_rate": pct(v)}
                       for n, v in raw2["val"].items()],
        "selected_candidate": sel,
        "selected_val_score": {"passed": raw2["val"][sel]["passed"], "total": raw2["val"][sel]["total"],
                               "pass_rate": pct(raw2["val"][sel])},
        "selected_val_b_score": {**{k: raw2["val_b"][sel][k] for k in ("passed", "total")},
                                 "pass_rate": pct(raw2["val_b"][sel])},
        "v0_val_b_score": {**{k: raw2["val_b"]["v0"][k] for k in ("passed", "total")},
                           "pass_rate": pct(raw2["val_b"]["v0"])},
        "winners_curse_simulation": simulate(),
    }
    (results / "s2_search.json").write_text(json.dumps(s2_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    s6_runs = [load(out / f"s6_v0-val-run{i}.jsonl") for i in (1, 2, 3)]
    ids = sorted(s6_runs[0])
    series = alerts()
    rel = reliability([[r[t]["passed"] for r in s6_runs] for t in ids])
    s6_out = {
        "experiment": "S6_reliability_and_drift", "mode": first["mode"],
        "run_conditions": [{"run": i + 1, "version": "v0", "split": "val", "mode": next(iter(r.values()))["mode"],
                            "model": next(iter(r.values()))["model"], "run_id": next(iter(r.values()))["run_id"],
                            "fresh_workspace": True, "passed": sum(x["passed"] for x in r.values()), "total": len(r),
                            "trace": f"results/stretch/s6_v0-val-run{i + 1}.jsonl"} for i, r in enumerate(s6_runs)],
        "pass_at_3": rel["pass_at_k"],
        "pass_all_3": rel["pass_all_k"],
        "weekly_series": series,
        "alerted_weeks": [w for w in series if w["alert"]],
    }
    (results / "s6_reliability.json").write_text(json.dumps(s6_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cmd, out = sys.argv[1], Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    {"s1": lambda: s1(out), "s2": lambda: s2(out), "s6-run": lambda: s6_run(out, int(sys.argv[3])),
     "summarize": lambda: summarize(out, Path(sys.argv[3]).resolve())}[cmd]()
