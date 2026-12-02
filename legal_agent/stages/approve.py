from legal_agent.agents import Team
from legal_agent.draft import Approval
from legal_agent.memory import Kind, Memory
from legal_agent.runs import CODE, LEARN, YOU, Run


def approve(memory: Memory, kind: Kind, approval: Approval, team: Team, run: Run) -> None:
    run.note(LEARN, YOU, "Edited and approved a draft", f"{approval.changed} lines changed", kind=kind.name)
    kind.approve(approval.file_name, approval.document, approval.values)
    run.note(LEARN, CODE, "Added the approved document to the firm's memory", approval.file_name)
    team.learner.reflect(memory, kind, approval.changes, run)
