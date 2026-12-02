from pydantic import BaseModel

from legal_agent.runs import YOU, EventType, Run

LEARNER, DRAFTER, REVIEWER, LAWYER = "learner", "drafter", "reviewer", YOU


class Message(BaseModel):
    sender: str
    to: str
    text: str
    section: str | None = None


class Board:
    def __init__(self, run: Run, stage: str):
        self.run = run
        self.stage = stage
        self.waiting: list[Message] = []

    def post(self, sender: str, to: str, text: str, section: str | None = None) -> None:
        message = Message(sender=sender, to=to, text=text, section=section)
        self.waiting.append(message)
        self.run.emit(EventType.MESSAGE_POSTED, stage=self.stage, **message.model_dump())

    def take(self, to: str) -> list[Message]:
        taken = [message for message in self.waiting if message.to == to]
        self.waiting = [message for message in self.waiting if message.to != to]
        return taken
