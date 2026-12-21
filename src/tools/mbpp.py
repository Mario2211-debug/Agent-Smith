"""MBPP tool: run a candidate solution against assert-based tests.

The candidate runs in a Docker container with a timeout and a memory limit.
Each assertion is executed on its own so the report says exactly which
tests fail and, for ``assert a == b`` tests, what value was produced.
"""

import json
import subprocess
from time import perf_counter
from typing import List, Optional
from uuid import uuid4

DOCKER_IMAGE = "python:3.11-slim"
PULL_TIMEOUT_SECONDS = 60
TIMEOUT_SECONDS = 10
MEMORY_LIMIT_BYTES = 256 * 1024 * 1024

# Runner executed in the child process. It receives a JSON payload on stdin.
_RUNNER = r'''
import ast, json, sys
data = json.loads(sys.stdin.read())
ns = {}
try:
    exec("\n".join(data["imports"] + [data["code"]]), ns)
except BaseException as e:
    print(json.dumps([["ERROR", "solution failed to load: %s: %s"
                       % (type(e).__name__, e)]]))
    sys.exit(0)
report = []
for test in data["tests"]:
    try:
        exec(test, ns)
        report.append(["PASS", test])
    except AssertionError:
        detail = ""
        node = ast.parse(test).body[0]
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
            try:
                got = eval(
                    compile(ast.Expression(node.test.left), "t", "eval"), ns)
                detail = " -> got %r" % (got,)
            except BaseException:
                pass
        report.append(["FAIL", test + detail])
    except BaseException as e:
        report.append(["FAIL", "%s -> %s: %s" % (test, type(e).__name__, e)])
print(json.dumps(report))
'''


def _timeout(limit: float, deadline: Optional[float]) -> float:
    if deadline is None:
        return limit
    remaining = deadline - perf_counter()
    if remaining <= 0:
        raise TimeoutError("MBPP task time budget exhausted.")
    return min(limit, remaining)


def ensure_docker_image(deadline: Optional[float] = None) -> None:
    """Prepare the image outside the candidate's execution timeout."""
    cached = subprocess.run(
        ["docker", "image", "ls", "-q", DOCKER_IMAGE],
        capture_output=True, text=True, check=True,
        timeout=_timeout(5, deadline))
    if not cached.stdout.strip():
        subprocess.run(
            ["docker", "pull", DOCKER_IMAGE], capture_output=True, text=True,
            check=True, timeout=_timeout(PULL_TIMEOUT_SECONDS, deadline))


def _run_candidate(
    payload: str, timeout: float,
) -> subprocess.CompletedProcess[str]:
    options = dict(input=payload, capture_output=True, text=True,
                   timeout=timeout)
    name = f"agent-smith-mbpp-{uuid4().hex}"
    try:
        return subprocess.run(
            ["docker", "run", "--pull=never", "--rm", "-i", "--name", name,
             "--network", "none", "--memory", str(MEMORY_LIMIT_BYTES),
             "--memory-swap", str(MEMORY_LIMIT_BYTES), DOCKER_IMAGE,
             "python", "-I", "-c", _RUNNER], **options)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True,
                       timeout=5)
        raise


def run_mbpp_tests(code: str, tests: List[str],
                   imports: Optional[List[str]] = None, *,
                   deadline: Optional[float] = None) -> str:
    """Run ``code`` against ``tests`` and return a readable report."""
    if not tests:
        return "Error: no tests to run (the task has no public tests)."
    payload = json.dumps({"code": code, "tests": tests,
                          "imports": imports or []})
    try:
        ensure_docker_image(deadline)
        done = _run_candidate(payload, _timeout(TIMEOUT_SECONDS, deadline))
    except subprocess.TimeoutExpired as error:
        phase = {"image": "image lookup", "pull": "image download",
                 "run": "test execution",
                 "rm": "container cleanup"}[error.cmd[1]]
        return (
            f"FAILED: Docker {phase} timed out after {error.timeout:.2f} "
            "seconds."
        )
    except subprocess.CalledProcessError as error:
        return (
            f"FAILED: Docker image preparation failed.\n{error.stderr[-2000:]}"
        )
    except OSError as error:
        return f"FAILED: {error}"
    if done.returncode == 125:
        return (
            "FAILED: Docker could not start the container.\n"
            f"{done.stderr[-2000:]}"
        )
    try:
        report = json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return f"FAILED: the test process crashed.\n{done.stderr[-2000:]}"
    return format_report(report)


def format_report(report: List[List[str]]) -> str:
    """Return a JSON string with the success flag and test report."""
    passed = sum(1 for status, _ in report if status == "PASS")
    success = passed == len(report)
    if success:
        output = f"All {passed} tests passed."
    else:
        lines = [f"FAILED: {passed}/{len(report)} tests passed."]
        lines.extend(f"{status}: {text}" for status, text in report)
        output = "\n".join(lines)
    return json.dumps({"success": success, "output": output})
