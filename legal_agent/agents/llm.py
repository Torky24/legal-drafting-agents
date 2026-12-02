from collections.abc import Callable
from typing import Any, Protocol

from openai import OpenAI
from pydantic import BaseModel

from legal_agent.config import MODEL

ChatMessage = dict[str, Any]
OnStream = Callable[[str, str], None]

ANSWER = "answer"
THINKING = "thinking"
STREAMED_CHANNELS = {
    "response.output_text.delta": ANSWER,
    "response.reasoning_summary_text.delta": THINKING,
}
STREAM_CHUNK_CHARACTERS = 60


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: str


class Reply(BaseModel):
    text: str
    tool_calls: list[ToolCall]
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    history: list[ChatMessage] = []


class LLM(Protocol):
    model: str

    def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec],
        output: type[BaseModel] | None = None,
        on_stream: OnStream | None = None,
    ) -> Reply: ...


class OpenAILLM:
    def __init__(self):
        self.model = MODEL
        self.client = OpenAI()

    def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec],
        output: type[BaseModel] | None = None,
        on_stream: OnStream | None = None,
    ) -> Reply:
        request: dict[str, Any] = {
            "model": self.model,
            "input": messages,
            "tools": [{"type": "function", "strict": False, **tool.model_dump()} for tool in tools],
            "store": False,
            "include": ["reasoning.encrypted_content"],
            "reasoning": {"summary": "auto"},
        }
        if output:
            request["text_format"] = output
        with self.client.responses.stream(**request) as stream:
            relay(stream, on_stream or (lambda channel, text: None))
            response = stream.get_final_response()
        return Reply(
            text=response.output_text,
            tool_calls=[
                ToolCall(id=item.call_id, name=item.name, arguments=item.arguments)
                for item in response.output
                if item.type == "function_call"
            ],
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cached_tokens=response.usage.input_tokens_details.cached_tokens,
            reasoning_tokens=response.usage.output_tokens_details.reasoning_tokens,
            history=[replayable(item.model_dump(mode="json", exclude_none=True)) for item in response.output],
        )


def relay(stream: Any, on_stream: OnStream) -> None:
    channel, pending = ANSWER, ""
    for event in stream:
        incoming = STREAMED_CHANNELS.get(event.type)
        if incoming is None:
            continue
        if pending and (incoming != channel or len(pending) >= STREAM_CHUNK_CHARACTERS):
            on_stream(channel, pending)
            pending = ""
        channel, pending = incoming, pending + event.delta
    if pending:
        on_stream(channel, pending)


def replayable(item: ChatMessage) -> ChatMessage:
    for part in item.get("content") or []:
        if isinstance(part, dict):
            part.pop("parsed", None)
    return item


def system_message(text: str) -> ChatMessage:
    return {"role": "system", "content": text}


def user_message(text: str) -> ChatMessage:
    return {"role": "user", "content": text}


def tool_message(call: ToolCall, output: str) -> ChatMessage:
    return {"type": "function_call_output", "call_id": call.id, "output": output}
