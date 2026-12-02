from legal_agent.agents.agent import Agent
from legal_agent.agents.board import DRAFTER, LAWYER, LEARNER, REVIEWER, Board
from legal_agent.agents.llm import LLM
from legal_agent.checks import Check
from legal_agent.draft import Draft
from legal_agent.prompts import instructions
from legal_agent.prompts import reviewer as prompts
from legal_agent.prompts.reviewer import Review
from legal_agent.runs import REVIEW


class Reviewer(Agent):
    def __init__(self, llm: LLM):
        super().__init__(REVIEWER, instructions.REVIEWER, llm)

    def review(self, draft: Draft, results: list[Check], board: Board) -> None:
        step = board.run.step(REVIEW, self.name, "Reviewing the draft with a fresh context")
        inbox = [message.text for message in board.take(self.name)]
        found = self.ask(step, prompts.review(draft, results, inbox), Review)
        written = {part.id for part in draft.written}
        fixable = [finding for finding in found.for_drafter if finding.section in written]
        unfixable = [finding for finding in found.for_drafter if finding.section not in written]
        addressed = {
            DRAFTER: fixable,
            LEARNER: found.for_learner,
            LAWYER: found.for_lawyer + unfixable + found.for_learner,
        }
        counts = f"{len(fixable)} for the drafter, {len(found.for_learner)} for the learner, {len(addressed[LAWYER])} for you"
        step.done("Reviewed the draft", counts)
        for to, findings in addressed.items():
            for finding in findings:
                board.post(self.name, to, f"{finding.issue} {finding.suggestion}", finding.section)
