# Agent Smith — Identified issues

## Submission

- [x] **1. Project documentation.** The [English README](README.md) covers setup, architecture, the agent loop, sandbox, tools, results and AI use.
- [x] **2. Benchmark evidence.** The [report](BENCHMARK_REPORT.md) compares six models across three providers on three shared SWE-bench tasks. Run `python3 benchmarks/verify.py` to check the [archive](benchmarks/) offline.

## Agents and providers

3. **Code extraction supports a limited range of formats.** The [MBPP](agent_mbpp.py#L156) and [SWE-bench](agent_swebench.py#L245) extractors rejected the XML, JSON/Hermes, and ReAct examples. MBPP also rejected a Python block with `<end_code>` immediately after the closing Markdown fence. [Project specification, p. 10](AgentSmith.pdf#page=11)

## Linux execution and metrics

4. **A slow Docker startup can end a SWE-bench task before the first model request.** The [MCP client](src/mcp/client.py#L76) waits 30 seconds for a server that [starts the task container before serving requests](mcp_tools_swebench.py#L130). The Django 11066 exam run ended with zero requests during a cold start. On Linux, the same cached image exposed all nine tools immediately under normal conditions. Adding a 38-second delay to Docker startup reproduced the connection failure with zero iterations. Allow image preparation to use the remaining task budget and report the startup error. [Evaluation rubric, p. 8](<Intra Projects Agent Smith Edit.pdf#page=8>)

5. **An MCP call can overrun the overall task deadline in both agents.** The [sandbox](src/sandbox/sandbox.py#L114) correctly pauses its own timer during tool calls. [MBPP](agent_mbpp.py#L291) and [SWE-bench](agent_swebench.py#L331) check the task deadline only after the call returns. With two seconds left on simulated task clocks, a three-second MBPP `run_tests` call returned at 121.04 seconds and a SWE-bench `run_command` call returned at 901.02 seconds. The external examiner can kill the agent before it writes `solution.json`. Enforce the task deadline independently of the sandbox timer. [Project specification, p. 33](AgentSmith.pdf#page=34)

6. **SWE-bench can spend the entire output budget generating fictional tool observations.** The [agent](agent_swebench.py#L294) offers the full remaining budget to each request. The [OpenRouter client](src/APIs/openrouter.py#L40) sends no stop sequence for `<end_code>`. In the Linux run with `nvidia/nemotron-3.5-lightning:free`, scikit-learn 13439 produced 53 `Observation:` sections in its first response and used all 10,000 output tokens. Django 11066 spent its remaining 9,925 tokens in the second response. Both continued past the delimiter and neither submitted a patch. Stop generation at the delimiter and reserve tokens for subsequent steps. [Project specification, p. 27](AgentSmith.pdf#page=28)
