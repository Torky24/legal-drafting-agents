from dataclasses import dataclass

from legal_agent.agents.drafter import Drafter
from legal_agent.agents.learner import Learner
from legal_agent.agents.llm import LLM
from legal_agent.agents.reviewer import Reviewer


@dataclass(frozen=True)
class Team:
    learner: Learner
    drafter: Drafter
    reviewer: Reviewer

    @classmethod
    def of(cls, llm: LLM) -> "Team":
        return cls(Learner(llm), Drafter(llm), Reviewer(llm))
