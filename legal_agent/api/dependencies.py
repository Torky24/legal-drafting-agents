from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi import Path as PathParameter

from legal_agent.agents import OpenAILLM, Team
from legal_agent.config import MEMORY_ROOT, RUNS_ROOT
from legal_agent.memory import Kind, Memory
from legal_agent.runs import Runs

RUNS = Runs(RUNS_ROOT)


def firm_memory() -> Memory:
    return Memory(MEMORY_ROOT)


def run_store() -> Runs:
    return RUNS


def new_team() -> Callable[[], Team]:
    return lambda: Team.of(OpenAILLM())


def known_kind(
    kind: Annotated[str, PathParameter(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)],
    memory: Annotated[Memory, Depends(firm_memory)],
) -> Kind:
    found = memory.kind(kind)
    if found is None:
        raise HTTPException(404, f"Unknown kind of document: {kind}")
    return found


def readable_kind(
    kind: Annotated[str, PathParameter(pattern=r"^_?[a-z][a-z0-9_]*$", max_length=60)],
    memory: Annotated[Memory, Depends(firm_memory)],
) -> Kind:
    return memory.shared if kind == memory.shared.name else known_kind(kind, memory)


FirmMemory = Annotated[Memory, Depends(firm_memory)]
KnownKind = Annotated[Kind, Depends(known_kind)]
ReadableKind = Annotated[Kind, Depends(readable_kind)]
RunStore = Annotated[Runs, Depends(run_store)]
NewTeam = Annotated[Callable[[], Team], Depends(new_team)]
