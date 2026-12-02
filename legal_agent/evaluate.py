import json
import shutil
import time
from collections import Counter
from collections.abc import Callable
from typing import Any

from legal_agent import stages, text
from legal_agent.agents import DRAFTER, LAWYER, LEARNER, REVIEWER, Team
from legal_agent.config import EXAMPLES_ROOT, RESULTS_ROOT, SAMPLES_ROOT
from legal_agent.draft import Draft
from legal_agent.memory import Kind, Memory
from legal_agent.memory.kind import TEMPLATE_FILE
from legal_agent.prompts import learner as prompts
from legal_agent.runs import LEARN, EventType, Run

WORKSPACE = RESULTS_ROOT / "workspace"


def evaluate(trials: int, new_team: Callable[[], Team]) -> list[dict[str, Any]]:
    results = [trial(number, new_team()) for number in range(1, trials + 1)]
    (RESULTS_ROOT / "evaluation.json").write_text(json.dumps(results, indent=1))
    shutil.rmtree(WORKSPACE, ignore_errors=True)
    return results


def trial(number: int, team: Team) -> dict[str, Any]:
    shutil.rmtree(WORKSPACE, ignore_errors=True)
    memory = Memory(WORKSPACE / "memory")
    cases = sorted(EXAMPLES_ROOT.glob("*.md"))
    truth, held_out = {}, {}
    for folder in sorted(path for path in SAMPLES_ROOT.iterdir() if path.is_dir()):
        *learned, last = sorted(folder.glob("*.md"))
        held_out[folder.name] = last
        for document in learned:
            truth[document.name] = folder.name
            memory.upload(document.name, document.read_text())
    for case in cases:
        memory.upload(case.name, case.read_text())

    learning = measure("learn", lambda run: stages.learn(memory, team, run))
    kinds = memory.kinds()
    result = {
        "trial": number,
        "learn": learning,
        "sorted_correctly": sorted_correctly(kinds, truth),
        "briefs_set_aside": len(memory.set_aside()),
        "kinds": {kind.name: describe(kind) for kind in kinds},
        "shared": shared(memory),
        "held_out": {
            name: reproduce(kind_of(kinds, truth, name), document.read_text(), team)
            for name, document in held_out.items()
        },
        "drafts": {
            case.stem: measure("draft", lambda run: stages.draft(memory, case.read_text(), team, run)) for case in cases
        },
    }
    print(json.dumps(result), flush=True)
    return result


def measure(name: str, work: Callable[[Run], Any]) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with Run(WORKSPACE / "runs", name) as run:
            work(run)
        outcome = "ok"
    except Exception as error:
        outcome = f"{type(error).__name__}: {error}"
    steps = run.finished_steps()
    checks = [step for step in steps if "checks" in step]
    latest = {step.get("kind"): step["status"] for step in checks}
    sent = Counter(
        (event.data["sender"], event.data["to"]) for event in run.events if event.type == EventType.MESSAGE_POSTED
    )
    return {
        "outcome": outcome,
        "seconds": round(time.perf_counter() - started, 1),
        **run.usage().model_dump(),
        "checks_passed_first_time": bool(checks) and checks[0]["status"] == "done",
        "checks_passed_in_the_end": bool(latest) and all(status == "done" for status in latest.values()),
        "repairs": sum(step["title"].startswith(("Corrected", "Fixed")) for step in steps),
        "messages": sum(sent.values()),
        "reviewer_to_drafter": sent[REVIEWER, DRAFTER],
        "reviewer_to_learner": sent[REVIEWER, LEARNER],
        "reviewer_to_lawyer": sent[REVIEWER, LAWYER],
        "sections_revised": sum(step.get("revised", 0) for step in steps),
        "cautions_added": sum(step.get("added", 0) for step in steps),
    }


def sorted_correctly(kinds: list[Kind], truth: dict[str, str]) -> bool:
    groups = [{truth.get(name) for name in kind.documents()} for kind in kinds]
    return len(groups) == len(set(truth.values())) and all(len(group) == 1 and None not in group for group in groups)


def kind_of(kinds: list[Kind], truth: dict[str, str], label: str) -> Kind | None:
    return next((kind for kind in kinds if any(truth.get(name) == label for name in kind.documents())), None)


def describe(kind: Kind) -> dict[str, Any]:
    template = kind.template()
    pattern = kind.root / TEMPLATE_FILE
    kept = pattern.read_text() if pattern.exists() else ""
    return {
        "documents": len(kind.documents()),
        "fields": len(template.fields),
        "personal_fields": sum(field.personal for field in template.fields),
        "personal_values_recorded": len(template.personal()),
        "personal_values_in_template": sum(text.mentions(kept, value) for value in template.personal()),
        "fixed_sections": sum(section.type == "fixed" for section in template.sections),
        "written_sections": sum(section.type == "written" for section in template.sections),
        "calculations": len(template.calculations),
        "cautions": len(template.cautions),
        "verified": template.verified,
    }


def shared(memory: Memory) -> dict[str, int]:
    template = memory.shared.template()
    names = [{field.name for field in kind.template().fields} for kind in memory.learned()]
    return {
        "fields": len(template.fields),
        "names_in_every_kind": len(set.intersection(*names)) if names else 0,
        "fixed_lines": sum(len(section.content.splitlines()) for section in template.sections),
        "headings": sum(bool(section.heading) for section in template.sections),
    }


def reproduce(kind: Kind | None, document: str, team: Team) -> dict[str, Any]:
    if kind is None or not kind.learned:
        return {"fixed_lines": 0, "reproduced": 0}
    with Run(WORKSPACE / "runs", "held_out") as run:
        step = run.step(LEARN, team.learner.name, "Reading off the held-out document's values")
        values = team.learner.values(step, kind.template(), prompts.record(document))
    lines = [line for part in Draft.start(kind, [], "", values).fixed for line in text.lines(part.body or "")]
    return {"fixed_lines": len(lines), "reproduced": sum(text.contains(document, line) for line in lines)}
