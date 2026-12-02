from collections.abc import Callable, Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Any, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from legal_agent.agents.llm import (
    LLM,
    ChatMessage,
    Reply,
    ToolCall,
    ToolSpec,
    system_message,
    tool_message,
    user_message,
)
from legal_agent.memory import Template
from legal_agent.prompts.instructions import INVALID_REPLY
from legal_agent.runs import EventType, Step

MAX_TURNS = 12

Output = TypeVar("Output", bound=BaseModel)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: type[BaseModel]
    result: type[BaseModel]
    handler: Callable[[Any], BaseModel]

    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description, parameters=self.arguments.model_json_schema())

    def call(self, raw_arguments: str) -> BaseModel:
        return self.result.model_validate(self.handler(self.arguments.model_validate_json(raw_arguments)))


class TurnLimitReached(RuntimeError):
    pass


class Agent:
    def __init__(self, name: str, instructions: str, llm: LLM, max_turns: int = MAX_TURNS):
        self.name = name
        self.instructions = instructions
        self.llm = llm
        self.max_turns = max_turns

    def ask(
        self, step: Step, request: str, output: type[Output], tools: Sequence[Tool] = (), tag: str | None = None
    ) -> Output:
        task = Task(self, step, tag, tools=tools, output=output)
        reply = task.send(request)
        try:
            return output.model_validate_json(reply)
        except ValidationError as problem:
            reply = task.send(INVALID_REPLY.format(problem=problem))
        try:
            return output.model_validate_json(reply)
        except ValidationError:
            task.fail("the reply was invalid twice")
            raise

    def act(self, step: Step, request: str, tools: Sequence[Tool] = (), tag: str | None = None) -> str:
        return Task(self, step, tag, tools=tools).send(request)

    def values(self, step: Step, template: Template, request: str, tag: str | None = None) -> dict[str, str]:
        answer = self.ask(step, request, template.values_model(), tag=tag)
        return {name: value for name, value in answer.model_dump().items() if value}


class Task:
    def __init__(
        self,
        agent: Agent,
        step: Step,
        tag: str | None,
        tools: Sequence[Tool] = (),
        output: type[BaseModel] | None = None,
    ):
        self.agent = agent
        self.step = step
        self.identity = {"task": uuid4().hex[:8], "step": step.id, "tag": tag, "agent": agent.name}
        self.tools = {tool.name: tool for tool in tools}
        self.output = output
        self.messages: list[ChatMessage] = [system_message(agent.instructions)]

    def send(self, request: str) -> str:
        self.messages.append(user_message(request))
        self._emit(EventType.TASK_STARTED, request=request)
        for turn in range(self.agent.max_turns):
            reply = self._call_model(turn)
            self.messages.extend(reply.history)
            if not reply.tool_calls:
                self._emit(EventType.TASK_FINISHED, turns=turn + 1, reply=reply.text)
                return reply.text
            for call in reply.tool_calls:
                self.messages.append(tool_message(call, self._call_tool(call)))
        self.fail("turn limit reached")
        raise TurnLimitReached(f"The agent used all {self.agent.max_turns} of its turns without finishing")

    def fail(self, reason: str) -> None:
        self._emit(EventType.TASK_FAILED, reason=reason)

    def _call_model(self, turn: int) -> Reply:
        llm = self.agent.llm
        self._emit(EventType.MODEL_CALLED, turn=turn, model=llm.model)
        started = perf_counter()
        try:
            specs = [tool.spec() for tool in self.tools.values()]
            reply = llm.complete(
                self.messages,
                specs,
                self.output,
                lambda channel, text: self._emit(EventType.MODEL_STREAMED, turn=turn, channel=channel, text=text),
            )
        except Exception as error:
            self.fail(repr(error))
            raise
        self._emit(
            EventType.MODEL_RESPONDED,
            turn=turn,
            model=llm.model,
            text=reply.text,
            tool_calls=[call.name for call in reply.tool_calls],
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            cached_tokens=reply.cached_tokens,
            reasoning_tokens=reply.reasoning_tokens,
            seconds=perf_counter() - started,
        )
        return reply

    def _call_tool(self, call: ToolCall) -> str:
        self._emit(EventType.TOOL_CALLED, id=call.id, name=call.name, arguments=call.arguments)
        started = perf_counter()
        result = None
        try:
            if call.name not in self.tools:
                raise LookupError(f"Unknown tool: {call.name}")
            result = self.tools[call.name].call(call.arguments)
            output = result.model_dump_json()
        except Exception as error:
            output = f"{type(error).__name__}: {error}"
        self._emit(
            EventType.TOOL_RETURNED,
            id=call.id,
            name=call.name,
            ok=result is not None,
            output=output,
            result=result.model_dump() if result else None,
            seconds=perf_counter() - started,
        )
        return output

    def _emit(self, type: EventType, **data: Any) -> None:
        self.step.run.emit(type, **self.identity, **data)
