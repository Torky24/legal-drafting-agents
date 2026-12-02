import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from pathlib import Path
from threading import Thread
from typing import Any, Literal

from legal_agent.runs.events import EventType, Usage, usage
from legal_agent.runs.run import Run

TAIL_INTERVAL_SECONDS = 0.1


class RunSummary(Usage):
    id: str
    name: str
    started: datetime
    status: Literal["running", "done", "failed", "interrupted"]


class Runs:
    def __init__(self, root: Path):
        self.root = root
        self.active: set[str] = set()

    def start(self, name: str, work: Callable[[Run], object], **details: Any) -> str:
        run = Run(self.root, name, **details)
        self.active.add(run.id)
        Thread(target=self._carry_out, args=(run, work), daemon=True).start()
        return run.id

    def exists(self, run_id: str) -> bool:
        return self._path(run_id).is_file()

    def summaries(self) -> list[RunSummary]:
        summaries = [self._summarise(path) for path in self.root.glob("*.jsonl")]
        return sorted((summary for summary in summaries if summary), key=lambda summary: summary.started, reverse=True)

    async def events(self, run_id: str) -> AsyncIterator[str]:
        with self._path(run_id).open("rb") as file:
            while True:
                finished = run_id not in self.active
                position = file.tell()
                line = file.readline()
                if line.endswith(b"\n"):
                    yield line.decode().strip()
                    continue
                file.seek(position)
                if finished:
                    return
                await asyncio.sleep(TAIL_INTERVAL_SECONDS)

    def _carry_out(self, run: Run, work: Callable[[Run], object]) -> None:
        try:
            with run:
                work(run)
        except Exception:
            logging.exception("The %s run %s failed", run.name, run.id)
        finally:
            self.active.discard(run.id)

    def _path(self, run_id: str) -> Path:
        return self.root / f"{Path(run_id).name}.jsonl"

    def _summarise(self, path: Path) -> RunSummary | None:
        events = [json.loads(line) for line in path.read_text().splitlines(keepends=True) if line.endswith("\n")]
        if not events or events[0].get("type") != EventType.RUN_STARTED:
            return None
        first, last = events[0], events[-1]
        return RunSummary(
            id=path.stem,
            name=first["data"]["name"],
            started=first["at"],
            status=self._status(path.stem, last),
            **usage(events).model_dump(),
        )

    def _status(self, run_id: str, last: dict) -> str:
        if last["type"] == EventType.RUN_FINISHED:
            return "done" if last["data"]["ok"] else "failed"
        return "running" if run_id in self.active else "interrupted"
