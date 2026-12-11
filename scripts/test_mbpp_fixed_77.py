"""Run the MBPP exam with task 77 and four randomly selected test tasks."""

# Run from the project root:
# python3 scripts/test_mbpp_fixed_77.py

import json
import os
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]
MOULINETTE = REPO / "moulinette"
FIXED_TASK = 77
MODEL = "openai/gpt-oss-120b"
PROVIDER = "https://api.groq.com/openai/v1"


def main() -> int:
    dataset = MOULINETTE / "moulinette/mbpp/data/sanitized_tasks.json"
    tasks = json.loads(dataset.read_text())
    pool = [task["task_id"] for task in tasks if task["split"] == "test"]
    if FIXED_TASK not in pool:
        raise SystemExit(f"Task {FIXED_TASK} is missing from the MBPP test split.")
    pool.remove(FIXED_TASK)
    selected = [FIXED_TASK, *random.sample(pool, 4)]
    print(f"Task IDs: {selected}", flush=True)

    exam = (REPO / "exams/exam_mbpp.sh").read_text()
    project_line = 'PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"'
    dump_line = '    uv run moulinette_eval dump mbpp --output "$TEMP_TASK"'
    if exam.count(project_line) != 1 or exam.count(dump_line) != 1:
        raise SystemExit("The MBPP exam script changed. Update the temporary wrapper.")

    task_ids = " ".join(map(str, selected))
    exam = exam.replace(project_line, 'PROJECT_DIR="$STUDENT_PATH"')
    exam = exam.replace(
        dump_line,
        f"    SELECTED_TASKS=({task_ids})\n"
        '    uv run moulinette_eval dump mbpp --task-id "${SELECTED_TASKS[$((i - 1))]}" --output "$TEMP_TASK"',
    )

    env = os.environ.copy()
    if not env.get("DOCKER_HOST"):
        env["DOCKER_HOST"] = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
            cwd=REPO, text=True,
        ).strip()

    with TemporaryDirectory(prefix="mbpp-fixed-77-") as directory:
        temporary = Path(directory)
        run_suffix = temporary.name.removeprefix("mbpp-fixed-77-")
        exam = exam.replace(
            "evaluations/mbpp/$DATETIME", f"evaluations/mbpp/fixed-77_$DATETIME-{run_suffix}",
        )
        script = temporary / "exam_mbpp_fixed.sh"
        script.write_text(exam)
        result = subprocess.run(
            ["bash", str(script), "--student-path", str(REPO),
             "--moulinette-path", str(MOULINETTE), "--env-file", str(REPO / ".env"),
             "--model-name", MODEL, "--provider-url", PROVIDER],
            cwd=REPO, env=env,
        )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
