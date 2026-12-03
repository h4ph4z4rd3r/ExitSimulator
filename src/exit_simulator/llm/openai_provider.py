"""OpenAI (ChatGPT) LLM provider using standard library HTTP calls and OPENAI_API_KEY."""

import json
import os
import urllib.error
import urllib.request
from typing import Any, TypeVar
from pydantic import BaseModel

from exit_simulator.config import load_env_file
from exit_simulator.llm.base import LLMMessage

T = TypeVar("T", bound=BaseModel)


class OpenAILLMProvider:
    """ChatGPT / OpenAI Chat Completions provider reading OPENAI_API_KEY from environment/.env."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 60,
    ) -> None:
        load_env_file()
        resolved_key = api_key or os.environ.get("OPENAI_API_KEY", "").strip()
        if not resolved_key:
            raise ValueError(
                "OPENAI_API_KEY is not set. Export OPENAI_API_KEY or place it in a local .env file."
            )
        self.api_key = resolved_key
        self.model = os.environ.get("EXIT_SIM_LLM_MODEL", model)
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _post_chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI API error ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"OpenAI API connection failed: {exc.reason}") from exc

    def _build_messages(self, system_prompt: str, messages: list[LLMMessage]) -> list[dict[str, str]]:
        api_messages = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            role = msg.role if msg.role in {"user", "assistant", "system"} else "user"
            api_messages.append({"role": role, "content": msg.content})
        return api_messages

    def generate_text(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
    ) -> str:
        payload = {
            "model": self.model,
            "temperature": temperature,
            "messages": self._build_messages(system_prompt, messages),
        }
        data = self._post_chat_completion(payload)
        return data["choices"][0]["message"]["content"] or ""

    def generate_structured(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        response_model: type[T],
        temperature: float = 0.2,
    ) -> T:
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        structured_system = (
            f"{system_prompt}\n\n"
            "You MUST respond with a single valid JSON object conforming strictly to this JSON Schema:\n"
            f"{schema_json}"
        )
        payload = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": self._build_messages(structured_system, messages),
        }
        data = self._post_chat_completion(payload)
        raw_content = data["choices"][0]["message"]["content"] or "{}"
        return response_model.model_validate_json(raw_content)
