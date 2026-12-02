import json

import pytest
from pydantic import BaseModel

from legal_agent.agents import Agent, Reply, Tool, ToolCall, TurnLimitReached
from legal_agent.runs import LEARN, EventType


class AddArguments(BaseModel):
    a: int
    b: int


class Sum(BaseModel):
    total: int


ADD = Tool("add", "Add two integers", AddArguments, Sum, lambda arguments: Sum(total=arguments.a + arguments.b))


class ScriptedLLM:
    model = "scripted"

    def __init__(self, replies):
        self.replies = iter(replies)
        self.seen = []

    def complete(self, messages, tools, output=None, on_stream=None):
        self.seen.append([dict(message) for message in messages])
        return next(self.replies)


def calling(name, arguments):
    call = ToolCall(id="call_1", name=name, arguments=json.dumps(arguments))
    return Reply(text="", tool_calls=[call], input_tokens=10, output_tokens=5)


def saying(text):
    return Reply(text=text, tool_calls=[], input_tokens=10, output_tokens=5)


def types(run):
    return [event.type for event in run.events]


@pytest.fixture
def step(run):
    return run.step(LEARN, "adder", "Working")


def test_a_tool_result_is_fed_back_and_every_move_is_logged_against_the_step(run, step):
    llm = ScriptedLLM([calling("add", {"a": 2, "b": 3}), saying("5")])

    reply = Agent("adder", "Add numbers", llm).act(step, "2 + 3", [ADD], tag="sum")

    assert reply == "5"
    assert llm.seen[0][:2] == [{"role": "system", "content": "Add numbers"}, {"role": "user", "content": "2 + 3"}]
    assert llm.seen[1][-1] == {"type": "function_call_output", "call_id": "call_1", "output": '{"total":5}'}
    assert types(run)[2:] == [
        EventType.TASK_STARTED,
        EventType.MODEL_CALLED,
        EventType.MODEL_RESPONDED,
        EventType.TOOL_CALLED,
        EventType.TOOL_RETURNED,
        EventType.MODEL_CALLED,
        EventType.MODEL_RESPONDED,
        EventType.TASK_FINISHED,
    ]
    assert run.events[6].data["result"] == {"total": 5}
    assert {(event.data["step"], event.data["tag"]) for event in run.events[2:]} == {(step.id, "sum")}
    assert len(run.path.read_text().splitlines()) == len(run.events)


def test_a_typed_reply_is_validated_and_an_invalid_one_is_sent_back_once_with_the_reason(step):
    llm = ScriptedLLM([saying('{"total": "many"}'), saying('{"total": 5}')])

    answer = Agent("adder", "Add numbers", llm).ask(step, "2 + 3", Sum)

    assert answer == Sum(total=5)
    assert "That reply was not valid" in llm.seen[1][-1]["content"] and "total" in llm.seen[1][-1]["content"]


def test_tool_failures_return_to_the_model_instead_of_ending_the_task(run, step):
    llm = ScriptedLLM([calling("add", {"a": "x"}), calling("missing", {}), saying("done")])

    assert Agent("adder", "Add numbers", llm).act(step, "task", [ADD]) == "done"

    returned = [event.data for event in run.events if event.type == EventType.TOOL_RETURNED]
    assert [data["ok"] for data in returned] == [False, False]
    assert "ValidationError" in returned[0]["output"]
    assert returned[1]["output"] == "LookupError: Unknown tool: missing"
    assert returned[1]["result"] is None


def test_the_turn_limit_ends_the_task_as_failed(run, step):
    llm = ScriptedLLM([calling("add", {"a": 1, "b": 1})] * 2)

    with pytest.raises(TurnLimitReached):
        Agent("adder", "Add numbers", llm, max_turns=2).act(step, "task", [ADD])

    assert run.events[-1].type == EventType.TASK_FAILED
