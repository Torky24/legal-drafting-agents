from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from legal_agent.config import USD_PER_MILLION_TOKENS


class EventType(StrEnum):
    RUN_STARTED = "run_started"
    RUN_FINISHED = "run_finished"
    STEP_UPDATED = "step_updated"
    TASK_STARTED = "task_started"
    TASK_FINISHED = "task_finished"
    TASK_FAILED = "task_failed"
    MODEL_CALLED = "model_called"
    MODEL_STREAMED = "model_streamed"
    MODEL_RESPONDED = "model_responded"
    TOOL_CALLED = "tool_called"
    TOOL_RETURNED = "tool_returned"
    MESSAGE_POSTED = "message_posted"


class Event(BaseModel):
    run_id: str
    seq: int
    at: datetime
    type: EventType
    data: dict[str, Any]


class Usage(BaseModel):
    model_calls: int
    input_tokens: int
    output_tokens: int
    usd: float


def usage(events: Iterable[dict[str, Any]]) -> Usage:
    replies = [event["data"] for event in events if event["type"] == EventType.MODEL_RESPONDED]
    return Usage(
        model_calls=len(replies),
        input_tokens=sum(reply["input_tokens"] for reply in replies),
        output_tokens=sum(reply["output_tokens"] for reply in replies),
        usd=round(sum(cost(reply) for reply in replies), 4),
    )


def cost(reply: dict[str, Any]) -> float:
    price = USD_PER_MILLION_TOKENS.get(reply["model"], {"input": 0, "output": 0})
    return (reply["input_tokens"] * price["input"] + reply["output_tokens"] * price["output"]) / 1e6
