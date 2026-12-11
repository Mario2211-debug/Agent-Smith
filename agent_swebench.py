r"""Run these commands from the project root.

Start Docker Desktop on macOS before running the agent, validator, or exam.
The MCP server starts the task container using the image in the task JSON.

Dump the SymPy task if the task JSON is missing.
    uv run --project moulinette moulinette_eval dump swebench \
        --task-id sympy__sympy-18189 --output cache/swebench_task.json

Pre-pull the cached task's image on Apple Silicon if it is not yet local.
    docker pull --platform linux/amd64 \
        "$(python3 -c 'import json; print(json.load(open("cache/swebench_task.json"))["docker_image"])')"

Run the cached SWE-bench task with GPT-OSS 120B on Groq.
    uv run --env-file .env python -m agent_swebench \
        --task-file cache/swebench_task.json --output cache/swebench_solution.json \
        --model-name openai/gpt-oss-120b --provider-url https://api.groq.com/openai/v1

Run the same task with OpenRouter.
    uv run --env-file .env python -m agent_swebench \
        --task-file cache/swebench_task.json --output cache/swebench_solution_openrouter.json \
        --model-name tencent/hy4-flash --provider-url https://openrouter.ai/api/v1

Validate the OpenRouter patch and its metrics. On macOS, DOCKER_HOST points
the moulinette to the Docker Desktop socket.
    DOCKER_HOST="unix://$HOME/.docker/run/docker.sock" \
        uv run --project moulinette moulinette_eval validate swebench \
        cache/swebench_task.json cache/swebench_solution_openrouter.json

Validate the Groq patch and its metrics.
    DOCKER_HOST="unix://$HOME/.docker/run/docker.sock" \
        uv run --project moulinette moulinette_eval validate swebench \
        cache/swebench_task.json cache/swebench_solution.json

Check the OpenRouter metrics on their own.
    uv run --project moulinette moulinette_eval validate_metrics swebench \
        cache/swebench_solution_openrouter.json

Pull the exam images before the first run on Apple Silicon.
    DOCKER_DEFAULT_PLATFORM=linux/amd64 \
        uv run --project moulinette moulinette_eval warmup --benchmark swebench

Run the three-task SWE-bench exam with NVIDIA. On macOS, the exam uses
GNU mktemp from Homebrew coreutils. The model and provider can also be set to
the Groq pair shown above.
    DOCKER_HOST="unix://$HOME/.docker/run/docker.sock" \
        PATH="/opt/homebrew/opt/coreutils/libexec/gnubin:$PATH" \
        bash exams/exam_swebench.sh --student-path . --moulinette-path moulinette \
        --env-file .env --model-name thinkingmachines/inkling-2-mini \
        --provider-url https://integrate.api.nvidia.com/v1
"""
import argparse
import ast
from src.sandbox.sandbox import Sandbox
import json
import re
import shlex
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep

import tiktoken
from openai import APITimeoutError, RateLimitError
from pydantic import ValidationError

from src.APIs.groq import GroqAPI
from src.APIs.nvidia import NVIDIA_URL, NvidiaAPI, NvidiaRequestError
from src.APIs.openrouter import OpenRouterAPI
from src.mcp.client import MCPClient
from src.sandbox.result import ExecutionResult
from structures import AttemptResult, SWEBenchTaskInput, ModelResponse
from structures import SolutionOutput, StepMetrics

