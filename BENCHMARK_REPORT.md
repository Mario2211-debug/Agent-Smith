# Agent Smith · SWE-bench Verified results

**Inkling 2 Mini on NVIDIA is the default for repository repair.** It solved Django, Pipeline and coth in 82.15 seconds combined. It also solved the three additional tasks in the exam pool. Pipeline alone consumed 127,371 input tokens, so reducing repeated file reads is the clearest opportunity to lower cost.

[Setup](#setup) · [Results](#shared-tasks) · [Reliability](#provider-reliability) · [Agent behavior](#intermediary-metrics) · [Ablations](#ablations) · [Insights](#novel-insights) · [Decision](#model-selection) · [Reproduction](#reproduction)

The [run index](benchmark_results/runs.csv) gives the Moulinette verdict, metrics and SHA-256 hash of every saved trace. The task links below open the corresponding solution files. Two historical rate-limit traces have their provider organization identifiers masked. Their recorded metrics and verdicts are unchanged.

## Setup

The comparison covers the five model IDs accepted by [both agents](README.md#2-configure-a-provider). The provider column identifies the service that handled the request. Dates refer to the three shared tasks in December 2026.

| Name | Model ID | Provider | Run dates |
|---|---|---|---|
| Inkling | `thinkingmachines/inkling-2-mini` | NVIDIA | Dec 11–12 |
| GPT-OSS 120B | `openai/gpt-oss-120b` | Groq | Dec 4 and 9 |
| GPT-OSS 20B | `openai/gpt-oss-20b` | Groq | Dec 21 |
| Lightning | `nvidia/nemotron-3.5-lightning:free` | OpenRouter | Dec 18 and 21 |
| Ultra | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter | Dec 3 |

The three shared tasks cover different repositories and failure modes. Each model received the same task JSON for a given instance. The extension tests two models on the rest of the six-task pool.

| Task | Instance ID | Reason for inclusion |
|---|---|---|
| Django | `django__django-11066` | Follow database selection across a content-type rename. |
| Pipeline | `scikit-learn__scikit-learn-13439` | Add length support while preserving indexing and slicing. |
| coth | `sympy__sympy-13480` | Find a misspelled variable in a symbolic substitution branch. |
| xarray | `pydata__xarray-4629` | Fix shared mutable attributes without hints. |
| Vector | `sympy__sympy-14711` | Handle zero in vector addition without hints. |
| Diophantine | `sympy__sympy-18189` | Preserve a solver option when reordering symbols. The hints include a suggested diff. |

**Evaluation.** The agent had 30 iterations, 300,000 input tokens, 10,000 output tokens and 900 seconds per task. The Moulinette checks both the patch and the metrics. A missing patch counts as a failure. Wall time excludes separate grading. Totals use unrounded measurements.

**Comparability.** This is a retrospective study with one primary observation per model and task. Inkling, GPT-OSS 120B and Ultra used system prompt hash prefix `a0d3e2`. GPT-OSS 20B and Lightning used `0c80bf`. The Dec 18 Lightning runs allowed a single response to consume the remaining output budget. The Dec 21 runs used the agent from commit `62e1661`. Changes in prompting, request limits and provider load can affect the results. One additional solve would move the shared score by 33.3 percentage points.

## Shared tasks

**Validated repairs** · Inkling 3/3 · GPT-OSS 120B 1/3 · Ultra 1/3 · GPT-OSS 20B 0/3 · Lightning 0/3

| Model | Task | Verdict | Iterations | Input tokens | Output tokens | Wall time |
|---|---|---|---:|---:|---:|---:|
| Inkling | [Django](benchmark_results/swebench/inkling/django__django-11066/solution.json) | Passed | 5 | 36,299 | 346 | 25.16 s |
| Inkling | [Pipeline](benchmark_results/swebench/inkling/scikit-learn__scikit-learn-13439/solution.json) | Passed | 18 | 127,371 | 1,770 | 30.87 s |
| Inkling | [coth](benchmark_results/swebench/inkling/sympy__sympy-13480/solution.json) | Passed | 9 | 27,419 | 827 | 26.12 s |
| GPT-OSS 120B | [Django](benchmark_results/swebench/gpt-oss-120b/django__django-11066/solution.json) | Failed | 8 | 23,208 | 512 | 90.50 s |
| GPT-OSS 120B | [Pipeline](benchmark_results/swebench/gpt-oss-120b/scikit-learn__scikit-learn-13439/solution.json) | Failed | 11 | 44,447 | 1,504 | 105.63 s |
| GPT-OSS 120B | [coth](benchmark_results/swebench/gpt-oss-120b/sympy__sympy-13480/solution.json) | Passed | 7 | 18,309 | 1,012 | 53.69 s |
| GPT-OSS 20B | [Django](benchmark_results/swebench/gpt-oss-20b/django__django-11066/solution.json) | Failed | 1 | 0 | 0 | 2.63 s |
| GPT-OSS 20B | [Pipeline](benchmark_results/swebench/gpt-oss-20b/scikit-learn__scikit-learn-13439/solution.json) | Failed | 1 | 0 | 0 | 2.19 s |
| GPT-OSS 20B | [coth](benchmark_results/swebench/gpt-oss-20b/sympy__sympy-13480/solution.json) | Failed | 1 | 0 | 0 | 1.93 s |
| Lightning | [Django](benchmark_results/swebench/lightning/django__django-11066/solution.json) | Failed | 2 | 4,412 | 10,000 | 127.71 s |
| Lightning | [Pipeline](benchmark_results/swebench/lightning/scikit-learn__scikit-learn-13439/solution.json) | Failed | 2 | 3,574 | 10,000 | 96.32 s |
| Lightning | [coth](benchmark_results/swebench/lightning/sympy__sympy-13480/solution.json) | Failed | 8 | 15,492 | 10,000 | 145.73 s |
| Ultra | [Django](benchmark_results/swebench/ultra/django__django-11066/solution.json) | Passed | 16 | 79,821 | 1,578 | 190.34 s |
| Ultra | [Pipeline](benchmark_results/swebench/ultra/scikit-learn__scikit-learn-13439/solution.json) | Failed | 11 | 54,043 | 10,000 | 210.29 s |
| Ultra | [coth](benchmark_results/swebench/ultra/sympy__sympy-13480/solution.json) | Failed | 30 | 135,245 | 2,675 | 161.01 s |

All 15 runs met the metrics limits. GPT-OSS 20B received HTTP 400 on its first request for each task. Groq reported that the model attempted a tool call with tool choice disabled. The recorded zeros mean no usage was returned. Those short runs measure rejection latency.

GPT-OSS 120B encountered HTTP 429 on Django and Pipeline. On Django the test command had already returned exit code 0 at step 6, but the agent never submitted the patch. Ultra exhausted its output allowance on Pipeline and reached 30 iterations on coth.

Lightning exhausted all 10,000 output tokens on each of the three tasks. On coth it reached eight iterations. Its last response used the remaining 4,328 tokens without submitting a patch. The Dec 21 run used the committed agent, which passed the remaining task allowance to each call.

## Provider reliability

| Model | Provider | Runs | Calls | Mean ms per call | Retries | Calls with usage | Availability |
|---|---|---:|---:|---:|---:|---:|---:|
| Inkling | NVIDIA | 3 | 32 | 952.2 | 0 | 32/32 | 100.0% |
| GPT-OSS 120B | Groq | 3 | 44 | 573.4 | 18 | 24/44 | 54.5% |
| GPT-OSS 20B | Groq | 3 | 3 | 655.9 | 0 | 0/3 | 0.0% |
| Lightning | OpenRouter | 3 | 12 | 30,045.0 | 0 | 12/12 | 100.0% |
| Ultra | OpenRouter | 3 | 57 | 9,004.5 | 1 | 54/57 | 94.7% |

This table covers only the 15 shared runs. Mean request time divides the sum of step `request_time_ms` by the sum of `total_requests`, including failed attempts. Retries are the extra calls recorded within iterations. A step that stops at a budget check can make zero calls.

Availability is the fraction of calls with reported input or output tokens. It measures the ability to obtain a metered response in this sample. A metered response can still exhaust the budget or contain unusable code. The different Groq outcomes show why request latency alone is a poor criterion for choosing a model.

## Remaining exam tasks

| Model | Task | Verdict | Iterations | Input tokens | Output tokens | Wall time |
|---|---|---|---:|---:|---:|---:|
| Inkling | [xarray](benchmark_results/swebench/inkling/pydata__xarray-4629/solution.json) | Passed | 10 | 42,035 | 1,325 | 28.88 s |
| Inkling | [Vector](benchmark_results/swebench/inkling/sympy__sympy-14711/solution.json) | Passed | 10 | 57,099 | 1,615 | 23.95 s |
| Inkling | [Diophantine](benchmark_results/swebench/inkling/sympy__sympy-18189/solution.json) | Passed | 11 | 55,583 | 1,240 | 63.83 s |
| Ultra | [xarray](benchmark_results/swebench/ultra/pydata__xarray-4629/solution.json) | Passed | 15 | 77,782 | 2,203 | 102.46 s |
| Ultra | [Vector](benchmark_results/swebench/ultra/sympy__sympy-14711/solution.json) | Failed | 13 | 58,197 | 10,000 | 351.14 s |
| Ultra | [Diophantine](benchmark_results/swebench/ultra/sympy__sympy-18189/solution.json) | Failed | 6 | 15,813 | 10,000 | 336.19 s |

| Six-task totals | Passed | Iterations | Input tokens | Output tokens | Wall time |
|---|---:|---:|---:|---:|---:|
| Inkling | 6/6 | 63 | 345,806 | 7,123 | 198.81 s |
| Ultra | 2/6 | 91 | 420,901 | 36,456 | 1,351.44 s |

Including failed attempts, Inkling used about 57,634 input tokens per validated repair and Ultra used 210,451. Ultra exhausted its output budget on Vector and Diophantine. Its xarray patch passed when the same submission was regraded after a Docker connection error.

The exam draws three distinct tasks and requires two solves. Holding these six outcomes fixed, Inkling clears that threshold in all 20 possible draws. Ultra clears it in four, each containing both Django and xarray. These combinations reuse the same runs, so they cannot predict future pass probabilities.

## Intermediary metrics

Each successful Inkling trace contained one effective edit to the file in the patch. The table uses one-based iteration numbers. The gap counts steps strictly between the first test command returning zero and `final_answer`.

| Task | First read | First edit reducing failures | Failures before → after | Test exit 0 | Submitted | Gap |
|---|---:|---:|---:|---:|---:|---:|
| Django | 2 | 3 | 1 → 0 | 4 | 5 | 0 |
| Pipeline | 3 | 14 | 1 → 0 | 17 | 18 | 0 |
| coth | 2 | 3 | 1 → 0 | 8 | 9 | 0 |
| xarray | 2 | 3 | 1 → 0 | 9 | 10 | 0 |
| Vector | 2 | 5 | 1 → 0 | 8 | 10 | 1 |
| Diophantine | 2 | 5 | 1 → 0 | 10 | 11 | 0 |

The evaluation script can finish with a successful cleanup command even when a test fails. To measure progress, the target tests were replayed in fresh network-disabled containers with the evaluator's test changes, first on the baseline and then with each submitted patch. The drop in failures is attributed retrospectively to the single effective edit.

Inkling read the correct file by step 3 in every run. On Pipeline it then spent 11 steps reaching the edit, repeatedly reading overlapping source ranges around `__getitem__`. Pipeline accounted for 36.8% of its six-task input. Five submissions followed the first successful test command immediately. Vector used one extra step to check the reproduction in the project environment.

## Ablations

### 1. Removing task hints from Inkling

We cleared only `hints_text` on three tasks with explicit repair suggestions. The model, provider, system prompt and other task fields remained fixed. The original runs appear in the results above.

| Model | Task | Verdict | Iterations | Input tokens | Output tokens | Wall time |
|---|---|---|---:|---:|---:|---:|
| Inkling | [Django](benchmark_results/swebench/inkling/django__django-11066/solution.json) | Passed | 5 | 36,299 | 346 | 25.16 s |
| Inkling | [coth](benchmark_results/swebench/inkling/sympy__sympy-13480/solution.json) | Passed | 9 | 27,419 | 827 | 26.12 s |
| Inkling | [Diophantine](benchmark_results/swebench/inkling/sympy__sympy-18189/solution.json) | Passed | 11 | 55,583 | 1,240 | 63.83 s |
| No hints | [Django](benchmark_results/swebench/inkling/without-hints/django__django-11066/solution.json) | Passed | 4 | 14,961 | 293 | 26.80 s |
| No hints | [coth](benchmark_results/swebench/inkling/without-hints/sympy__sympy-13480/solution.json) | Passed | 9 | 40,436 | 1,336 | 26.93 s |
| No hints | [Diophantine](benchmark_results/swebench/inkling/without-hints/sympy__sympy-18189/solution.json) | Passed | 17 | 139,144 | 2,951 | 67.00 s |

| Combined | With hints | Without hints |
|---|---:|---:|
| Passed | 3/3 | 3/3 |
| Iterations | 25 | 30 |
| Input tokens | 119,301 | 194,541 |
| Output tokens | 2,413 | 4,580 |
| Wall time | 115.11 s | 120.73 s |

The submitted patches were byte-for-byte identical within each pair. Removing hints increased total input by 63.1%. Django actually finished one step earlier. Most of the extra work came from Diophantine, where an unsuccessful edit forced another read before the successful edit at step 13.

### 2. Limiting Lightning output per request

Two Dec 18 trials used the same Pipeline input and system prompt with Lightning on OpenRouter. The second trial explicitly sent `<end_code>` as a stop sequence and limited each response to 2,000 tokens while retaining the 10,000-token task allowance.

| Per-request allowance | Verdict | Iterations | Input tokens | Output tokens | Wall time |
|---|---|---:|---:|---:|---:|
| [Remaining task budget](benchmark_results/swebench/lightning/scikit-learn__scikit-learn-13439/solution.json) | Failed | 2 | 3,574 | 10,000 | 96.32 s |
| [At most 2,000](benchmark_results/swebench/lightning/cap-2000/scikit-learn__scikit-learn-13439/solution.json) | Failed | 18 | 136,582 | 10,000 | 171.36 s |

The original run spent 9,947 tokens on its second response. The cap allowed more actions but both runs exhausted the total output budget. The earlier log lacks the outgoing stop parameter, so the difference cannot be attributed solely to the cap.

## Novel insights

1. **Reasoning-channel leakage (`GPT-OSS 120B` on Groq):** Across saved traces, `openai/gpt-oss-120b` occasionally wrote executable Python inside `message.reasoning` while returning `message.content == ""` (`7/85` MBPP steps across `5/37` runs, and `2/26` SWE-bench steps across `2/3` runs), wasting tokens on blank attempts until [the Groq client](src/APIs/groq.py) recovered code from `message.reasoning`.
2. **Latency does not equal usability:** Groq achieved the lowest per-call latency (`573.4 ms`) but was constrained on SWE-bench by its free-tier `8,000` TPM cap (`429` rate limits and `413` single-request size rejections once prompts exceeded `8,000` tokens), whereas NVIDIA (`952.2 ms`) maintained `100.0%` availability and solved `6/6`.
3. **Native tool-call bleed on smaller models (`GPT-OSS 20B`):** Even when explicitly instructed not to emit API tool calls, `openai/gpt-oss-20b` emitted native tool calls on Attempt 1 in both SWE-bench and MBPP, triggering Groq `HTTP 400` (`Tool choice is none, but model called a tool`) before any tokens were used.
4. **Observation compaction trade-off:** Compacting older observation outputs in [the SWE-bench runner](agent_swebench.py) reduced input tokens on `coth` (`21,903` vs `27,419` baseline) and `Pipeline` (`81,616` vs `127,371` baseline), while `keep_recent=2, max_old_chars=400` proved too aggressive on `Pipeline` (causing a 30-step `read_file` loop) and `keep_recent=6, max_old_chars=800` resolved the loop cleanly in `15` steps.

## Model selection

Keep **Inkling** for SWE-bench. It combined six validated repairs with prompt submission after testing. Prefer narrower reads on Pipeline-like tasks. **Ultra** consumed too much output on three of six tasks. **Lightning** showed repeated budget exhaustion. Both need stronger evidence of reliable submission before becoming defaults.

**GPT-OSS 120B** remains the MBPP default. In a separate Dec 12 sample it passed tasks [93](benchmark_results/mbpp/gpt-oss-120b/93/solution.json), [224](benchmark_results/mbpp/gpt-oss-120b/224/solution.json), [274](benchmark_results/mbpp/gpt-oss-120b/274/solution.json), [279](benchmark_results/mbpp/gpt-oss-120b/279/solution.json) and [399](benchmark_results/mbpp/gpt-oss-120b/399/solution.json) in 11 total steps. For SWE-bench, its rate limits made submission unreliable. **GPT-OSS 20B** needs a successful request through the current SWE-bench interface before its repair quality can be assessed.

## Reproduction

Follow the [installation and provider instructions](README.md#instructions). Obtain the three shared task files from the external evaluator. Use the same input file for every model on each task and pre-pull its Docker image. Run the following command once per pairing, changing the model, endpoint and task path as needed.

```bash
task=/path/to/django__django-11066.json
work=$(mktemp -d)
uv run --env-file .env python -m agent_swebench \
  --task-file "$task" --output "$work/solution.json" \
  --model-name thinkingmachines/inkling-2-mini \
  --provider-url https://integrate.api.nvidia.com/v1
```

Grade the original task and saved solution together with the external Moulinette. Compare `task_id`, the per-step sandbox inputs and outputs, token sums and final verdict. A fresh run uses the current prompt and provider settings. Historical results can vary.
