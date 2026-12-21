from time import perf_counter, sleep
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
import tiktoken
from openai import (
    APIStatusError, APITimeoutError, RateLimitError,
)
from pydantic import ValidationError
from src.APIs.groq import GroqAPI
from src.APIs.nvidia import NVIDIA_URL, NvidiaAPI
from src.APIs.openrouter import OpenRouterAPI
from src.mcp.client import MCPClient, MCPError
from src.sandbox.result import ExecutionResult
from structures import (
    AttemptResult, MBPPTaskInput, ModelResponse,
)
from structures import SolutionOutput, StepMetrics
r"""Solve a supplied task from the project root with Docker running.

    uv run --env-file .env python -m agent_mbpp \
        --task-file /path/to/mbpp-task.json --output solution.json

See README.md for provider configuration and supported model IDs.
"""
START = perf_counter()
MAX_ATTEMPTS = 10
MAX_RATE_LIMIT_RETRIES = 2
RATE_LIMIT_DELAY_SECONDS = 30
INPUT_TOKEN_LIMIT = 6000
OUTPUT_TOKEN_LIMIT = 1500
TASK_TIME_LIMIT_SECONDS = 120.0
RESULT_WRITE_MARGIN_SECONDS = 1.0
API_TIMEOUT_SECONDS = 30.0
ERROR_COLOR = "\033[31m"
WARNING_COLOR = "\033[33m"
RESET_COLOR = "\033[0m"
SYSTEM_PROMPT = (
    "Implement the requested function correctly, including edge cases. "
    "Prefer a simple, efficient solution. "
    "Return one fenced Python block as your text response. The runner "
    "executes it locally in a persistent sandbox. Write run_tests and "
    "final_answer as normal "
    "Python calls inside that block. Do not emit API tool calls.\n\n"
    "The sandbox already defines run_tests and final_answer. "
    "Never redefine them "
    "and put the requested function only inside the string code. "
    "Keep the solution short, with no comments or docstrings.\n\n"
    "When public tests are available, every response that writes or revises a "
    "solution must assign the complete source to code and end the same Python "
    "block with print(run_tests(code)).\n"
    "Example testing step:\n"
    "```python\ncode = 'def add(a, b): return a + b'\n"
    "print(run_tests(code))\n```\n\n"
    "If the task is ambiguous or has an important edge case, you may add "
    "a new test case that the public tests do not cover. Pass it as a list "
    "of assertion "
    "strings using the optional test_list argument:\n"
    "```python\n"
    "print(run_tests(code, test_list=[\"assert add(-2, 1) == -1\"]))\n```\n"
    "Passing test_list= runs only those assertions. If public tests are "
    "available, run run_tests(code) separately on the exact code you "
    "intend to submit.\n\n"
    "Never call run_tests and final_answer in the same response.\n"
    "After calling run_tests, end your response and wait for the test "
    "observation. "
    "If the tests fail, update code and retest. "
    "Once the public tests pass, reuse the existing code variable from the "
    "persistent "
    "sandbox. Do not rewrite, redefine, or reassign the tested solution. "
    "Your entire next response is:\n"
    "```python\nfinal_answer(code)\n```\n"
    "Pass the source string to final_answer, never the function object. "
    "If there are no public tests, you may skip the public test step."
)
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
                 task: MBPPTaskInput,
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
        self.system_prompt = SYSTEM_PROMPT

    @staticmethod
    def extract_code(text: str) -> tuple[str, str]:
        code = text.strip()
        feedback = ""
        opening = re.search(
            r"^[ \t]*```(?:python|py)?[ \t]*\r?$",
            code, re.MULTILINE | re.IGNORECASE,
        )
        if opening:
            block = code[opening.end():]
            closing = re.search(
                r"^[ \t]*```(?:<end_code>)?[ \t]*\r?$", block, re.MULTILINE,
            )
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
            return "", (
                f"No valid Python code found ({error.msg}). "
                "Return executable Python code."
            )

        if not tree.body:
            return "", "No executable Python code found in the response."
        return code, feedback

    @staticmethod
    def load_task(task_file: str) -> MBPPTaskInput:
        try:
            with open(task_file, encoding="utf-8") as file:
                return MBPPTaskInput.model_validate(json.load(file))
        except FileNotFoundError as error:
            raise SystemExit(f"Task file '{task_file}' not found.") from error
        except json.JSONDecodeError as error:
            raise SystemExit(
                f"Task file '{task_file}' is not a valid JSON file."
            ) from error
        except ValidationError as error:
            raise SystemExit(
                f"Task file '{task_file}' does not conform to the expected "
                f"structure: {error}"
            ) from error
        except OSError as error:
            raise SystemExit(
                f"Could not read task file '{task_file}': {error}"
            ) from error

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
        return (
            f"{self.task.task_definition}\n"
            f"{self.task.function_definition}\n"
            f"Public tests: {json.dumps(self.task.test_list)}"
        )

    def request_solution(
        self, prompt: str, metrics: RequestMetrics | None = None,
    ) -> ModelResponse:
        if metrics is None:
            metrics = RequestMetrics()

        remaining_output_tokens = OUTPUT_TOKEN_LIMIT - self.total_output_tokens
        if remaining_output_tokens <= 0:
            raise TokenBudgetError("MBPP output token budget exhausted.")

        remaining_input_tokens = INPUT_TOKEN_LIMIT - self.total_input_tokens
        if remaining_input_tokens <= 0:
            raise TokenBudgetError("MBPP input token budget exhausted.")

        tokenizer = tiktoken.get_encoding("o200k_harmony")
        system_tokens = len(tokenizer.encode_ordinary(self.system_prompt))
        prompt_tokens = system_tokens + len(tokenizer.encode_ordinary(prompt))
        print(
            f"Estimated input tokens: {prompt_tokens}. "
            f"Remaining budget: {remaining_input_tokens}."
        )
        if prompt_tokens > remaining_input_tokens:
            raise TokenBudgetError(
                "Estimated prompt size exceeds the remaining MBPP "
                "input token budget."
            )

        deadline = (
            START + TASK_TIME_LIMIT_SECONDS - RESULT_WRITE_MARGIN_SECONDS
        )
        switched = False
        while True:
            start_time = perf_counter()
            remaining = deadline - start_time
            if remaining <= 0:
                raise TimeoutError("MBPP time budget exhausted.")

            try:
                if switched:
                    metrics.retries += 1
                self.total_requests += 1
                try:
                    response = self.agent.run(
                        prompt,
                        system_prompt=self.system_prompt,
                        max_output_tokens=remaining_output_tokens,
                        timeout=min(API_TIMEOUT_SECONDS, remaining),
                    )
                finally:
                    metrics.request_time_ms += (
                        perf_counter() - start_time
                    ) * 1000
                self.total_input_tokens += response.input_tokens
                self.total_output_tokens += response.output_tokens
                return response
            except APITimeoutError as error:
                if (remaining <= API_TIMEOUT_SECONDS
                        or perf_counter() >= deadline):
                    raise TimeoutError(
                        "MBPP time budget exhausted."
                    ) from error
                raise
            except RateLimitError as e:
                if metrics.retries >= MAX_RATE_LIMIT_RETRIES:
                    raise
                if switched:
                    remaining = deadline - perf_counter()
                    time_to_wait = min(RATE_LIMIT_DELAY_SECONDS, remaining / 3)
                    if time_to_wait < 3:
                        raise TimeoutError(
                            "Not enough time to retry after a rate limit."
                        ) from e
                    print(f"Retrying in {time_to_wait:.1f} seconds...")
                    sleep(time_to_wait)
                if not self.agent.use_first_key():
                    self.agent.use_second_key()
                    print("Switched to second API key due to rate limit.")
                else:
                    print("Switched to first API key due to rate limit.")
                switched = True

    def test_solution(
        self, code: str, execution: SandboxExecution, sandbox: Sandbox,
    ) -> ExecutionResult:
        deadline = (
            START + TASK_TIME_LIMIT_SECONDS - RESULT_WRITE_MARGIN_SECONDS
        )
        remaining = deadline - perf_counter()

        if remaining <= 0:
            raise TimeoutError("MBPP time budget exhausted before tests.")

        execution.code = code
        # task_timeout also bounds MCP tool calls, which the sandbox timer
        # excludes.
        result = sandbox.execute(code, timeout=30.0, task_timeout=remaining)
        if result.final_answer is not None:
            source, feedback = self.extract_code(result.final_answer)
            result.final_answer = source or None
            if not source:
                result.error = (
                    "Invalid submission. Pass the complete Python source "
                    "as a string to final_answer(code). "
                    "Do not pass the function object. " + feedback
                )
        execution.output = result.to_observation()

        if perf_counter() >= deadline:
            raise TimeoutError("MBPP time budget exhausted during tests.")

        return result

    def run_attempt(
        self, attempt: int, prompt: str, sandbox: Sandbox,
    ) -> AttemptResult:
        answer = solution = output = parsing_feedback = ""
        input_tokens = output_tokens = 0
        requests_before = self.total_requests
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
            if self.total_input_tokens > INPUT_TOKEN_LIMIT:
                raise TokenBudgetError("Input token budget exceeded.")
            if self.total_output_tokens > OUTPUT_TOKEN_LIMIT:
                raise TokenBudgetError("Output token budget exceeded.")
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
                error, (RateLimitError, TimeoutError, TokenBudgetError)
            ) or (
                isinstance(error, APIStatusError)
                and error.status_code in {400, 401, 402, 403, 404, 413, 422}
            )

        if self.total_requests > requests_before:
            self.steps.append(StepMetrics(
                step=len(self.steps) + 1,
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
        return AttemptResult(
            passed, answer, solution, output, stop, completed, parsing_feedback
        )

    def build_result(
        self, passed: bool, solution: str, output: str,
    ) -> SolutionOutput:
        return SolutionOutput(
            task_id=str(self.task.task_id),
            benchmark="mbpp",
            success=passed,
            solution=solution,
            iterations=len(self.steps),
            total_requests=self.total_requests,
            total_input_tokens=self.total_input_tokens,
            total_output_tokens=self.total_output_tokens,
            total_time_seconds=perf_counter() - START,
            steps=self.steps,
            system_prompt=self.system_prompt if self.total_requests else "",
            error=None if passed else output,
        )

    def agent_cycle(self) -> SolutionOutput:
        base_prompt = self.build_prompt()
        observations: list[str] = []
        solution = output = ""
        passed = False
        with Sandbox(mcp=self.mcp) as sandbox:
            self.system_prompt = SYSTEM_PROMPT + "\n\n" + sandbox.manual()
            for attempt in range(1, self.max_iterations + 1):
                prompt = "\n\n".join([base_prompt, *observations])
                result = self.run_attempt(attempt, prompt, sandbox)
                if result.solution:
                    solution = result.solution
                passed, output = result.passed, result.output
                if result.completed and not passed:
                    code = (
                        self.steps[-1].sandbox_input
                        or "No Python block was executed."
                    )
                    observation = (
                        f"Previous Python block:\n{code}\n\n"
                        f"Observation:\n{output}"
                    )
                    if result.parsing_feedback:
                        observation = (
                            f"{result.parsing_feedback}\n{observation}"
                        )
                    observations.append(observation)
                if result.stop:
                    break
                if passed:
                    print("Solution submitted.")
                    print(solution)
                    break
                if attempt == self.max_iterations:
                    print_diagnostic("Max attempts reached. Exiting.")

        return self.build_result(passed, solution, output)


def main():
    parser = MBPPArgumentParser()
    parser.add_argument(
        "--task-file", required=True, help="Path to the MBPP task JSON file"
    )
    parser.add_argument(
        "--output", required=True, help="Path to the output JSON file"
    )
    parser.add_argument(
        "--max-iterations", "--max_iterations", type=int,
        default=MAX_ATTEMPTS, help="Maximum number of attempts (1-10)"
    )
    parser.add_argument(
        "--model-name", default="openai/gpt-oss-120b", help="Model name"
    )
    parser.add_argument(
        "--provider-url", default="https://api.groq.com/openai/v1",
        help="Provider API URL"
    )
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

    server = Path(__file__).resolve().with_name("mcp_tools_mbpp.py")
    # Build the MCP server command with the current Python
    # and quote paths with spaces.
    deadline = START + TASK_TIME_LIMIT_SECONDS - RESULT_WRITE_MARGIN_SECONDS
    command = shlex.join([sys.executable, str(server),
                          "--task-file", args.task_file,
                          "--task-deadline", str(deadline)])
    # MCP reads the command from stdin and starts the server,
    # then the client connects to it.
    client = MCPClient.stdio(command)
    runner = MBPPRunner(smith, task, client, args.max_iterations)
    try:
        with client:
            output = runner.agent_cycle()
            # Save before closing MCP: stopping the server can take seconds.
            MBPPRunner.save_solution(args.output, output)
    except MCPError as error:
        print_diagnostic(f"MCP failure: {error}")
        output = runner.build_result(False, "", str(error))
        MBPPRunner.save_solution(args.output, output)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as error:
        if isinstance(error.code, str):
            print_diagnostic(error.code)
            raise SystemExit(1) from None
        raise
