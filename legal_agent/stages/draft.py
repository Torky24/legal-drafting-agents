from legal_agent.agents import LAWYER, Board, Team
from legal_agent.checks import check, errors
from legal_agent.draft import Draft
from legal_agent.memory import Kind, Memory
from legal_agent.runs import CODE, DRAFT, REVIEW, YOU, Run


def draft(memory: Memory, case_details: str, team: Team, run: Run) -> Draft:
    learner, drafter, reviewer = team.learner, team.drafter, team.reviewer
    board = Board(run, REVIEW)
    run.note(DRAFT, YOU, "Described the case", f"{len(case_details.split())} words")
    kind = drafter.choose(memory, case_details, run)
    values = drafter.extract(kind.template(), case_details, run)
    document = start(kind, memory, case_details, values, run)
    results = drafter.write(document, run)

    with run.tolerate():
        drafter.hand_off(document, results, board)
        reviewer.review(document, results, board)
        drafter.revise(document, board)
        learner.remember(kind, board)
    hand_over(document, board)
    return document


def start(kind: Kind, memory: Memory, case_details: str, values: dict[str, str], run: Run) -> Draft:
    document = Draft.start(kind, memory.lessons(kind), case_details, values)
    filled = f"{len(document.fixed)} sections, word for word from the template"
    run.note(DRAFT, CODE, "Filled in the fixed sections", filled, parts=document.dump(), values=document.values)
    return document


def hand_over(document: Draft, board: Board) -> None:
    failing = errors(check(document))
    title = "Your turn: the checks are still failing" if failing else "Your turn: read, edit or approve the draft"
    board.run.note(
        REVIEW,
        YOU,
        title,
        status="failed" if failing else "waiting",
        document=document.text,
        values=document.values,
        parts=document.dump(),
        notes=[note.model_dump() for note in board.take(LAWYER)],
    )
