import os

from openai import APIStatusError, OpenAI

from structures import ModelResponse


NVIDIA_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "z-ai/glm-5.3-flash"


class NvidiaRequestError(RuntimeError):
    """Stop the agent when the NVIDIA endpoint rejects the request."""


class NvidiaAPI:
    def __init__(self, model_name: str, provider_url: str = NVIDIA_URL):
        self.model_name = model_name
        # The MCP subprocess inherits the agent's environment, not this client.
        os.environ.pop("NVIDIA_API_KEY", None)
        self.api_key1 = os.environ.pop("NVIDIA_API_KEY1", "").strip()
        self.api_key2 = os.environ.pop("NVIDIA_API_KEY2", "").strip()
        if not self.api_key1 or not self.api_key2 or self.api_key1 == self.api_key2:
            raise SystemExit(
                "Set NVIDIA_API_KEY1 and NVIDIA_API_KEY2 to two distinct keys before running."
            )
        self.client = OpenAI(api_key=self.api_key1, base_url=provider_url, max_retries=0)

    def use_first_key(self) -> bool:
        if self.client.api_key == self.api_key1:
            return False
        self.client.api_key = self.api_key1
        return True

    def use_second_key(self) -> bool:
        if self.client.api_key == self.api_key2:
            return False
        self.client.api_key = self.api_key2
        return True

    def run(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        max_output_tokens: int | None = None,
        timeout: float = 30.0,
    ) -> ModelResponse:
        messages = []
        if system_prompt is not None:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=0,
                reasoning_effort="low",
                max_tokens=max_output_tokens,
                timeout=timeout,
            )
        except APIStatusError as error:
            if error.status_code in {400, 401, 402, 403, 404, 413, 422, 503}:
                raise NvidiaRequestError(
                    f"NVIDIA rejected the request (HTTP {error.status_code})."
                ) from None
            raise

        if response.usage is None:
            raise ValueError("The provider did not return token usage.")
        return ModelResponse(
            text=response.choices[0].message.content or "",
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
        )
