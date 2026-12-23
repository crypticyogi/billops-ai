"""Connections to language models. The agent only knows the ChatModel interface.

The local model is the default. Gemini is optional and only used if it is switched on.
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import ollama

from app.config import Settings

logger = logging.getLogger(__name__)

Message = dict[str, Any]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


class ModelError(Exception):
    """The model could not answer. The message is safe to show to users."""


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    id: str = ""


@dataclass
class ModelReply:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    # The tool calls exactly as the provider sent them. They go back unchanged in the
    # next request, because Gemini attaches a signature that must be returned.
    raw_tool_calls: list[dict[str, Any]] = field(default_factory=list)


class ChatModel(Protocol):
    name: str

    def chat(
        self, messages: list[Message], tools: list[dict[str, Any]], timeout: float
    ) -> ModelReply: ...


class OllamaModel:
    """A model running on this computer."""

    def __init__(self, url: str, name: str) -> None:
        self.url = url
        self.name = name

    def chat(
        self, messages: list[Message], tools: list[dict[str, Any]], timeout: float
    ) -> ModelReply:
        try:
            # The reply is not streamed, so the timeout covers the whole answer.
            response = ollama.Client(host=self.url, timeout=timeout).chat(
                model=self.name,
                messages=messages,
                tools=tools,
                think=False,  # visible reasoning is too slow on a laptop processor
                options={"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 500},
                keep_alive="10m",
            )
        except httpx.TimeoutException as error:
            raise ModelError("The local model took too long to answer.") from error
        except (ConnectionError, httpx.HTTPError) as error:
            raise ModelError("The local model is not reachable. Is Ollama running?") from error
        except ollama.ResponseError as error:
            raise ModelError(f"The local model {self.name} returned an error.") from error
        calls = response.message.tool_calls or []
        return ModelReply(
            content=response.message.content or "",
            tool_calls=[ToolCall(c.function.name, dict(c.function.arguments)) for c in calls],
            input_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
            raw_tool_calls=[call.model_dump() for call in calls],
        )


class GeminiModel:
    """Google's hosted model, through its OpenAI-compatible endpoint."""

    def __init__(
        self, api_key: str, name: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.name = name
        self._api_key = api_key
        self._transport = transport  # replaced in tests, so they never use the network

    def chat(
        self, messages: list[Message], tools: list[dict[str, Any]], timeout: float
    ) -> ModelReply:
        body = {
            "model": self.name,
            "messages": [_for_gemini(message) for message in messages],
            "tools": tools,
            "reasoning_effort": "low",
        }
        try:
            with httpx.Client(timeout=timeout, transport=self._transport) as client:
                response = client.post(
                    GEMINI_URL, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
                )
            response.raise_for_status()
            data = response.json()
            message = data["choices"][0]["message"]
            raw_calls = message.get("tool_calls") or []
            calls = [
                ToolCall(
                    call["function"]["name"],
                    json.loads(call["function"]["arguments"] or "{}"),
                    call["id"],
                )
                for call in raw_calls
            ]
        except httpx.TimeoutException as error:
            raise ModelError("Gemini took too long to answer.") from error
        except httpx.HTTPStatusError as error:
            # Google's explanation, for example which limit was reached. Never the key.
            logger.warning("Gemini error: %s", error.response.text[:1000])
            raise ModelError(_gemini_error(error.response.status_code)) from error
        except httpx.HTTPError as error:
            raise ModelError("Gemini is not reachable. Check the internet connection.") from error
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ModelError("Gemini sent an answer that could not be read.") from error
        usage = data.get("usage") or {}
        return ModelReply(
            content=message.get("content") or "",
            tool_calls=calls,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            raw_tool_calls=raw_calls,
        )


def _for_gemini(message: Message) -> Message:
    message = {key: value for key, value in message.items() if key != "tool_name"}
    if not message.get("tool_calls"):
        message.pop("tool_calls", None)
    return message


def _gemini_error(status: int) -> str:
    if status == 429:
        return "Gemini's free limit is reached. Try again later or use the local model."
    if status in (400, 401, 403):
        return "Gemini rejected the request. Check GEMINI_API_KEY and GEMINI_MODEL in .env."
    return "Gemini returned an error. Try again later or use the local model."


def build_model(settings: Settings) -> ChatModel:
    if settings.agent_provider == "gemini":
        assert settings.gemini_api_key is not None  # noqa: S101 - checked by Settings
        return GeminiModel(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    return OllamaModel(settings.ollama_url, settings.ollama_model)
