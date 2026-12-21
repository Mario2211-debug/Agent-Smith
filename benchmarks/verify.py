"""Verify the published archive offline, without executing model-generated code."""

import csv
import hashlib
import json
from itertools import combinations
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
FULL_POOL = ("inkling", "hy4", "glm", "ultra")
MATCHED = (*FULL_POOL, "gpt", "super")


def check(condition: bool, path: str, field: str) -> None:
    if not condition:
        raise ValueError(f"{path}: inconsistent {field}")


def verdicts(folder: Path) -> dict[str, dict[str, str]]:
    records = {}
    text = (folder / "validation.txt").read_text(encoding="utf-8")
    for block in text.strip().split("\n\n"):
        path, *lines = block.splitlines()
        check(path not in records, path, "duplicate validation record")
        records[path] = dict(line.split(": ", 1) for line in lines if ": " in line)
    return records


def read_trace(folder: Path, path: str, digest: str, benchmark: str) -> dict:
    raw = (folder / path).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == digest, path, "SHA-256")
    run = json.loads(raw)
    check(run["benchmark"] == benchmark, path, "benchmark")
    check(run["task_id"] == Path(path).parent.name, path, "task ID")
    steps = run["steps"]
    check(len(steps) == run["iterations"], path, "step count")
    for number, step in enumerate(steps, 1):
        check(step["step"] == number, path, "step order")
        for field in ("llm_output", "sandbox_input", "sandbox_output"):
            check(field in step, path, field)
    for field in ("input_tokens", "output_tokens"):
        check(sum(s[field] for s in steps) == run["total_" + field], path, field)
    return run


def print_exam_draws(groups: dict) -> None:
    """Recombine recorded outcomes without treating draws as independent runs."""
    pool = sorted(groups[FULL_POOL[0]])
    check(len(pool) == 6, "runs.csv", "exam pool size")
    draws = list(combinations(pool, 3))
    print("Three-task draws (at least two solves), min / median / max seconds")
    times = {}
    for name in FULL_POOL:
        runs = groups[name]
        check(set(pool) == runs.keys(), name, "full pool task and prompt hashes")
        passed = sum(sum(runs[t]["overall"] == "PASSED" for t in draw) >= 2 for draw in draws)
        wall = [sum(float(runs[t]["total_time_seconds"]) for t in draw) for draw in draws]
        times[name] = wall
        print(
            f"{name:8} {passed:2}/{len(draws)}  "
            f"{min(wall):8.2f} / {median(wall):8.2f} / {max(wall):8.2f}"
        )
    savings = [h - i for h, i in zip(times["hy4"], times["inkling"])]
    print(f"Smallest Inkling saving over HY4: {min(savings):.2f} seconds")


def verify_row(row: dict[str, str], result: dict[str, str]) -> None:
    path = row["trace"]
    run = read_trace(ROOT, path, row["solution_sha256"], "swebench")
    steps = run["steps"]
    check(run["task_id"] == row["instance_id"], path, "instance")
    check(run["timestamp"] == row["timestamp"], path, "timestamp")
    prompt = hashlib.sha256(run["system_prompt"].encode()).hexdigest()
    check(prompt == row["system_prompt_sha256"], path, "prompt")
    for field in ("model_name", "api_url"):
        check(all(s[field] == row[field] for s in steps), path, field)
    for field in ("iterations", "total_requests", "total_input_tokens", "total_output_tokens"):
        check(run[field] == int(row[field]), path, field)
    check(run["total_time_seconds"] == float(row["total_time_seconds"]), path, "wall time")
    check(sum(s["retries"] for s in steps) == int(row["retries"]), path, "retries")
    usage = sum(bool(s["input_tokens"] or s["output_tokens"]) for s in steps)
    check(usage == int(row["responses_with_usage"]), path, "metered responses")
    elapsed = sum(s["request_time_ms"] for s in steps)
    check(abs(elapsed - float(row["sum_request_time_ms"])) < 0.0001, path, "request time")
    check(result["Metrics"] == row["metrics"] == "VALID", path, "metrics verdict")
    check(result["Correctness"] == result["Overall"] == row["overall"], path, "verdict")


def verify_swebench() -> None:
    with (ROOT / "runs.csv").open(newline="", encoding="utf-8") as index:
        rows = list(csv.DictReader(index))
    records = verdicts(ROOT)
    paths = {r["trace"] for r in rows}
    check(len(paths) == len(rows) == 61, "runs.csv", "unique trace count")
    check(paths == records.keys(), "validation.txt", "trace set")
    groups = {name: {} for name in MATCHED}
    models, providers = set(), set()
    for row in rows:
        path = row["trace"]
        verify_row(row, records[path])
        group = path.split("/")[0]
        if group in groups:
            key = (row["instance_id"], row["task_sha256"], row["system_prompt_sha256"])
            groups[group][key] = row
            models.add(row["model_name"])
            providers.add(row["api_url"])
        if group == "inkling":
            log = (ROOT / path).with_name("regression.txt").read_text(encoding="utf-8")
            check("END_before=1" in log and "END_after=0" in log, path, "regression replay")
    for name, group in groups.items():
        check(len({r["model_name"] for r in group.values()}) == 1, name, "model")
    shared = set.intersection(*(set(group) for group in groups.values()))
    counts = len(models), len(providers), len(shared)
    check(counts == (6, 3, 3), "runs.csv", "matched comparison")
    print(
        f"SWE-bench: {len(rows)} traces verified. {len(models)} models across "
        f"{len(providers)} providers share {len(shared)} tasks."
    )
    print_exam_draws(groups)


def verify_mbpp() -> None:
    folder = ROOT / "mbpp"
    records = verdicts(folder)
    check(len(records) == 5, "mbpp/validation.txt", "sample size")
    for path, result in records.items():
        read_trace(folder, path, result["SHA-256"], "mbpp")
        check(result["Correctness"] == result["Overall"] == "PASSED", path, "verdict")
        check(result["Metrics"] == "VALID", path, "metrics verdict")
    print(f"MBPP: {len(records)} traces verified.")


if __name__ == "__main__":
    verify_swebench()
    verify_mbpp()
