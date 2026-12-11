
"""Local Ollama client for UniScout AI and Nemotron."""

import requests


class OllamaError(RuntimeError):
    pass


class OllamaClient:

    def __init__(
        self,
        base_url="http://127.0.0.1:11434",
        model="nemotron",
        timeout=300,
        temperature=0.1,
        num_predict=4096,
        num_ctx=8192
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.num_predict = num_predict
        self.num_ctx = num_ctx

        self.last_metadata = {}

    def health(self):
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=8
            )
            response.raise_for_status()

            data = response.json()
            models = [
                item.get("name", "")
                for item in data.get("models", [])
            ]

            available = any(
                self.model == name
                or self.model + ":latest" == name
                for name in models
            )

            return {
                "ok": True,
                "models": models,
                "configured_model_available": available
            }

        except requests.RequestException as exc:
            return {
                "ok": False,
                "error": str(exc),
                "models": []
            }

    def chat(
        self,
        system_prompt,
        user_prompt,
        json_mode=True,
        response_schema=None
    ):
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ],
            "options": {
                "temperature": self.temperature,
                "num_predict": self.num_predict,
                "num_ctx": self.num_ctx
            }
        }

        if response_schema is not None:
            payload["format"] = response_schema
        elif json_mode:
            payload["format"] = "json"

        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout
            )

            response.raise_for_status()
            data = response.json()

            self.last_metadata = {
                "done": data.get("done"),
                "done_reason": data.get("done_reason"),
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count"),
                "total_duration": data.get("total_duration"),
                "load_duration": data.get("load_duration"),
                "requested_num_ctx": self.num_ctx,
                "requested_num_predict": self.num_predict
            }

            content = data.get("message", {}).get("content", "")

            if not content or not content.strip():
                raise OllamaError(
                    "Ollama returned an empty message. "
                    f"Metadata: {self.last_metadata}"
                )

            return content

        except requests.Timeout as exc:
            raise OllamaError(
                f"Ollama timed out after {self.timeout} seconds."
            ) from exc

        except requests.RequestException as exc:
            raise OllamaError(
                f"Ollama request failed: {exc}"
            ) from exc

        except ValueError as exc:
            raise OllamaError(
                "Ollama returned an invalid API response."
            ) from exc
