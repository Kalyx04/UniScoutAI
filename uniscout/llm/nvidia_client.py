"""NVIDIA-hosted LLM client (OpenAI-compatible API) for UniScout AI.

Reads NVIDIA_KEY and NVIDIA_MODEL from the environment or the project .env.
"""

import json
import os
import requests

from uniscout.core.envfile import load_env

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


class NvidiaError(RuntimeError):
    pass


class NvidiaClient:

    def __init__(
        self,
        base_url=None,
        model=None,
        timeout=300,
        temperature=0.1,
        max_tokens=4096,
        enable_thinking=False,
    ):
        load_env()
        self.base_url = (base_url or NVIDIA_BASE_URL).rstrip("/")
        self.model = os.environ.get("NVIDIA_MODEL") or model
        self.api_key = os.environ.get("NVIDIA_KEY", "")
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.enable_thinking = enable_thinking
        self.last_metadata = {}

    def _headers(self):
        if not self.api_key:
            raise NvidiaError("NVIDIA_KEY is not set in the environment or .env.")
        return {"Authorization": f"Bearer {self.api_key}"}

    def health(self):
        try:
            response = requests.get(
                f"{self.base_url}/models", headers=self._headers(), timeout=15
            )
            response.raise_for_status()
            models = [m.get("id", "") for m in response.json().get("data", [])]
            return {
                "ok": True,
                "models": models,
                "configured_model_available": self.model in models,
            }
        except (requests.RequestException, NvidiaError, ValueError) as exc:
            return {"ok": False, "error": str(exc), "models": []}

    def chat(self, system_prompt, user_prompt, json_mode=True, response_schema=None):
        if response_schema is not None:
            system_prompt += (
                "\n\nReturn only a JSON object matching this JSON schema:\n"
                + json.dumps(response_schema)
            )
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "top_p": 0.95,
            "max_tokens": self.max_tokens,
            "chat_template_kwargs": {"enable_thinking": self.enable_thinking},
        }
        if response_schema is not None or json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            choice = (data.get("choices") or [{}])[0]
            usage = data.get("usage") or {}
            self.last_metadata = {
                "model": self.model,
                "finish_reason": choice.get("finish_reason"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "requested_max_tokens": self.max_tokens,
            }
            content = (choice.get("message") or {}).get("content") or ""
            if not content.strip():
                raise NvidiaError(
                    f"NVIDIA API returned an empty message. Metadata: {self.last_metadata}"
                )
            return content
        except requests.Timeout as exc:
            raise NvidiaError(f"NVIDIA API timed out after {self.timeout} seconds.") from exc
        except requests.RequestException as exc:
            raise NvidiaError(f"NVIDIA API request failed: {exc}") from exc
        except ValueError as exc:
            raise NvidiaError("NVIDIA API returned an invalid response.") from exc
