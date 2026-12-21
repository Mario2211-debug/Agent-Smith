import os
import re
from openai import OpenAI

from structures import ModelResponse


_CALL_PREFIX = (
    r"(?:[a-zA-Z_]\w*\s*=\s*)?"
    r"(?:print|final_answer|run_tests|read_file|edit_file|list_files|"
    r"search_code|search_function_or_class_definition_in_code|"
    r"find_references|get_patch|run_command|"
    r"list_resources|read_resource|list_prompts|get_prompt)\s*\("
)


def _recover_code_from_reasoning(reasoning: str) -> str:
    if not reasoning:
        return ""
    fence = re.search(
        r"```(?:python|py)?[ \t]*\r?\n.*?(?:```|\Z)",
        reasoning,
        re.DOTALL | re.IGNORECASE,
    )
    if fence:
        return fence.group(0).strip()
    match = re.search(
        rf"(?:^|(?<=[.!?\n]))[ \t]*((?:code\s*=|def\s+\w+|import\s+\w+|from\s+\w+\s+import|{_CALL_PREFIX}).*)",
        reasoning,
        re.DOTALL,
    )
    if match:
        return f"```python\n{match.group(1).strip()}\n```"
    return ""


class GroqAPI:
    def __init__(self, model_name: str, provider_url: str):
        self.model_name = model_name
        self.api_key1 = os.environ.get("GROQ_API_KEY1", "").strip()
        self.api_key2 = os.environ.get("GROQ_API_KEY2", "").strip()
        if not self.api_key1 or not self.api_key2 or self.api_key1 == self.api_key2:
            raise SystemExit("Set GROQ_API_KEY1 and GROQ_API_KEY2 to two distinct keys before running.")

        self.client = OpenAI(api_key=self.api_key1, base_url=provider_url, timeout=30.0, max_retries=0)

    def use_first_key(self) -> bool:
        if not self.api_key1 or self.client.api_key == self.api_key1:
            return False
        self.client.api_key = self.api_key1
        return True

    def use_second_key(self) -> bool:
        if not self.api_key2 or self.client.api_key == self.api_key2:
            return False
        self.client.api_key = self.api_key2
        return True

    def run(
        self, prompt: str, *, system_prompt: str | None = None,
        max_output_tokens: int | None = None, timeout: float = 30.0,
    ) -> ModelResponse:
        messages = []
        if system_prompt is not None:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            temperature=0,
            reasoning_effort="low",
            max_completion_tokens=max_output_tokens,
            timeout=timeout,
        )
        if response.usage is None:
            raise ValueError("The provider did not return token usage.")
        message = response.choices[0].message
        text = message.content or ""
        if not text.strip():
            text = _recover_code_from_reasoning(
                getattr(message, "reasoning", None) or ""
            )
        return ModelResponse(
            text=text,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
        )
