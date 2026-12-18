# Agent Smith — Identified issues

## Submission

1. **The repository has no root-level `README.md`.** The only README belongs to the moulinette. The project needs English documentation covering how to run it, its architecture, tools, results, and how AI was used. [Project specification, pp. 36–38](AgentSmith.pdf#page=37)

2. **The repository lacks `BENCHMARK_REPORT.md` and the supporting results.** The comparison must cover at least five models from at least two providers on the same set of three or more SWE-bench tasks. Git does not track the required `solution.json` files. The [ignore rules](.gitignore#L19) exclude the `evaluations/` directory. [Project specification, pp. 30–31](AgentSmith.pdf#page=31) · [Evaluation rubric, p. 6](<Intra Projects Agent Smith Edit.pdf#page=6>)

## Agents and providers

3. **Code extraction supports a limited range of formats.** The [MBPP](agent_mbpp.py#L156) and [SWE-bench](agent_swebench.py#L245) extractors rejected the XML, JSON/Hermes, and ReAct examples. MBPP also rejected a Python block with `<end_code>` immediately after the closing Markdown fence. [Project specification, p. 10](AgentSmith.pdf#page=11)