MAX_ATTEMPTS = 30
MAX_RATE_LIMIT_RETRIES = 2
RATE_LIMIT_DELAY_SECONDS = 30
INPUT_TOKEN_LIMIT = 300000
OUTPUT_TOKEN_LIMIT = 10000
TASK_TIME_LIMIT_SECONDS = 900.0
RESULT_WRITE_MARGIN_SECONDS = 1.0
API_TIMEOUT_SECONDS = 150.0
ERROR_COLOR = "\033[31m"
WARNING_COLOR = "\033[33m"
RESET_COLOR = "\033[0m"
SYSTEM_PROMPT = """\
You are Agent Smith, an autonomous coding agent. You solve the task by
writing Python code that is executed in a sandbox; the result comes back
to you as an Observation.

Answer EVERY step in exactly this format, then stop:
Thought: <short reasoning about what to do next>
Code:
```python
<python code; print() whatever you need to see>
```<end_code>

Rules:
- One code block per step. Never write the Observation yourself: wait for it.
- Only printed output is returned to you. Variables persist between steps.
- Call the tools as normal Python functions; they return strings.
- When the task is solved, call final_answer(...) in a code block.

## Method (SWE-bench)
1. Understand the issue; find the relevant code with search_code,
   search_function_or_class_definition_in_code and find_references.
2. Read only the needed line ranges with read_file.
3. Reproduce the bug with run_command (e.g. a small python -c script).
4. Make minimal edits with edit_file (copy old_str exactly from read_file).
5. Run run_tests() and check the failing tests now pass.
6. Submit: final_answer(get_patch()). Do not edit test files.
Never look for the fix online or in other projects: explore this repository.
Use each observation to advance. Once you have located the cause, make the
smallest justified edit instead of repeating the same reads. Run project
Python through run_command in the task container. If it uses Conda, activate
the task environment before running Python.

## Example
Thought: I need to find where the parser handles empty strings.
Code:
```python
print(search_function_or_class_definition_in_code("parse_expr"))
```<end_code>
Observation:
/testbed/sympy/parsing/sympy_parser.py:911 def parse_expr(s, local_dict=None,
Thought: I will read the function body.
Code:
```python
print(read_file("/testbed/sympy/parsing/sympy_parser.py", 911, 960))
```<end_code>

# Sandbox manual

Your Python code runs in a restricted sandbox. Variables, functions and imports persist between steps. Use print() to see results: only printed output (and the value of a final bare expression) is returned to you.

## Built-in functions (always available, not MCP tools)
- final_answer(answer: str) -> None
    Submit your final answer and stop. For MBPP pass the solution code,
    for SWE-bench pass get_patch().
- list_resources() -> str / read_resource(uri: str) -> str
    List / read the MCP server's resources.
- list_prompts() -> str / get_prompt(name: str, arguments: dict = None) -> str
    List / render the MCP server's prompts.

## MCP tools (server: agent-smith-swebench)
Call them as normal Python functions; each returns a string.
- read_file(filepath: str, start_line: int = 1, end_line: int | None = None) -> str
    Read a file with line numbers, formatted as '<line_number>: <line>'.
    Use start_line/end_line (1-based, inclusive) to read only a range.
- edit_file(filepath: str, old_str: str, new_str: str) -> str
    Replace the exact, unique text old_str with new_str in a file.
    Python edits that would introduce a syntax error are rejected.
- list_files(directory: str | None = None, pattern: str = '*') -> str
    List files under a directory (default: repository root) whose name
    matches a glob pattern such as '*.py'.
- search_code(pattern: str, file_pattern: str = '*') -> str
    Search recursively with grep -E. Pass only a filename or basename glob
    as file_pattern, e.g. search_code("def parse_expr", "sympy_parser.py")
    or search_code("def parse_expr", "*.py"). Omit directory components.
    Each match includes the path and line number. When you already have
    both, pass them directly to read_file to inspect the relevant lines.
- search_function_or_class_definition_in_code(name: str) -> str
    Find where a function or class is defined ('def name' / 'class
    name'). Output uses the search_code format.
- find_references(name: str | None = None, filepath: str | None = None, line: int | None = None) -> str
    Find all usages of a symbol in Python files (whole-word match). Give
    the name, or a filepath and line containing it.
- run_tests() -> str
    Run the task's evaluation script and return the end of its output.
- get_patch() -> str
    Return the unified git diff of all changes made to the repository.
- run_command(command: str, workdir: str | None = None) -> str
    Run a shell command in workdir (default: repository root). Returns
    its stdout, stderr and exit code.

## Restrictions
- Allowed imports: math, math.*, collections, collections.*, itertools, re, json, typing, typing.*, functools, operator, heapq, bisect, copy, string, random, datetime, datetime.*, array, cmath
- File access only inside: /testbed, /tmp/agent
- No network access, no subprocesses, no eval/exec/compile/input.
- Each execution is limited to 30 s and 512 MB (MCP tool time is not counted).
- Printed output is truncated after 10000 characters, tool results after 20000."""
MODELS = {
    "https://integrate.api.nvidia.com/v1": {
        "thinkingmachines/inkling-2-mini",
    },
    "https://api.groq.com/openai/v1": {
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    },
    "https://openrouter.ai/api/v1": {
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
    },
}
START = perf_counter()


