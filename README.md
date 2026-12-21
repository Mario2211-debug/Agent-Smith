*This project has been created as part of the 42 curriculum by rumontei, mafonso.*

# Agent Smith

[Instructions](#instructions) · [Architecture](#system-architecture) · [Agent loop](#agent-loop) · [Sandbox](#sandbox-design) · [Tools](#tool-implementation) · [Results](#benchmark-results-and-analysis) · [Resources](#resources)

## Description

Agent Smith is a Python coding agent that solves programming tasks by executing code, observing the result and revising its approach. The model writes a Python block for each action. A persistent interpreter executes the block and exposes task-specific tools through the Model Context Protocol (MCP).

| Benchmark | Starting point | What the agent submits |
| --- | --- | --- |
| [MBPP](agent_mbpp.py) | A problem, a function signature and public assertions | Python source implementing the function |
| [SWE-bench Verified](agent_swebench.py) | An issue description, optional hints and a repository in Docker | A Git diff against the task checkout |

Each run produces a JSON trace that records the model's response, executed code, tool output and resource use. A separate evaluator, the [Moulinette](moulinette/README.md), checks correctness and metrics.

**Explore a run without an API key.** Open [MBPP task 93](benchmarks/mbpp/93/solution.json) to see a model recover from an empty response, test a function and submit it. For a repository repair, follow the [Pipeline trace](benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json) and compare the [tests before and after the patch](benchmarks/inkling/scikit-learn__scikit-learn-13439/regression.txt). The [benchmark report](BENCHMARK_REPORT.md) explains how these measurements informed model selection.

## Instructions

Run the commands from the repository root on Linux or macOS. Install Git and [uv](https://docs.astral.sh/uv/) first. The agent requires Python 3.10. The evaluator has its own environment and lockfile.

| What you want to do | Additional requirements |
| --- | --- |
| Inspect the saved results | Run `python3 benchmarks/verify.py` with Python 3.10 or later. No credentials or Docker required. |
| Run the standalone sandbox | Install the agent environment in step 1. |
| Run MBPP | Start Docker on **both Linux and macOS**. The test tool uses `python:3.11-slim`. |
| Run SWE-bench | Start Docker with support for `linux/amd64` images and enough disk space for the task repositories. |

### 1. Install and check the sandbox

```bash
uv python install 3.10
uv sync --locked
uv sync --locked --project moulinette
uv run sandbox sandbox_template.json -c 'import math; print(math.factorial(6))'
```

The last command should print `720`. It requires no API key. To try several blocks in the same interpreter, run `uv run sandbox sandbox_template.json` without `-c`.

### 2. Configure a provider

Use free-tier access with billing disabled. Each provider requires **two distinct keys**. Create a private, shell-compatible `.env` file in the project root and fill in only the pairs you need. The default commands below use Groq for MBPP and NVIDIA for SWE-bench.

```dotenv
GROQ_API_KEY1=
GROQ_API_KEY2=
NVIDIA_API_KEY1=
NVIDIA_API_KEY2=
```

Keep `.env` out of Git. The commands use `uv run --env-file .env`. If you have already exported the variables, omit that option. On a rate limit (HTTP 429), the agent switches keys and can retry up to twice within the remaining time. An HTTP 402 response ends the run.

| Provider URL | Accepted model IDs | Environment variables |
| --- | --- | --- |
| `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b` (MBPP default), `openai/gpt-oss-20b` | `GROQ_API_KEY1`, `GROQ_API_KEY2` |
| `https://integrate.api.nvidia.com/v1` | `thinkingmachines/inkling-2-mini` (SWE-bench default) | `NVIDIA_API_KEY1`, `NVIDIA_API_KEY2` |
| `https://openrouter.ai/api/v1` | `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3-ultra-550b-a55b:free` | `OPENROUTER_API_KEY1`, `OPENROUTER_API_KEY2` |

Both entry points check the model and URL against their `MODELS` dictionaries. Provider availability can change. To use NVIDIA for MBPP, replace the agent invocation in step 3 with this command after dumping the task.

```bash
uv run --env-file .env python -m agent_mbpp \
  --task-file "$work/task.json" --output "$work/solution.json" \
  --model-name thinkingmachines/inkling-2-mini --provider-url https://integrate.api.nvidia.com/v1
```

### 3. Solve and validate an MBPP task

Task 407 asks for the next larger number that can be formed by rearranging the input digits. Check that the Docker daemon is reachable and pull the test image before starting the timed run. Each example uses a fresh directory to preserve previous traces.

```bash
docker info
docker pull python:3.11-slim
work=$(mktemp -d)
uv run --project moulinette moulinette_eval dump mbpp \
  --task-id 407 --output "$work/task.json"
uv run --env-file .env python -m agent_mbpp \
  --task-file "$work/task.json" --output "$work/solution.json"
uv run --project moulinette moulinette_eval validate mbpp \
  "$work/task.json" "$work/solution.json"
uv run --project moulinette moulinette_eval display "$work/solution.json"
```

Look for **Overall: PASSED** in the validation output. The agent's `success` field indicates that it submitted an answer. Public assertions alone cannot establish that the answer passes the evaluator.

### 4. Solve and validate a SWE-bench issue

This example asks the agent to add length support to a scikit-learn pipeline. The dump may download dataset metadata. Docker images can be large, so pull the image before starting the timed agent run.

```bash
work=$(mktemp -d)
uv run --project moulinette moulinette_eval dump swebench \
  --task-id scikit-learn__scikit-learn-13439 --output "$work/task.json"
image=$(uv run python -c 'import json, sys; print(json.load(open(sys.argv[1]))["docker_image"])' "$work/task.json")
docker pull --platform linux/amd64 "$image"
uv run --env-file .env python -m agent_swebench \
  --task-file "$work/task.json" --output "$work/solution.json"
uv run --project moulinette moulinette_eval validate swebench \
  "$work/task.json" "$work/solution.json"
```

Both agents start their own MCP server over standard input and output. Use `--max-iterations N` to shorten a run. Model calls consume provider quota, and repeated runs can produce different patches.

### 5. Inspect a saved run or run the exam scripts

To check a recorded trace without making model calls or running the repository tests, use the metrics validator.

```bash
trace="$PWD/benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json"
uv run --project moulinette moulinette_eval validate_metrics swebench "$trace"
uv run --project moulinette moulinette_eval display "$trace"
```

The [exam scripts](exams/) check the sandbox, draw five MBPP tasks and draw three SWE-bench tasks. Run each command separately. The two agent exams use the configured providers and require at least **4/5 MBPP** and **2/3 SWE-bench** passes. The anti-cheat scan flags matches for review.

> **Before the SWE-bench exam**, use an idle Docker environment. The script cleans up running containers whose image names match `sweb.eval`. This can interrupt another evaluation on the same daemon.

```bash
bash exams/exam_sandbox.sh --student-path . --moulinette-path moulinette --env-file .env
bash exams/exam_mbpp.sh --student-path . --moulinette-path moulinette --env-file .env
bash exams/exam_swebench.sh --student-path . --moulinette-path moulinette --env-file .env
bash exams/exam_anticheat.sh --student-path .
```

On macOS, if Docker Desktop works in the terminal but the evaluator cannot find its socket, check whether `$HOME/.docker/run/docker.sock` exists and set `DOCKER_HOST` accordingly. The exam scripts also use GNU command-line tools such as `timeout` and `mktemp`. With Homebrew Coreutils installed, adjust `PATH` for that shell.

```bash
export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"
# With GNU Coreutils installed through Homebrew
export PATH="$(brew --prefix coreutils)/libexec/gnubin:$PATH"
```

## System architecture

```mermaid
flowchart TD
    T[Task JSON] --> A[Benchmark runner]
    A <--> L[Provider API]
    A -->|Python block| W[Persistent sandbox worker]
    W -->|Output, error or final answer| A
    W <-->|JSON lines| B[Host tool bridge]
    B <-->|MCP over stdio| M[Task server]
    M --> P[MBPP test container]
    M --> D[SWE-bench Docker checkout]
    A --> S[Solution JSON]
    T --> V[Moulinette]
    S --> V
```

| Component | Responsibility |
| --- | --- |
| [agent_mbpp.py](agent_mbpp.py) and [agent_swebench.py](agent_swebench.py) | Parse arguments, build task prompts, manage attempts and save results |
| [structures.py](structures.py) | Define Pydantic contracts for tasks, sandbox configuration, steps and solutions |
| [src/APIs](src/APIs/) | Handle provider credentials, requests and token usage |
| [src/sandbox](src/sandbox/) | Manage the interpreter, execution limits, output capture and tool bridge |
| [src/mcp](src/mcp/) and [src/tools](src/tools/) | Discover tool schemas, transport requests and implement operations |
| [moulinette](moulinette/) | Generate task files and independently grade submissions via its CLI |

## Agent loop

1. **Prepare the task.** Validate the JSON, select the provider, start the matching MCP server and open one sandbox for the task.
2. **Ask for one action.** Combine the task with prior code blocks and observations. The model can refer to variables created in earlier steps.
3. **Extract and execute.** Parse the model's Python block. A missing or malformed block produces feedback. Valid code can call tools and print results for the next turn.
4. **Record the step.** Save the raw response, executed code, sandbox output, endpoint, model, timing, retries and token usage. A retry can add requests within one iteration.
5. **Submit or continue.** MBPP expects a source string in `final_answer(code)`. SWE-bench expects `final_answer(get_patch())` with a diff starting with `diff --git `. Failed attempts feed observations back into the next prompt until submission, a terminal error or a budget limit.

| Per-task limit | MBPP | SWE-bench |
| --- | ---: | ---: |
| Iterations | 10 | 30 |
| Input tokens | 6,000 | 300,000 |
| Output tokens | 1,500 | 10,000 |
| Wall time | 120 s | 900 s |
| Individual API timeout | 30 s | 150 s |

The agents sum the provider's input and output usage across requests, including reasoning tokens counted in reported output. Previous observations remain in context, so rereading a file can increase the input cost of every subsequent step. The evaluator also enforces a wall-clock deadline when launching an agent with `run-agent`.

## Sandbox design

The [host](src/sandbox/sandbox.py) starts a separate Python interpreter in isolated mode. The [worker](src/sandbox/worker.py) keeps a namespace across executions and communicates with the host over a JSON-lines channel. A timeout or worker crash can discard that state.

- The [guard](src/sandbox/guard.py) checks the syntax tree, restricts builtins and imports, and uses Python audit hooks to limit file access, subprocesses and sockets.
- The worker applies resource limits where the OS supports them. Memory enforcement can vary by platform. The interpreter and its guard share the host operating system.
- The [sample configuration](sandbox_template.json) allows selected standard-library modules and the directories `/testbed` and `/tmp/agent`. It sets 30 seconds and 512 MB per execution, with 10,000 characters for printed output and 20,000 per tool result.
- The host pauses the worker timer during MCP calls. Tool latency still contributes to task wall time. The standalone CLI accepts a configuration file. The two agent runners construct the sandbox with its defaults.
- The [bridge](src/sandbox/bridge.py) forwards calls to the MCP server outside the worker. **Only connect trusted servers and use trusted task files.** Tool permissions depend on the executor. In particular, SWE-bench local mode can run shell commands on the host.

## Tool implementation

The sandbox discovers tools from MCP schemas and exposes them as Python functions. `final_answer` belongs to the sandbox itself. The standalone CLI can generate a manual from a connected server or invoke its tools directly.

```bash
server="python exams/sandbox_tests/simple_mcp_server.py --stdio"
uv run sandbox --mcp-stdio "$server" --manual sandbox_template.json
uv run sandbox --mcp-stdio "$server" sandbox_template.json -c 'print(add(2, 3))'
```

For streamable HTTP, start `uv run python mcp_tools_mbpp.py --http --port 8000` in one terminal and run `uv run sandbox --mcp-server http://127.0.0.1:8000/mcp --manual sandbox_template.json` in another. Supply `--task-file` to the server to load public tests.

### MBPP

[mcp_tools_mbpp.py](mcp_tools_mbpp.py) exposes the `mbpp://task` resource, the `solve_mbpp` prompt and `run_tests(code, test_list=None)`. The [test runner](src/tools/mbpp.py) loads imports and candidate source, then reports each assertion separately. The model can supply extra assertions. It should print the report and submit the tested source in a later step.

On **Linux and macOS**, the tool sends the candidate, imports and assertions over stdin to a disposable `python:3.11-slim` Docker container. It disables networking, limits memory to 256 MiB and sets a 10-second timeout on the test process. Python 3.11 runs inside the container. The host agent still uses Python 3.10.

### SWE-bench

[mcp_tools_swebench.py](mcp_tools_swebench.py) normally starts a container from the task's `docker_image` and works under `/testbed`. It registers cleanup for containers it creates, including on SIGTERM. After an abrupt interruption, check `docker ps -a --filter name=agent-smith-` for leftovers. An existing container can also be supplied with `--container`.

| Tools | Behavior |
| --- | --- |
| `list_files`, `read_file` | Filter paths and read a selected line range to keep observations short |
| `search_code`, `search_function_or_class_definition_in_code`, `find_references` | Locate matching text, definitions and uses before editing |
| `edit_file` | Require one exact match, reject Python syntax errors and report new Pyflakes warnings |
| `run_command` | Run a command in the selected workspace and return output and exit status |
| `run_tests` | Execute the task's evaluation script and return the tail of its output |
| `get_patch` | Collect the working-tree diff using Git with file mode changes ignored |

Read the test summary before submitting. A script can end with a successful cleanup command even when an earlier test failed. The independent validator checks the submitted patch.

## Benchmark results and analysis

### MBPP

In a five-task run on 12 December 2026, GPT-OSS 120B on Groq passed **5/5** correctness and metrics checks. Tasks 224, 274, 279 and 399 took two iterations each. Task 93 took three. The run averaged **2.2 iterations**, **1,168 input tokens** and **134 output tokens** per task, rounded to whole tokens.

| Task | Function | Steps | Input tokens | Output tokens | Wall time |
| --- | --- | ---: | ---: | ---: | ---: |
| [93](benchmarks/mbpp/93/solution.json) | `power` | 3 | 1,548 | 117 | 2.78 s |
| [224](benchmarks/mbpp/224/solution.json) | `count_Set_Bits` | 2 | 1,021 | 97 | 3.14 s |
| [274](benchmarks/mbpp/274/solution.json) | `even_binomial_Coeff_Sum` | 2 | 1,067 | 208 | 2.72 s |
| [279](benchmarks/mbpp/279/solution.json) | `is_num_decagonal` | 2 | 1,020 | 140 | 2.46 s |
| [399](benchmarks/mbpp/399/solution.json) | `bitwise_xor` | 2 | 1,186 | 110 | 3.18 s |

Task 93 spent its first request on an empty response. The next step ran both public tests and the third submitted the same code. The [five validation records](benchmarks/mbpp/validation.txt) describe one draw. The exam selects a fresh sample each time.

### SWE-bench Verified

The [benchmark report](BENCHMARK_REPORT.md) covers eight models, three providers and six instances. The table below compares only the six models with runs on the same three issues, [Django](benchmarks/inkling/django__django-11066/solution.json), [Pipeline](benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json) and [SymPy coth](benchmarks/inkling/sympy__sympy-13480/solution.json). Steps, tokens and wall time are **totals across the three runs**, including failures.

| Model | Provider | Passed | Steps | Input tokens | Output tokens | Wall time |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Inkling 2 Mini | NVIDIA | 3/3 | 32 | 191,089 | 2,943 | 82.15 s |
| HY4 Flash | OpenRouter | 3/3 | 20 | 83,269 | 1,663 | 92.29 s |
| GLM-5.3 Flash | NVIDIA | 3/3 | 22 | 56,813 | 1,480 | 771.27 s |
| Nemotron 3 Ultra | OpenRouter | 1/3 | 57 | 269,109 | 14,253 | 561.64 s |
| GPT-OSS 120B | Groq | 1/3 | 26 | 85,964 | 3,028 | 249.82 s |
| Nemotron 3.5 Super VL | OpenRouter | 0/3 | 6 | 5,535 | 30,000 | 196.55 s |

**Why Inkling is the default.** Inkling, HY4 and GLM also passed all six tasks in the extended comparison. Inkling finished the six in about 199 seconds, ahead of HY4 at 266 and GLM at 1,931. GLM used the fewest input tokens on the shared three. Inkling spent 127,371 input tokens on Pipeline alone, where it repeatedly read overlapping source ranges.

**What affected the scores.** Two Groq runs ended with HTTP 429 responses. Super VL exhausted the output budget on all three tasks. In a separate [hints experiment](BENCHMARK_REPORT.md#ablations), removing hints left all three Inkling patches identical but raised total input usage by 63.1%.

The comparison combines historical sessions with different provider conditions and agent revisions. Some models are no longer accepted by the CLI. See the [run index](benchmarks/runs.csv), [validation records](benchmarks/validation.txt) and [verification procedure](BENCHMARK_REPORT.md#verification) for the evidence behind the results.

## Resources

- [42 project subject](AgentSmith.pdf) and [Moulinette guide](moulinette/README.md) for the assignment, task formats and grading workflow.
- [MBPP paper](https://arxiv.org/abs/2108.07732) and [SWE-bench paper](https://arxiv.org/abs/2310.06770) for the design of the two benchmarks.
- [ReAct](https://arxiv.org/abs/2210.03629) for the reasoning, action and observation cycle.
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for tools, resources, prompts and transports.
- [Python audit hooks](https://docs.python.org/3/library/sys.html#sys.addaudithook) and [Docker run](https://docs.docker.com/engine/containers/run/) for the execution boundaries.

### Use of AI

At runtime, language models generate the Python actions, interpret test feedback and propose solutions. The Python runners manage execution, budgets and trace collection. The Moulinette grades submissions independently.

During development, AI assistance helped diagnose provider errors, review token accounting in both agents, investigate execution timeouts and test the MBPP Docker runner. For the documentation, Codex compared the subject and evaluation sheet with the implementation, checked CLI examples, aggregated archived results and wrote the [offline verification script](benchmarks/verify.py).
