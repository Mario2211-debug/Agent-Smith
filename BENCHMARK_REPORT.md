# Agent Smith · SWE-bench Verified benchmark report

**Inkling 2 Mini on NVIDIA is the default for a timed run.** Three models solved all six issues. Inkling took **199 seconds** in total, HY4 took **266** and GLM took **1,931**. Inkling finished every task in under 64 seconds. GLM used 59.5% fewer input tokens than Inkling, making it the strongest historical option when input quota is the main constraint.

[Setup](#comparison-design) · [Results](#results-by-task) · [Reliability](#provider-reliability) · [Intermediary metrics](#where-the-agent-spent-its-steps) · [Ablations](#ablations) · [Decision](#decision) · [Verification](#verification)

The [run index](benchmarks/runs.csv) and [Moulinette verdicts](benchmarks/validation.txt) cover 61 runs. The matrix below shows the 36 primary results. The first three columns of tasks form the shared comparison for the first six models.

| Model | Django | Pipeline | coth | xarray | Vector | Diophantine |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Inkling | Pass | Pass | Pass | Pass | Pass | Pass |
| HY4 | Pass | Pass | Pass | Pass | Pass | Pass |
| GLM | Pass | Pass | Pass | Pass | Pass | Pass |
| Ultra | Pass | Budget | Steps | Pass | Budget | Budget |
| GPT-OSS | 429 | 429 | Pass | — | — | — |
| Super VL | Budget | Budget | Budget | — | — | — |
| Laguna | — | Steps | Steps | — | Budget | — |
| MiniMax | 429 | 429 | — | 429 | — | — |

**Budget** means the model exhausted the output token allowance, **Steps** means it reached the iteration cap, and **429** indicates rate limiting. All three count as failed submissions. A dash means the pairing is outside this comparison.

## Comparison design

The sample covers **eight models, three providers and six SWE-bench Verified instances** from the exam pool. The main comparison uses the same three tasks for six models. Four of those models also have results for the other three tasks. Laguna and MiniMax have different coverage and appear separately.

| Task | Instance ID | What the task tests |
|---|---|---|
| Django | `django__django-11066` | Preserve the selected database when saving a renamed content type. |
| Pipeline | `scikit-learn__scikit-learn-13439` | Add length support without disturbing indexing or slicing. |
| coth | `sympy__sympy-13480` | Find a misspelled variable in a symbolic substitution branch. |
| xarray | `pydata__xarray-4629` | Avoid sharing a mutable attributes dictionary during a merge. |
| Vector | `sympy__sympy-14711` | Handle zero in vector addition, including Python's built-in sum. |
| Diophantine | `sympy__sympy-18189` | Preserve the permutation option when the solver reorders symbols. |

The first three tasks span three repositories and different kinds of fixes. They also have matching inputs across all six models. The extension adds two tasks with empty hints (xarray and Vector) and one with an explicit diff in the supplied hints (Diophantine). This makes it possible to measure how much the agent depends on the information supplied with a task.

| Short name | Model ID recorded by the agent | Provider | Main sample dates, 2026 |
|---|---|---|---|
| Inkling | `thinkingmachines/inkling-2-mini` | NVIDIA | Dec 11–12 |
| HY4 | `tencent/hy4-flash` | OpenRouter | Dec 1 |
| GLM | `z-ai/glm-5.3-flash` | NVIDIA | Dec 3–4 |
| Ultra | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter | Dec 3 |
| GPT-OSS | `openai/gpt-oss-120b` | Groq | Dec 4 and 9 |
| Super VL | `nvidia/nemotron-3.5-super-vl:free` | OpenRouter | Dec 11 |
| Laguna | `poolside/laguna-xs-2.1` | NVIDIA | Dec 11 |
| MiniMax | `minimaxai/minimax-m3.1-flash` | NVIDIA | Dec 11 |

**How we matched runs.** Each model contributes one trace per selected task. The 36 primary runs share a system prompt (SHA-256 prefix `a0d3e2`) and identical task files for each instance. For Inkling, the Dec 12 exam supplies Pipeline, xarray and Diophantine. The other three come from Dec 11. HY4 uses the complete Dec 1 pool run. GLM spans Dec 3–4 and Ultra ran on Dec 3. GPT-OSS combines two exam draws.

**What varies.** These are historical sessions. Provider conditions, timeouts and agent revisions varied across dates. Some models are no longer in the [current CLI allowlist](README.md#2-configure-a-provider). The repeats below show how strongly the choice of session can affect the outcome.

The scripts enforce 30 iterations, 300,000 input tokens, 10,000 output tokens and 900 seconds per task. A pass requires the Moulinette to accept the patch and the metrics. A failure to submit counts as a failed run, with its cause identified below. Wall time is the agent's `total_time_seconds`, excluding separate grading and the regression replays.

## Results by task

### Six models on the same three tasks

Each task link opens the corresponding `solution.json`. Totals come from the unrounded records.

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| Inkling | [Django](benchmarks/inkling/django__django-11066/solution.json) | Passed | 5 | 36,299 | 346 | 25.16 |
| Inkling | [Pipeline](benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json) | Passed | 18 | 127,371 | 1,770 | 30.87 |
| Inkling | [coth](benchmarks/inkling/sympy__sympy-13480/solution.json) | Passed | 9 | 27,419 | 827 | 26.12 |
| HY4 | [Django](benchmarks/hy4/django__django-11066/solution.json) | Passed | 5 | 16,543 | 297 | 29.46 |
| HY4 | [Pipeline](benchmarks/hy4/scikit-learn__scikit-learn-13439/solution.json) | Passed | 8 | 36,396 | 715 | 32.51 |
| HY4 | [coth](benchmarks/hy4/sympy__sympy-13480/solution.json) | Passed | 7 | 30,330 | 651 | 30.32 |
| GLM | [Django](benchmarks/glm/django__django-11066/solution.json) | Passed | 5 | 15,660 | 184 | 92.22 |
| GLM | [Pipeline](benchmarks/glm/scikit-learn__scikit-learn-13439/solution.json) | Passed | 9 | 22,654 | 723 | 272.03 |
| GLM | [coth](benchmarks/glm/sympy__sympy-13480/solution.json) | Passed | 8 | 18,499 | 573 | 407.02 |
| Ultra | [Django](benchmarks/ultra/django__django-11066/solution.json) | Passed | 16 | 79,821 | 1,578 | 190.34 |
| Ultra | [Pipeline](benchmarks/ultra/scikit-learn__scikit-learn-13439/solution.json) | Failed | 11 | 54,043 | 10,000 | 210.29 |
| Ultra | [coth](benchmarks/ultra/sympy__sympy-13480/solution.json) | Failed | 30 | 135,245 | 2,675 | 161.01 |
| GPT-OSS | [Django](benchmarks/gpt/django__django-11066/solution.json) | Failed | 8 | 23,208 | 512 | 90.50 |
| GPT-OSS | [Pipeline](benchmarks/gpt/scikit-learn__scikit-learn-13439/solution.json) | Failed | 11 | 44,447 | 1,504 | 105.63 |
| GPT-OSS | [coth](benchmarks/gpt/sympy__sympy-13480/solution.json) | Passed | 7 | 18,309 | 1,012 | 53.69 |
| Super VL | [Django](benchmarks/super/django__django-11066/solution.json) | Failed | 2 | 2,232 | 10,000 | 63.68 |
| Super VL | [Pipeline](benchmarks/super/scikit-learn__scikit-learn-13439/solution.json) | Failed | 2 | 1,815 | 10,000 | 65.85 |
| Super VL | [coth](benchmarks/super/sympy__sympy-13480/solution.json) | Failed | 2 | 1,488 | 10,000 | 67.02 |

Inkling, HY4 and GLM all passed **3/3**. Their mean times were 27.38, 30.76 and 257.09 seconds respectively. HY4 needed 83,269 input tokens across the three tasks versus 191,089 for Inkling. Most of the difference came from Pipeline, where Inkling repeatedly read overlapping lines before editing.

### Extension to the full exam pool

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| Inkling | [xarray](benchmarks/inkling/pydata__xarray-4629/solution.json) | Passed | 10 | 42,035 | 1,325 | 28.88 |
| Inkling | [Vector](benchmarks/inkling/sympy__sympy-14711/solution.json) | Passed | 10 | 57,099 | 1,615 | 23.95 |
| Inkling | [Diophantine](benchmarks/inkling/sympy__sympy-18189/solution.json) | Passed | 11 | 55,583 | 1,240 | 63.83 |
| HY4 | [xarray](benchmarks/hy4/pydata__xarray-4629/solution.json) | Passed | 18 | 33,073 | 647 | 36.09 |
| HY4 | [Vector](benchmarks/hy4/sympy__sympy-14711/solution.json) | Passed | 14 | 139,792 | 2,273 | 78.26 |
| HY4 | [Diophantine](benchmarks/hy4/sympy__sympy-18189/solution.json) | Passed | 6 | 23,808 | 605 | 58.94 |
| GLM | [xarray](benchmarks/glm/pydata__xarray-4629/solution.json) | Passed | 6 | 20,795 | 446 | 232.68 |
| GLM | [Vector](benchmarks/glm/sympy__sympy-14711/solution.json) | Passed | 9 | 36,765 | 694 | 446.64 |
| GLM | [Diophantine](benchmarks/glm/sympy__sympy-18189/solution.json) | Passed | 9 | 25,559 | 648 | 480.07 |
| Ultra | [xarray](benchmarks/ultra/pydata__xarray-4629/solution.json) | Passed | 15 | 77,782 | 2,203 | 102.46 |
| Ultra | [Vector](benchmarks/ultra/sympy__sympy-14711/solution.json) | Failed | 13 | 58,197 | 10,000 | 351.14 |
| Ultra | [Diophantine](benchmarks/ultra/sympy__sympy-18189/solution.json) | Failed | 6 | 15,813 | 10,000 | 336.19 |

| Model | Solved | Mean steps | Median wall s | Total wall s | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|
| Inkling | 6/6 | 10.50 | 27.50 | 198.81 | 345,806 | 7,123 |
| HY4 | 6/6 | 9.67 | 34.30 | 265.58 | 279,942 | 5,188 |
| GLM | 6/6 | 7.67 | 339.52 | 1,930.65 | 139,932 | 3,268 |
| Ultra | 2/6 | 15.17 | 200.32 | 1,351.44 | 420,901 | 36,456 |

Inkling was faster than HY4 on five of six paired tasks, with a median saving of 4.25 seconds. Vector alone contributed 54.31 seconds of the 66.77-second total saving. Dropping each task in turn left Inkling ahead by an average of 2.49–14.33 seconds per remaining task. The smallest advantage came from dropping Vector.

GLM used fewer input tokens than Inkling on all six tasks and fewer than HY4 on five. Diophantine was the exception, with 23,808 tokens for HY4 and 25,559 for GLM. GLM took longer than either model on every task. With one observation per cell, a single pass changes the six-task solve rate by 16.7 percentage points. Three tasks also come from the same project, SymPy. These comparisons describe this pool.

Ultra hit the output limit on Pipeline, Vector and Diophantine. On coth it reached 30 steps without submitting. Its xarray patch passed when the validator retried after a Docker connection error. Both validations used the same saved solution.

### Resource use per validated repair

Each column divides the **full six-task cost**, including unsuccessful attempts, by the number of validated repairs. Each block represents approximately 10,000 input tokens. Times exclude grading.

| Model | Input tokens per repair | Relative input use | Output tokens per repair | Seconds per repair |
|---|---:|:---|---:|---:|
| GLM | 23,322 | `██` | 545 | 321.78 |
| HY4 | 46,657 | `█████` | 865 | 44.26 |
| Inkling | 57,634 | `██████` | 1,187 | 33.13 |
| Ultra | 210,451 | `█████████████████████` | 18,228 | 675.72 |

Inkling saved 25.1% of HY4's total wall time at the cost of 23.5% more input. Ultra spent more than three times as many input tokens per repair as Inkling because four runs consumed quota without producing a validated fix. The free-tier traces record token counts and elapsed time. They contain no billing data.

### How much does the exam draw matter?

The [exam](exams/exam_swebench.sh) draws three distinct tasks from six and requires two solves. We enumerated all 20 possible triples for the four models with complete coverage. For each triple, we counted the recorded passes and added the three agent times. This isolates the effect of task selection while holding the recorded outcomes fixed.

| Model | Draws with at least two solves | Shortest total | Median total | Longest total |
|---|---:|---:|---:|---:|
| Inkling | 20/20 | 75.22 s | 99.40 s | 123.59 s |
| HY4 | 20/20 | 92.29 s | 132.79 s | 173.29 s |
| GLM | 20/20 | 596.92 s | 965.33 s | 1,333.73 s |
| Ultra | 4/20 | 453.81 s | 675.72 s | 897.63 s |

Inkling finished ahead of HY4 on all 20 matched triples, although the smallest margin was just 0.94 seconds. Ultra needed both Django and xarray in the draw, leaving four choices for the third task. These triples reuse the same six observations. They provide no independent estimate of a future pass probability. Provider outages, run-to-run variation and Docker cleanup checks can all change the outcome.

### Additional models with partial coverage

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| Laguna | [Pipeline](benchmarks/laguna/scikit-learn__scikit-learn-13439/solution.json) | Failed | 30 | 65,155 | 3,651 | 51.96 |
| Laguna | [coth](benchmarks/laguna/sympy__sympy-13480/solution.json) | Failed | 30 | 94,532 | 6,270 | 104.24 |
| Laguna | [Vector](benchmarks/laguna/sympy__sympy-14711/solution.json) | Failed | 25 | 104,853 | 10,000 | 119.13 |
| MiniMax | [Django](benchmarks/minimax/django__django-11066/solution.json) | Failed | 3 | 4,693 | 160 | 6.27 |
| MiniMax | [Pipeline](benchmarks/minimax/scikit-learn__scikit-learn-13439/solution.json) | Failed | 6 | 15,510 | 632 | 38.04 |
| MiniMax | [xarray](benchmarks/minimax/pydata__xarray-4629/solution.json) | Failed | 4 | 7,393 | 283 | 8.72 |

Laguna produced no executable sandbox input in 27 of 30 Pipeline iterations. It reached the step limit on coth and the output limit on Vector. MiniMax stopped with HTTP 429 on all three runs. Its short wall times measure early termination. These runs give little evidence about how it would solve the tasks with more quota.

## Provider reliability

Across the 36 primary runs, 15 extra ablation runs and 10 repeat runs, the agents made **799 requests**, including **21 retries**. They received token usage on 617 requests. The larger sample includes sessions interrupted by timeouts and exhausted quota.

| Model | Runs | Calls | Mean ms/call | Retries | With usage | Availability |
|---|---:|---:|---:|---:|---:|---:|
| Inkling | 9 | 93 | 992.7 | 0 | 93/93 | 100.0% |
| HY4 | 21 | 323 | 2,784.3 | 0 | 223/323 | 69.0% |
| GLM | 13 | 148 | 48,976.1 | 0 | 94/148 | 63.5% |
| Ultra | 6 | 91 | 14,023.1 | 3 | 86/91 | 94.5% |
| GPT-OSS | 3 | 44 | 573.4 | 18 | 24/44 | 54.5% |
| Super VL | 3 | 3 | 63,562.9 | 0 | 3/3 | 100.0% |
| Laguna | 3 | 84 | 3,209.4 | 0 | 84/84 | 100.0% |
| MiniMax | 3 | 13 | 2,785.6 | 0 | 10/13 | 76.9% |

- **Mean ms/call** divides the sum of step `request_time_ms` by `total_requests` across runs. This includes failed calls and excludes time spent sleeping between retries.
- **Retries** sums the recorded `retries` fields. A new agent iteration after an error is a separate step. A budget check can also stop a step before it sends a request.
- **Availability** estimates the fraction of attempts with reported token usage. A step with nonzero input or output tokens contributes one response. This measures the ability to obtain a metered response during these runs. It cannot establish provider uptime or guarantee usable code.

GPT-OSS had the shortest average call time among the six directly compared models, but Groq rate limits prevented submission on Django and Pipeline. On Django the [trace](benchmarks/gpt/django__django-11066/solution.json) recorded a successful test command at step 6 before the request failure at step 8. Super VL returned usage for all three calls and spent the entire 10,000-token output allowance on each first response.

### Sensitivity to repeat runs

The matched runs alone make both GLM and HY4 look more dependable than they were. The following table includes all seven additional GLM traces in the archive and one three-task HY4 session chosen to illustrate credit exhaustion. Repeated tasks are kept out of the matched ranking.

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| GLM Dec 4 | [Diophantine](benchmarks/glm-dec04/sympy__sympy-18189/solution.json) | Failed | 30 | 29,469 | 482 | 827.89 |
| GLM Dec 4 | [Pipeline](benchmarks/glm-dec04/scikit-learn__scikit-learn-13439/solution.json) | Failed | 30 | 23,289 | 346 | 836.30 |
| GLM Dec 9 | [coth](benchmarks/glm-dec09/sympy__sympy-13480/solution.json) | Failed | 10 | 0 | 0 | 899.13 |
| GLM Dec 9 | [Pipeline](benchmarks/glm-dec09/scikit-learn__scikit-learn-13439/solution.json) | Failed | 6 | 0 | 0 | 899.19 |
| GLM Dec 11 | [xarray](benchmarks/glm-dec11/pydata__xarray-4629/solution.json) | Passed | 6 | 23,954 | 462 | 441.09 |
| GLM Dec 11 | [coth](benchmarks/glm-dec11/sympy__sympy-13480/solution.json) | Passed | 10 | 21,012 | 624 | 860.23 |
| GLM Dec 11 | [Vector](benchmarks/glm-dec11/sympy__sympy-14711/solution.json) | Passed | 10 | 52,427 | 919 | 715.18 |
| HY4 Dec 2 | [Django](benchmarks/hy4-dec02/django__django-11066/solution.json) | Failed | 30 | 0 | 0 | 7.50 |
| HY4 Dec 2 | [Vector](benchmarks/hy4-dec02/sympy__sympy-14711/solution.json) | Failed | 30 | 0 | 0 | 3.81 |
| HY4 Dec 2 | [Diophantine](benchmarks/hy4-dec02/sympy__sympy-18189/solution.json) | Failed | 30 | 0 | 0 | 4.20 |

GLM obtained no tokens in 16 attempts on Dec 9. On Dec 11 it passed all three tasks, but coth took 860.23 of the allowed 900 seconds. HY4 received HTTP 402 on all 90 attempts in the Dec 2 session. Its Dec 1 xarray run also recorded ten zero-usage steps before recovering. The frequency of these interruptions in a selected archive should not be extrapolated to future traffic.

## Where the agent spent its steps

For Inkling, each trace contains one successful edit to the file in the submitted diff. The table shows the first direct file read, the step at which the edit reduced the failure count in a replay, the first test command reporting exit 0, and the submission step. Steps start at 1. **Gap** counts only intervening iterations, so a submission on the very next step has gap 0.

| Task · regression log | Read | Edit improving baseline | Failing tests before → after | Test exit 0 | Submitted | Gap |
|---|---:|---:|---:|---:|---:|---:|
| [Django](benchmarks/inkling/django__django-11066/regression.txt) | 2 | 3 | 1 → 0 | 4 | 5 | 0 |
| [Pipeline](benchmarks/inkling/scikit-learn__scikit-learn-13439/regression.txt) | 3 | 14 | 1 → 0 | 17 | 18 | 0 |
| [coth](benchmarks/inkling/sympy__sympy-13480/regression.txt) | 2 | 3 | 1 → 0 | 8 | 9 | 0 |
| [xarray](benchmarks/inkling/pydata__xarray-4629/regression.txt) | 2 | 3 | 1 → 0 | 9 | 10 | 0 |
| [Vector](benchmarks/inkling/sympy__sympy-14711/regression.txt) | 2 | 5 | 1 → 0 | 8 | 10 | 1 |
| [Diophantine](benchmarks/inkling/sympy__sympy-18189/regression.txt) | 2 | 5 | 1 → 0 | 10 | 11 | 0 |

**How the improvement was measured.** The evaluation script ends with a checkout, and the sandbox sometimes truncates test output. Its exit code alone is insufficient evidence of a fix. For each task, we started a fresh network-disabled container from the specified image, applied the evaluator's test changes, ran the target suite, applied the submitted patch and ran the same suite again. We counted unexpected failures and exceptions, excluding skips and expected failures. The linked logs record the baseline and patched runs. Each trace has just one code edit, so the improvement can be attributed to that edit step retrospectively. The original agent first observed its test command result later.

**Interpretation.** Inkling found the relevant file by step 3 in every case. [Pipeline](benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json) took 11 more steps from first read to edit. It reread overlapping sections around `__getitem__` at steps 7–10 and 12. This one task accounted for 36.8% of its six-task input volume. In contrast, five submissions followed the first successful test command immediately. The one exception was [Vector](benchmarks/inkling/sympy__sympy-14711/solution.json), where the agent checked its reproduction in the Conda environment. Reducing repeated reads offers more scope for savings than shortening the final submission phase.

## Ablations

Each comparison keeps the model, provider and task IDs fixed. The first two compare stored versions of the system prompt. The third uses fresh runs with a single task-input change. The records confirm the exported prompts and inputs, but they cannot control for serving load or undocumented historical changes. No run below replaces a primary result.

### 1. HY4 with and without explicit workflow guidance

The Nov 30 revision added instructions to avoid repeated reads, make a small edit when the cause is clear, and run project Python inside the container with its environment activated. The prompt hash changed from `7d227d` to `0c80bf`.

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| Base | [Django](benchmarks/hy4-base/django__django-11066/solution.json) | Passed | 8 | 29,255 | 500 | 41.29 |
| Base | [coth](benchmarks/hy4-base/sympy__sympy-13480/solution.json) | Passed | 7 | 20,901 | 553 | 34.82 |
| Base | [Vector](benchmarks/hy4-base/sympy__sympy-14711/solution.json) | Failed | 27 | 290,710 | 3,992 | 106.26 |
| Workflow | [Django](benchmarks/hy4-workflow/django__django-11066/solution.json) | Passed | 5 | 16,245 | 286 | 35.09 |
| Workflow | [coth](benchmarks/hy4-workflow/sympy__sympy-13480/solution.json) | Failed | 30 | 118,483 | 3,602 | 161.82 |
| Workflow | [Vector](benchmarks/hy4-workflow/sympy__sympy-14711/solution.json) | Failed | 30 | 153,742 | 4,362 | 134.20 |

Django improved from 8 to 5 steps. On coth, HY4 saw test exit 0 at step 3 but kept trying alternatives until it ran out of steps. Across all three tasks, passes dropped from 2/3 to 1/3 and mean wall time rose from 60.79 to 110.37 seconds. This comparison provides no evidence that the extra workflow instructions alone improved reliability.

### 2. HY4 with a more precise search tool description

The old description allowed a glob but did not explain how the filter was applied. The revised description explicitly showed filename-only patterns and recommended passing known paths and line numbers to `read_file`. The two six-task runs differ in the recorded search description (`0c80bf` → `a0d3e2`). The updated results are the HY4 rows in the main tables.

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| Old search | [Django](benchmarks/hy4-search-before/django__django-11066/solution.json) | Passed | 5 | 16,508 | 324 | 41.12 |
| Old search | [Pipeline](benchmarks/hy4-search-before/scikit-learn__scikit-learn-13439/solution.json) | Passed | 7 | 30,659 | 603 | 34.95 |
| Old search | [coth](benchmarks/hy4-search-before/sympy__sympy-13480/solution.json) | Passed | 14 | 46,690 | 1,539 | 164.50 |
| Old search | [xarray](benchmarks/hy4-search-before/pydata__xarray-4629/solution.json) | Passed | 6 | 18,775 | 436 | 27.96 |
| Old search | [Vector](benchmarks/hy4-search-before/sympy__sympy-14711/solution.json) | Failed | 30 | 158,758 | 4,764 | 156.23 |
| Old search | [Diophantine](benchmarks/hy4-search-before/sympy__sympy-18189/solution.json) | Passed | 7 | 30,048 | 718 | 73.55 |

| Measure across six tasks | Old description | Revised description |
|---|---:|---:|
| Validated solutions | 5/6 | 6/6 |
| Search calls with a directory in a literal filename filter | 34 | 1 |
| Steps reporting “No matches for pattern” | 26 | 3 |
| Total steps | 69 | 58 |
| Total output tokens | 8,384 | 5,188 |
| Total wall time | 498.29 s | 265.58 s |

The largest change was on [Vector before](benchmarks/hy4-search-before/sympy__sympy-14711/solution.json) versus [Vector after](benchmarks/hy4/sympy__sympy-14711/solution.json). Steps with no matches fell from 23 to 1 and HY4 submitted at step 14 instead of exhausting 30 steps. The filter count includes each `search_code` call whose literal second argument or `file_pattern` keyword contains a slash. A single step can contain several calls. Retain the filename example. The drop in invalid search patterns is stronger evidence for this change than the timing difference.

### 3. Inkling with the optional hints removed

The task data itself can reveal a repair. In particular, coth names the typo and Diophantine includes a diff. The [prompt builder](agent_swebench.py) appends `hints_text` when present. To test its effect, we made copies of three tasks with explicit repair suggestions, set only `hints_text` to an empty string, and ran the same model on the NVIDIA endpoint. We verified that the other JSON fields and system prompt were identical. The issue descriptions stayed intact.

| Model | Task · trace | Verdict | Steps | Input tokens | Output tokens | Wall s |
|---|---|---|---:|---:|---:|---:|
| No hints | [Django](benchmarks/inkling-no-hints/django__django-11066/solution.json) | Passed | 4 | 14,961 | 293 | 26.80 |
| No hints | [coth](benchmarks/inkling-no-hints/sympy__sympy-13480/solution.json) | Passed | 9 | 40,436 | 1,336 | 26.93 |
| No hints | [Diophantine](benchmarks/inkling-no-hints/sympy__sympy-18189/solution.json) | Passed | 17 | 139,144 | 2,951 | 67.00 |

| Paired results | With hints | Without hints |
|---|---:|---:|
| Validated solutions | 3/3 | 3/3 |
| Total steps | 25 | 30 |
| Input tokens | 119,301 | 194,541 |
| Output tokens | 2,413 | 4,580 |
| Total wall time | 115.11 s | 120.73 s |

All three submitted patches were byte-for-byte identical to their corresponding originals. Removing the hints increased input use by 63.1% overall. The effect varied sharply. Django needed one fewer step, while [Diophantine without hints](benchmarks/inkling-no-hints/sympy__sympy-18189/solution.json) took 17 steps instead of 11. Its attempted edit at step 11 failed to match the source, so it reread the file and edited it at step 13. These runs show that Inkling could solve those three instances without the optional hints, at a higher aggregate token cost.

## Decision

Use **Inkling 2 Mini** for the timed SWE-bench run. Its six submitted patches passed, and the no-hints check gives additional confidence on tasks where the supplied hints were unusually specific. Prioritize a reduction in duplicate file reads to control its input cost.

**HY4** is a useful historical alternative when credit and model access permit. **GLM** is attractive when token volume matters more than latency. Both would need their current availability and CLI support checked before use. Their results should not be treated as guaranteed fallback coverage.

For this setup, Ultra and Super VL spent too much of the output allowance before submission. Laguna struggled to produce executable actions. The GPT-OSS and MiniMax runs were constrained by rate limits, so the results do not establish how those models would perform under higher quotas.

## Verification

The [index](benchmarks/runs.csv) gives each run's original location, timestamp, endpoint, SHA-256 hashes, measurements and source log. The [validation extracts](benchmarks/validation.txt) retain the final correctness and metrics lines from the Moulinette. Two Laguna traces and four GLM timeout traces lacked a final verdict in their original logs. Revalidating the saved solutions confirmed that all six contained no patch and had valid metrics. Overall, **35 of 61** archived runs passed correctness and **61 of 61** met the metrics limits. The archive mixes repeats and ablations, so use the matched tables for comparisons.

The exported copies mask two organization identifiers in Groq errors and an email address in a Super VL response. The original local records are unchanged. The index lists the exported and original hashes. All token counts, submitted patches and verdicts are preserved. The `original_directory` and `validation_source` columns describe the local experiment history. Use `trace` relative to [benchmarks/](benchmarks/) to open the version included in Git.

### Check every trace offline

From the repository root, run the [verification script](benchmarks/verify.py) with Python 3.10 or later. It uses only the standard library.

```bash
python3 benchmarks/verify.py
```

The script checks file hashes, task IDs, step counts, token sums and validation records. It compares request timing and retries with the CSV, checks the six regression logs and reproduces the exam-draw analysis. It groups the six matched models by task ID, recorded task hash and system prompt hash. It also checks the five [MBPP examples](README.md#mbpp) separately. It never executes model output.

### Spot-check one result

After [installation](README.md#1-install-and-check-the-sandbox), inspect the [Pipeline trace](benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json). It records **18 steps, 127,371 input tokens, 1,770 output tokens and 30.87 seconds**. The display command rounds this to 30.9 seconds. Compare `sandbox_input` and `sandbox_output` at step 14 (the edit), step 17 (the tests) and step 18 (submission).

```bash
trace="$PWD/benchmarks/inkling/scikit-learn__scikit-learn-13439/solution.json"
uv run --project moulinette moulinette_eval validate_metrics swebench "$trace"
uv run --project moulinette moulinette_eval display "$trace"
```

To regrade that saved patch, start Docker and use the same instance ID. The first run may download metadata and a large image. The evaluator makes no model requests.

```bash
work=$(mktemp -d)
uv run --project moulinette moulinette_eval dump swebench \
  --task-id scikit-learn__scikit-learn-13439 --output "$work/task.json"
image=$(uv run python -c 'import json, sys; print(json.load(open(sys.argv[1]))["docker_image"])' "$work/task.json")
docker pull --platform linux/amd64 "$image"
uv run --project moulinette moulinette_eval validate swebench \
  "$work/task.json" "$trace"
```

To measure the current agent, follow the [SWE-bench run instructions](README.md#4-solve-and-validate-a-swe-bench-issue) and select a supported model and endpoint. Save the new output in a fresh directory. Compare its task and prompt hashes with the index before interpreting a change in timing or solve rate.
