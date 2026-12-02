from legal_agent.agents import Team
from legal_agent.checks import errors, verify
from legal_agent.memory import Kind, Memory
from legal_agent.memory.shared import agreed_names, common
from legal_agent.runs import CODE, LEARN, YOU, Run


def learn(memory: Memory, team: Team, run: Run) -> None:
    learner = team.learner
    uploads = memory.inbox()
    if uploads:
        run.note(LEARN, YOU, f"Added {len(uploads)} documents", ", ".join(uploads))
        learner.sort(memory, uploads, run)
    for kind in memory.unlearned():
        learner.learn(kind, memory.vocabulary(kind), run)
    share(memory, run)


def share(memory: Memory, run: Run) -> None:
    kinds = memory.learned()
    if len(kinds) < 2:
        memory.share([], [])
        return
    changes = agreed_names([kind.template() for kind in kinds])
    renamed = sum(rename(kind, change) for kind, change in zip(kinds, changes))
    fields, sections = common([kind.template() for kind in kinds])
    memory.share(fields, sections)
    lines = sum(len(section.content.splitlines()) for section in sections)
    shared = f"{len(fields)} fields and {lines} lines of fixed text are the same in every kind"
    title = f"Worked out what all {len(kinds)} kinds of document share"
    run.note(LEARN, CODE, title, f"{shared}; {renamed} renamed so every kind uses one name")


def rename(kind: Kind, changes: dict[str, str]) -> int:
    if not changes:
        return 0
    template = kind.template()
    template.rename(changes)
    if errors(verify(template, kind.sources())):
        return 0
    kind.save(template)
    return len(changes)
