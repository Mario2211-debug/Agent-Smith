"""Run one batch of the local MBPP dataset with the agent and Moulinette."""

# Run these commands from the project root, one batch at a time.
# python3 scripts/test_mbpp_batches.py --batch 1  # Tasks 1–50
# python3 scripts/test_mbpp_batches.py --batch 2  # Tasks 51–100
# python3 scripts/test_mbpp_batches.py --batch 3  # Tasks 101–150
# python3 scripts/test_mbpp_batches.py --batch 4  # Tasks 151–200
# python3 scripts/test_mbpp_batches.py --batch 5  # Tasks 201–250
# python3 scripts/test_mbpp_batches.py --batch 6  # Tasks 251–300
# python3 scripts/test_mbpp_batches.py --batch 7  # Tasks 301–350
# python3 scripts/test_mbpp_batches.py --batch 8  # Tasks 351–400
# python3 scripts/test_mbpp_batches.py --batch 9  # Tasks 401–427
# These ranges are positions in the sorted list, not MBPP task IDs.

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shlex
import subprocess
from tempfile import mkdtemp

BATCH_SIZE = 50
REPO = Path(__file__).resolve().parents[1]
DATASET = REPO / "moulinette/moulinette/mbpp/data/sanitized_tasks.json"
OUTPUT = REPO / "evaluations/mbpp/batches"
MOULINETTE = ["--project", "moulinette", "moulinette_eval"]
MODEL = "openai/gpt-oss-120b"
PROVIDER = "https://api.groq.com/openai/v1"


def run_logged(command, logfile, env):
    with logfile.open("w") as log:
        return subprocess.run(
            command, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
        ).returncode


def evaluate(task_id, env, run_directory):
    directory = run_directory / str(task_id)
    directory.mkdir()
    result_file = directory / "result.json"

    attempt = Path(mkdtemp(prefix="attempt-", dir=directory))
    task_file = attempt / "task.json"
    solution_file = attempt / "solution.json"
    dump = ["uv", "run", *MOULINETTE, "dump", "mbpp", "--task-id", str(task_id),
            "--output", str(task_file)]
    if run_logged(dump, attempt / "dump.log", env):
        return "dump_error"

    agent = shlex.join([
        "uv", "run", "python", "-m", "agent_mbpp", "--task-file", str(task_file),
        "--output", str(solution_file), "--model-name", MODEL, "--provider-url", PROVIDER,
    ])
    run_agent = ["uv", "run", "--env-file", ".env", *MOULINETTE, "run-agent", "120", agent]
    agent_log = attempt / "agent.log"
    agent_exit = run_logged(run_agent, agent_log, env)

    if agent_exit != 124 and solution_file.exists():
        validate = ["uv", "run", *MOULINETTE, "validate", "mbpp",
                    str(task_file), str(solution_file)]
        validation_log = attempt / "validation.log"
        run_logged(validate, validation_log, env)
        validation = validation_log.read_text()
        if "Overall: PASSED" in validation:
            status = "passed"
        elif "Error code: 402" in agent_log.read_text():
            return "credit_error"
        elif "Overall: FAILED" in validation:
            status = "failed"
        else:
            return "validation_error"
    elif "Error code: 402" in agent_log.read_text():
        return "credit_error"
    else:
        status = "timeout" if agent_exit == 124 else "execution_failed"

    pending = result_file.with_suffix(".tmp")
    pending.write_text(json.dumps({"status": status, "attempt": attempt.name}) + "\n")
    pending.replace(result_file)
    return status


def main():
    tasks = json.loads(DATASET.read_text())
    tasks.sort(key=lambda task: (task["split"] != "test", task["task_id"]))
    batch_count = (len(tasks) + BATCH_SIZE - 1) // BATCH_SIZE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, type=int, choices=range(1, batch_count + 1))
    parser.add_argument("--list", action="store_true", help="List task IDs without running the batch.")
    args = parser.parse_args()
    start = (args.batch - 1) * BATCH_SIZE
    batch = tasks[start:start + BATCH_SIZE]

    if args.list:
        for task in batch:
            print(task["task_id"])
        return 0

    env = os.environ.copy()
    if not env.get("DOCKER_HOST"):
        env["DOCKER_HOST"] = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
            cwd=REPO, text=True,
        ).strip()
    subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                   cwd=REPO, env=env, check=True)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    run_directory = Path(mkdtemp(prefix=f"batch-{args.batch}-", dir=OUTPUT))
    print(f"Logs: {run_directory}", flush=True)

    counts = Counter()
    for index, task in enumerate(batch, start=1):
        task_id = task["task_id"]
        status = evaluate(task_id, env, run_directory)
        print(f"Batch {args.batch} | {index}/{len(batch)} | task {task_id} | {status}", flush=True)
        if status in {"credit_error", "dump_error", "validation_error"}:
            print(f"Batch stopped. See {run_directory / str(task_id)}.")
            return 2
        counts[status] += 1
    print(f"Batch {args.batch} complete. {dict(counts)}. Logs: {run_directory}")
    return int(counts["passed"] != len(batch))


if __name__ == "__main__":
    raise SystemExit(main())
