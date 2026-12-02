from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from legal_agent import stages
from legal_agent.api.dependencies import FirmMemory, KnownKind, NewTeam, ReadableKind, RunStore
from legal_agent.api.models import Case, Example, KindSummary, Overview, RunStarted, Settings
from legal_agent.config import EXAMPLES_ROOT, MODEL, USD_PER_MILLION_TOKENS
from legal_agent.draft import Approval
from legal_agent.memory import Memory, Template
from legal_agent.runs import RunSummary

api = APIRouter(prefix="/api")


@api.get("/config")
def read_settings() -> Settings:
    return Settings(model=MODEL, prices=USD_PER_MILLION_TOKENS)


@api.get("/examples")
def list_examples() -> list[Example]:
    return [Example(name=path.stem, text=path.read_text()) for path in sorted(EXAMPLES_ROOT.glob("*.md"))]


@api.get("/memory")
def read_memory(memory: FirmMemory) -> Overview:
    return overview(memory)


@api.get("/memory/{kind}")
def read_template(kind: ReadableKind) -> Template:
    return kind.template()


@api.post("/uploads")
async def add_uploads(files: list[UploadFile], memory: FirmMemory) -> Overview:
    for file in files:
        memory.upload(file.filename or "document.md", readable(await file.read()))
    return overview(memory)


@api.delete("/uploads/{name}")
def remove_upload(name: str, memory: FirmMemory) -> Overview:
    memory.discard(name)
    return overview(memory)


@api.post("/learn")
def learn(memory: FirmMemory, runs: RunStore, team: NewTeam) -> RunStarted:
    if not memory.inbox() and not memory.unlearned():
        raise HTTPException(409, "Add documents before learning")
    return RunStarted(run_id=runs.start("learn", lambda run: stages.learn(memory, team(), run)))


@api.post("/draft")
def draft(case: Case, memory: FirmMemory, runs: RunStore, team: NewTeam) -> RunStarted:
    if not memory.learned():
        raise HTTPException(409, "Build the firm's memory before drafting")
    return RunStarted(
        run_id=runs.start(
            "draft", lambda run: stages.draft(memory, case.case_details, team(), run), case_details=case.case_details
        )
    )


@api.post("/memory/{kind}/approve")
def approve(approval: Approval, kind: KnownKind, memory: FirmMemory, runs: RunStore, team: NewTeam) -> RunStarted:
    if not approval.edited:
        kind.approve(approval.file_name, approval.document, approval.values)
        return RunStarted(run_id=None)
    return RunStarted(run_id=runs.start("approve", lambda run: stages.approve(memory, kind, approval, team(), run)))


@api.get("/runs")
def list_runs(runs: RunStore) -> list[RunSummary]:
    return runs.summaries()


@api.get("/runs/{run_id}/events")
def stream_events(run_id: str, runs: RunStore) -> StreamingResponse:
    if not runs.exists(run_id):
        raise HTTPException(404, f"Unknown run: {run_id}")
    return StreamingResponse(
        server_sent(runs.events(run_id)), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


def readable(upload: bytes) -> str:
    try:
        return upload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Upload documents as plain text or markdown") from error


def overview(memory: Memory) -> Overview:
    kinds = [
        KindSummary(name=kind.name, documents=list(kind.documents()), unlearned=kind.unlearned(), learned=kind.learned)
        for kind in memory.kinds()
    ]
    return Overview(uploads=list(memory.inbox()), kinds=kinds)


async def server_sent(events: AsyncIterator[str]) -> AsyncIterator[str]:
    async for event in events:
        yield f"data: {event}\n\n"
    yield "event: end\ndata: {}\n\n"
