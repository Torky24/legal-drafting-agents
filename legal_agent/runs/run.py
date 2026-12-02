from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from legal_agent.runs.events import Event, EventType, Usage, usage

LEARN, DRAFT, REVIEW = "learn", "draft", "review"
YOU, CODE = "you", "code"


@dataclass
class Step:
    run: "Run"
    id: str
    stage: str
    actor: str

    def update(self, status: str, title: str, detail: str = "", **result: Any) -> None:
        self.run.emit(
            EventType.STEP_UPDATED,
            id=self.id,
            stage=self.stage,
            actor=self.actor,
            status=status,
            title=title,
            detail=detail,
            **result,
        )
        self.run.track(self, status, title)

    def done(self, title: str, detail: str = "", **result: Any) -> None:
        self.update("done", title, detail, **result)

    def fail(self, title: str, detail: str = "", **result: Any) -> None:
        self.update("failed", title, detail, **result)


class Run:
    def __init__(self, root: Path, name: str, **details: Any):
        self.id = uuid4().hex[:12]
        self.name = name
        self.path = root / f"{self.id}.jsonl"
        self.events: list[Event] = []
        self.steps = 0
        self.running: dict[str, tuple[Step, str]] = {}
        self.lock = Lock()
        root.mkdir(parents=True, exist_ok=True)
        self.emit(EventType.RUN_STARTED, name=name, **details)

    def __enter__(self) -> "Run":
        return self

    def __exit__(self, failure: type | None, error: BaseException | None, traceback: object) -> None:
        if error is None:
            self.emit(EventType.RUN_FINISHED, name=self.name, ok=True)
        else:
            self.fail_running(error)
            self.emit(EventType.RUN_FINISHED, name=self.name, ok=False, error=reason(error))

    def emit(self, type: EventType, **data: Any) -> Event:
        with self.lock:
            event = Event(run_id=self.id, seq=len(self.events), at=datetime.now(UTC), type=type, data=data)
            self.events.append(event)
            with self.path.open("a") as file:
                file.write(event.model_dump_json() + "\n")
            return event

    def step(self, stage: str, actor: str, title: str, **result: Any) -> Step:
        step = self._next(stage, actor)
        step.update("running", title, **result)
        return step

    def note(self, stage: str, actor: str, title: str, detail: str = "", status: str = "done", **result: Any) -> None:
        self._next(stage, actor).update(status, title, detail, **result)

    def track(self, step: Step, status: str, title: str) -> None:
        if status == "running":
            self.running[step.id] = (step, title)
        else:
            self.running.pop(step.id, None)

    def fail_running(self, error: BaseException) -> None:
        for step, title in list(self.running.values()):
            step.fail(title, reason(error))

    @contextmanager
    def tolerate(self) -> Iterator[None]:
        try:
            yield
        except Exception as error:
            self.fail_running(error)

    def finished_steps(self) -> list[dict[str, Any]]:
        return [
            event.data
            for event in self.events
            if event.type == EventType.STEP_UPDATED and event.data["status"] != "running"
        ]

    def usage(self) -> Usage:
        return usage(event.model_dump(mode="json") for event in self.events)

    def _next(self, stage: str, actor: str) -> Step:
        with self.lock:
            self.steps += 1
            return Step(self, f"step-{self.steps}", stage, actor)


def reason(error: BaseException) -> str:
    return str(error) or type(error).__name__
