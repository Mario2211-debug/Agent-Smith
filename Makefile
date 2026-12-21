.DEFAULT_GOAL := help

UV := uv
SANDBOX_CONFIG := sandbox_template.json
ENV_FILE := .env
ENV_FLAG := $(if $(wildcard $(ENV_FILE)),--env-file $(ENV_FILE),)

TASK ?= cache/mbpp_task_407.json
OUTPUT ?= solution.json
MODEL ?=
PROVIDER_URL ?=

MODEL_FLAG := $(if $(MODEL),--model-name "$(MODEL)",)
PROVIDER_FLAG := $(if $(PROVIDER_URL),--provider-url "$(PROVIDER_URL)",)

PY_ROOT := agent_mbpp.py agent_swebench.py mcp_tools_mbpp.py mcp_tools_swebench.py structures.py

.PHONY: help install sandbox sandbox-check sandbox-mbpp sandbox-swebench mbpp swebench check clean

help:
	@echo "Agent Smith - Makefile targets"
	@echo ""
	@echo "Setup:"
	@echo "  make install           Install Python 3.10 and locked uv dependencies"
	@echo "  make check             Run pyflakes and syntax checks on root files and src/"
	@echo "  make clean             Remove Python cache files in root and src/"
	@echo ""
	@echo "Sandbox:"
	@echo "  make sandbox           Launch interactive sandbox ($(SANDBOX_CONFIG))"
	@echo "  make sandbox-check     Run a quick sandbox smoke test (no API key needed)"
	@echo "  make sandbox-mbpp      Launch sandbox connected to mcp_tools_mbpp.py"
	@echo "  make sandbox-swebench  Launch sandbox connected to mcp_tools_swebench.py"
	@echo ""
	@echo "Agents (default TASK=$(TASK)):"
	@echo "  make mbpp [TASK=task.json] [OUTPUT=solution.json] [MODEL=...] [PROVIDER_URL=...]"
	@echo "  make swebench TASK=<swebench_task.json> [OUTPUT=solution.json] [MODEL=...] [PROVIDER_URL=...]"

install:
	$(UV) python install 3.10
	$(UV) sync --locked

sandbox:
	$(UV) run sandbox $(SANDBOX_CONFIG)

sandbox-check:
	$(UV) run sandbox $(SANDBOX_CONFIG) -c 'import math; print(math.factorial(6))'

sandbox-mbpp:
	$(UV) run sandbox --mcp-stdio "$(UV) run python mcp_tools_mbpp.py" $(SANDBOX_CONFIG)

sandbox-swebench:
	$(UV) run sandbox --mcp-stdio "$(UV) run python mcp_tools_swebench.py" $(SANDBOX_CONFIG)

mbpp:
	$(UV) run $(ENV_FLAG) python -m agent_mbpp \
		--task-file "$(TASK)" \
		--output "$(OUTPUT)" \
		$(MODEL_FLAG) $(PROVIDER_FLAG)

swebench:
	@test -n "$(TASK)" || (echo "Error: TASK is required (e.g. make swebench TASK=task.json)" && exit 1)
	$(UV) run $(ENV_FLAG) python -m agent_swebench \
		--task-file "$(TASK)" \
		--output "$(OUTPUT)" \
		$(MODEL_FLAG) $(PROVIDER_FLAG)

check:
	$(UV) run pyflakes $(PY_ROOT) src
	$(UV) run python -m compileall -q $(PY_ROOT) src

clean:
	find . -maxdepth 1 -name '*.pyc' -delete
	rm -rf __pycache__
	find src -type d -name '__pycache__' -exec rm -rf {} +
	find src -type f -name '*.pyc' -delete
