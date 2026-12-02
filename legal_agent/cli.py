import argparse
import shutil
from pathlib import Path

import uvicorn

from legal_agent import stages
from legal_agent.agents import NoFittingKind, OpenAILLM, Team
from legal_agent.config import MEMORY_ROOT, RUNS_ROOT
from legal_agent.evaluate import evaluate
from legal_agent.memory import Memory
from legal_agent.runs import Run


def learn(documents: list[Path]) -> None:
    memory = Memory(MEMORY_ROOT)
    for document in documents:
        memory.upload(document.name, document.read_text())
    with Run(RUNS_ROOT, "learn") as run:
        stages.learn(memory, Team.of(OpenAILLM()), run)
    for kind in memory.kinds():
        template = kind.template()
        print(
            f"{kind.name}: {len(template.fields)} fields, {len(template.sections)} sections, {len(template.records)} documents, verified: {template.verified}"
        )
    print(run.usage(), run.path)


def draft(case_details: Path) -> None:
    try:
        with Run(RUNS_ROOT, "draft") as run:
            print(stages.draft(Memory(MEMORY_ROOT), case_details.read_text(), Team.of(OpenAILLM()), run).text)
    except NoFittingKind as nothing_fits:
        print(nothing_fits)
    print(run.usage(), run.path)


def reset() -> None:
    for folder in (MEMORY_ROOT, RUNS_ROOT):
        shutil.rmtree(folder, ignore_errors=True)
    print("Removed the firm's memory and all run logs. The next start is day zero.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="legal_agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="Start the web interface").add_argument("--port", type=int, default=8000)
    commands.add_parser("learn", help="Add past documents and build the memory").add_argument(
        "documents", nargs="+", type=Path
    )
    commands.add_parser("draft", help="Draft a document from a file of case details").add_argument(
        "case_details", type=Path
    )
    commands.add_parser("evaluate", help="Measure day zero and drafting from a clean memory").add_argument(
        "--trials", type=int, default=3
    )
    commands.add_parser("reset", help="Delete the memory and run logs to start from day zero")
    arguments = parser.parse_args()
    if arguments.command == "serve":
        uvicorn.run("legal_agent.api.app:app", port=arguments.port)
    if arguments.command == "learn":
        learn(arguments.documents)
    if arguments.command == "draft":
        draft(arguments.case_details)
    if arguments.command == "evaluate":
        evaluate(arguments.trials, lambda: Team.of(OpenAILLM()))
    if arguments.command == "reset":
        reset()


if __name__ == "__main__":
    main()
