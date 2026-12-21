*This project has been created as part of the 42 curriculum by rumontei, mafonso.*

# Agent Smith

[Instructions](#instructions) · [Architecture](#system-architecture) · [Agent loop](#agent-loop) · [Sandbox](#sandbox-design) · [Tools](#tool-implementation) · [Benchmark report](BENCHMARK_REPORT.md) · [Resources](#resources)

## Description

Agent Smith is a Python coding agent that solves programming tasks by executing code, observing the result and revising its approach. The model writes a Python block for each action. A persistent interpreter executes the block and exposes task-specific tools through the Model Context Protocol (MCP).

| Benchmark | Starting point | What the agent submits |
| --- | --- | --- |
| [MBPP](agent_mbpp.py) | A problem, a function signature and public assertions | Python source implementing the function |
| [SWE-bench Verified](agent_swebench.py) | An issue description, optional hints and a repository in Docker | A Git diff against the task checkout |

Each run produces a JSON trace that records the model's response, executed code, tool output and resource use. A separate evaluator, the Moulinette, checks correctness and metrics.

## Instructions

Run the commands from the repository root on Linux or macOS. Install Git and [uv](https://docs.astral.sh/uv/) first. The agent requires Python 3.10.

| What you want to do | Additional requirements |
| --- | --- |
| Run the standalone sandbox | Install the agent environment in step 1. |
| Run MBPP | Start Docker on **both Linux and macOS**. The test tool uses `python:3.11-slim`. |
| Run SWE-bench | Start Docker with support for `linux/amd64` images and enough disk space for the task repositories. |

### 1. Install and check the sandbox

```bash
uv python install 3.10
uv sync --locked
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

Both agents check the model and URL against their `MODELS` dictionaries. To change providers, pass `--model-name` and `--provider-url` together using a pair from the table. Model availability and quotas depend on the provider.

### 3. Run MBPP

The following example creates a small task in a temporary directory. The agent starts the MBPP tool server automatically. Pull the Docker image before starting the timed run.

```bash
docker info
docker pull python:3.11-slim
work=$(mktemp -d)
cat > "$work/task.json" <<'JSON'
{
  "task_id": 1,
  "task_definition": "Return the sum of the squares of the integers in nums.",
  "function_definition": "def sum_squares(nums):",
  "test_imports": [],
  "test_list": ["assert sum_squares([]) == 0", "assert sum_squares([-2, 3]) == 13"]
}
JSON
uv run --env-file .env python -m agent_mbpp \
  --task-file "$work/task.json" --output "$work/solution.json"
```

To use NVIDIA for this example, append `--model-name thinkingmachines/inkling-2-mini --provider-url https://integrate.api.nvidia.com/v1` to the agent command.

### 4. Run SWE-bench

Obtain a SWE-bench task JSON from the external evaluator and set `task` to its path. The file identifies the repository image and contains the problem statement and evaluation script. See [the task schemas](structures.py) for the complete input format.

```bash
task=/path/to/swebench-task.json
work=$(mktemp -d)
image=$(uv run python -c 'import json, sys; print(json.load(open(sys.argv[1]))["docker_image"])' "$task")
docker pull --platform linux/amd64 "$image"
uv run --env-file .env python -m agent_swebench \
  --task-file "$task" --output "$work/solution.json"
```

### 5. Inspect a submission

After either example, inspect the trace from the same shell.

```bash
uv run python -m json.tool "$work/solution.json"
```

The `success` flag indicates that the agent submitted an answer. Use the external Moulinette with the original task and solution files to check correctness and metrics. The evaluator is distributed separately.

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
| External Moulinette | Generate task files and independently grade submissions via its CLI |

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
server="python mcp_tools_mbpp.py"
uv run sandbox --mcp-stdio "$server" --manual sandbox_template.json
uv run sandbox --mcp-stdio "$server" sandbox_template.json -c 'print(run_tests("def square(x): return x * x", ["assert square(3) == 9"]))'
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

## Resources

- [42 project subject](AgentSmith.pdf) for the assignment, task formats and grading workflow.
- [MBPP paper](https://arxiv.org/abs/2108.07732) and [SWE-bench paper](https://arxiv.org/abs/2310.06770) for the design of the two benchmarks.
- [ReAct](https://arxiv.org/abs/2210.03629) for the reasoning, action and observation cycle.
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for tools, resources, prompts and transports.
- [Python audit hooks](https://docs.python.org/3/library/sys.html#sys.addaudithook) and [Docker run](https://docs.docker.com/engine/containers/run/) for the execution boundaries.

### Use of AI

At runtime, language models generate the Python actions, interpret test feedback and propose solutions. The Python runners manage execution, budgets and trace collection. The Moulinette grades submissions independently.

During development, AI assistance helped diagnose provider errors, review token accounting in both agents, investigate execution timeouts and test the MBPP Docker runner. Codex also helped check the CLI examples and document the architecture and task formats.
