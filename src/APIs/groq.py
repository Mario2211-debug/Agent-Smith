import os
from openai import OpenAI

from structures import ModelResponse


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
        response = self.client.responses.create(
            model=self.model_name,
            input=prompt,
            instructions=system_prompt,
            temperature=0,
            reasoning={"effort": "low"},
            max_output_tokens=max_output_tokens,
            timeout=timeout,
        )
        if response.usage is None:
            raise ValueError("The provider did not return token usage.")
        return ModelResponse(
            text=response.output_text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