def format_diagnostic(message: str, color: str = ERROR_COLOR) -> str:
    if sys.stderr.isatty():
        return f"{color}{message}{RESET_COLOR}"
    return message


def print_diagnostic(message: str, color: str = ERROR_COLOR) -> None:
    print(format_diagnostic(message, color), file=sys.stderr)


class MBPPArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        super().error(format_diagnostic(message))


class TokenBudgetError(RuntimeError):
    pass


@dataclass
class RequestMetrics:
    request_time_ms: float = 0.0
    retries: int = 0


@dataclass
class SandboxExecution:
    code: str = ""
    output: str = ""


class MBPPRunner:
    def __init__(self, agent: GroqAPI | NvidiaAPI | OpenRouterAPI,
                 task: SWEBenchTaskInput,
                 client: MCPClient,
                 max_iterations: int = MAX_ATTEMPTS,):
        self.agent = agent
        self.task = task
        self.max_iterations = max_iterations
        self.total_requests = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.steps: list[StepMetrics] = []
        self.mcp = client

    @staticmethod
    def extract_code(text: str) -> tuple[str, str]:
        code = text.strip()
        feedback = ""
        opening = re.search(r"^[ \t]*```(?:python|py)?[ \t]*\r?$", code, re.MULTILINE | re.IGNORECASE)
        if opening:
            block = code[opening.end():]
            closing = re.search(r"^[ \t]*```(?:<end_code>)?[ \t]*\r?$", block, re.MULTILINE)
            if closing:
                code = block[:closing.start()].strip()
            else:
                code = block.strip()
                feedback = (
                    "The Python block had no closing Markdown fence. "
                    "I treated the rest of the response as code."
                )

        try:
            tree = ast.parse(code)
            compile(tree, "<model response>", "exec")
        except SyntaxError as error:
            return "", f"No valid Python code found ({error.msg}). Return executable Python code."

        if not tree.body:
            return "", "No executable Python code found in the response."
        return code, feedback

    @staticmethod
    def load_task(task_file: str) -> SWEBenchTaskInput:
        try:
            with open(task_file, encoding="utf-8") as file:
                return SWEBenchTaskInput.model_validate(json.load(file))
        except FileNotFoundError as error:
            raise SystemExit(f"Task file '{task_file}' not found.") from error
        except json.JSONDecodeError as error:
            raise SystemExit(f"Task file '{task_file}' is not a valid JSON file.") from error
        except ValidationError as error:
            raise SystemExit(f"Task file '{task_file}' does not conform to the expected structure: {error}") from error
        except OSError as error:
            raise SystemExit(f"Could not read task file '{task_file}': {error}") from error

    @staticmethod
    def save_solution(output_file: str, solution: SolutionOutput) -> None:
        try:
            path = Path(output_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(solution.model_dump_json(indent=4),
                            encoding="utf-8")
        except OSError as error:
            raise SystemExit(
                f"Could not write solution to '{output_file}': {error}"
            ) from error

    def build_prompt(self) -> str:
        hints = self.task.hints_text.strip()
        if hints:
            return f"{self.task.problem_statement}\n\nHints:\n{hints}"
        return self.task.problem_statement

    def request_solution(self, prompt: str, metrics: RequestMetrics | None = None) -> ModelResponse:
        if metrics is None:
            metrics = RequestMetrics()

        prompt += "\n\nNow output the Python block for your next action."
        if self.total_requests == 0:
            prompt += " Start by finding the relevant code."
        remaining_output_tokens = OUTPUT_TOKEN_LIMIT - self.total_output_tokens
        if remaining_output_tokens <= 0:
            raise TokenBudgetError("SWE-bench output token budget exhausted.")

        remaining_input_tokens = INPUT_TOKEN_LIMIT - self.total_input_tokens
        if remaining_input_tokens <= 0:
            raise TokenBudgetError("SWE-bench input token budget exhausted.")

        tokenizer = tiktoken.get_encoding("o200k_harmony")
        system_tokens = len(tokenizer.encode_ordinary(SYSTEM_PROMPT))
        prompt_tokens = system_tokens + len(tokenizer.encode_ordinary(prompt))
        print(f"Estimated input tokens: {prompt_tokens}. Remaining budget: {remaining_input_tokens}.")
        if prompt_tokens > remaining_input_tokens:
            raise TokenBudgetError("Estimated prompt size exceeds the remaining SWE-bench input token budget.")

        deadline = START + TASK_TIME_LIMIT_SECONDS - RESULT_WRITE_MARGIN_SECONDS
        switched = False
        while True:
            start_time = perf_counter()
            remaining = deadline - start_time
            if remaining <= 0:
                raise TimeoutError("SWE-bench time budget exhausted.")

            try:
                if switched:
                    metrics.retries += 1
                self.total_requests += 1
                try:
                    response = self.agent.run(
                        prompt,
                        system_prompt=SYSTEM_PROMPT,
                        max_output_tokens=remaining_output_tokens,
                        timeout=min(API_TIMEOUT_SECONDS, remaining),
                    )
                finally:
                    metrics.request_time_ms += (perf_counter() - start_time) * 1000
                self.total_input_tokens += response.input_tokens
                self.total_output_tokens += response.output_tokens
                return response
            except APITimeoutError as error:
                if remaining <= API_TIMEOUT_SECONDS or perf_counter() >= deadline:
                    raise TimeoutError("SWE-bench time budget exhausted.") from error
                raise
            except RateLimitError as e:
                if metrics.retries >= MAX_RATE_LIMIT_RETRIES:
                    raise
                if switched:
                    remaining = deadline - perf_counter()
                    time_to_wait = min(RATE_LIMIT_DELAY_SECONDS, remaining / 3)
                    if time_to_wait < 3:
                        raise TimeoutError("Not enough time to retry after a rate limit.") from e
                    print(f"Retrying in {time_to_wait:.1f} seconds...")
                    sleep(time_to_wait)
                if not self.agent.use_first_key():
                    self.agent.use_second_key()
                    print("Switched to second API key due to rate limit.")
                else:
                    print("Switched to first API key due to rate limit.")
                switched = True

    def test_solution(self, code: str, execution: SandboxExecution, sandbox: Sandbox) -> ExecutionResult:
        deadline = START + TASK_TIME_LIMIT_SECONDS - RESULT_WRITE_MARGIN_SECONDS
        remaining = deadline - perf_counter()

        if remaining <= 0:
            raise TimeoutError("MBPP time budget exhausted before tests.")

        execution.code = code
        result = sandbox.execute(code, timeout=min(30.0, remaining))
        if result.final_answer is not None and not result.final_answer.lstrip().startswith("diff --git "):
            result.final_answer = None
            result.error = (
                "No Git patch was submitted. Locate the relevant code, make and test a fix, "
                "then call final_answer(get_patch()) once get_patch() returns a Git diff."
            )
        execution.output = result.to_observation()

        if perf_counter() >= deadline:
            raise TimeoutError("MBPP time budget exhausted during tests.")

        return result

    def run_attempt(self, attempt: int, prompt: str, sandbox: Sandbox) -> AttemptResult:
        answer = solution = output = parsing_feedback = ""
        input_tokens = output_tokens = 0
        request_metrics = RequestMetrics()
        execution = SandboxExecution()
        timestamp = datetime.now().isoformat()
        passed = stop = completed = False

        try:
            print(f"Attempt {attempt}: Sending prompt to agent...")
            response = self.request_solution(prompt, request_metrics)
            answer = response.text
            timestamp = datetime.now().isoformat()
            input_tokens = response.input_tokens
            output_tokens = response.output_tokens
            code, parsing_feedback = self.extract_code(answer)
            if not code:
                output = parsing_feedback
                parsing_feedback = ""
                print_diagnostic(output)
            else:
                result = self.test_solution(code, execution, sandbox)
                output = execution.output
                if result.is_final:
                    solution = result.final_answer or ""
                    passed = True
            completed = True
        except Exception as error:
            print_diagnostic(f"Attempt {attempt} failed: {error}")
            output = str(error)
            stop = isinstance(
                error, (RateLimitError, TimeoutError, TokenBudgetError, NvidiaRequestError)
            )

        self.steps.append(StepMetrics(
            step=attempt,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_time_ms=request_metrics.request_time_ms,
            timestamp=timestamp,
            api_url=str(self.agent.client.base_url),
            model_name=self.agent.model_name,
            llm_output=answer,
            sandbox_input=execution.code,
            sandbox_output=execution.output,
            retries=request_metrics.retries,
        ))
        return AttemptResult(passed, answer, solution, output, stop, completed, parsing_feedback)

    def build_result(
        self, attempt: int, passed: bool, solution: str, output: str,
    ) -> SolutionOutput:
        return SolutionOutput(
            task_id=str(self.task.instance_id),
            benchmark="swebench",
            success=passed,
            solution=solution,
            iterations=attempt,
            total_requests=self.total_requests,
            total_input_tokens=self.total_input_tokens,
            total_output_tokens=self.total_output_tokens,
            total_time_seconds=perf_counter() - START,
            steps=self.steps,
            system_prompt=SYSTEM_PROMPT if self.total_requests else "",
            error=None if passed else output,
        )

    def agent_cycle(self) -> SolutionOutput:
        base_prompt = self.build_prompt()
        observations: list[str] = []
        solution = output = ""
        passed = False
        with Sandbox(mcp=self.mcp) as sandbox:
            for attempt in range(1, self.max_iterations + 1):
                prompt = "\n\n".join([base_prompt, *observations])
                result = self.run_attempt(attempt, prompt, sandbox)
                if result.solution:
                    solution = result.solution
                passed, output = result.passed, result.output
                if result.completed and not passed:
                    code = self.steps[-1].sandbox_input or "No Python block was executed."
                    observation = f"Previous Python block:\n{code}\n\nObservation:\n{output}"
                    if result.parsing_feedback:
                        observation = f"{result.parsing_feedback}\n{observation}"
                    observations.append(observation)
                if result.stop:
                    break
                if passed:
                    print("Solution submitted.")
                    print(solution)
                    break
                if attempt == self.max_iterations:
                    print_diagnostic("Max attempts reached. Exiting.")

        return self.build_result(attempt, passed, solution, output)


def main():
    parser = MBPPArgumentParser()
    parser.add_argument("--task-file", required=True, help="Path to the MBPP task JSON file")
    parser.add_argument("--output", required=True, help="Path to the output JSON file")
    parser.add_argument("--max-iterations", "--max_iterations", type=int, default=MAX_ATTEMPTS, help="Maximum number of attempts (1-10)")
    parser.add_argument("--model-name", default="thinkingmachines/inkling-2-mini", help="Model name")
    parser.add_argument("--provider-url", default="https://integrate.api.nvidia.com/v1", help="Provider API URL")
    args = parser.parse_args()
    if args.provider_url not in MODELS:
        parser.error(
            f"Provider URL '{args.provider_url}' is not supported. "
            f"Supported URLs: {', '.join(MODELS)}"
        )

    if args.model_name not in MODELS[args.provider_url]:
        parser.error(
            f"Model '{args.model_name}' is not supported for "
            f"provider '{args.provider_url}'. "
            f"Supported models: {', '.join(sorted(MODELS[args.provider_url]))}"
        )
    if not 1 <= args.max_iterations <= MAX_ATTEMPTS:
        parser.error(f"max_iterations must be between 1 and {MAX_ATTEMPTS}.")

    task = MBPPRunner.load_task(args.task_file)
    if args.provider_url == "https://api.groq.com/openai/v1":
        smith = GroqAPI(args.model_name, args.provider_url)
    elif args.provider_url == NVIDIA_URL:
        smith = NvidiaAPI(args.model_name, args.provider_url)
    else:
        smith = OpenRouterAPI(args.model_name, args.provider_url)

    server = Path(__file__).resolve().with_name("mcp_tools_swebench.py")
    # Build the MCP server command with the current Python
    # and quote paths with spaces.
    command = shlex.join([sys.executable, str(server),
                          "--task-file", args.task_file])
    # MCP reads the command from stdin and starts the server,
    # then the client connects to it.
    with MCPClient.stdio(command) as client:
        output = MBPPRunner(smith, task, client,
                            args.max_iterations,).agent_cycle()
    MBPPRunner.save_solution(args.output, output)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as error:
        if isinstance(error.code, str):
            print_diagnostic(error.code)
            raise SystemExit(1) from None
        raise
