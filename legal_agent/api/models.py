from pydantic import BaseModel


class Settings(BaseModel):
    model: str
    prices: dict[str, dict[str, float]]


class Example(BaseModel):
    name: str
    text: str


class KindSummary(BaseModel):
    name: str
    documents: list[str]
    unlearned: list[str]
    learned: bool


class Overview(BaseModel):
    uploads: list[str]
    kinds: list[KindSummary]


class Case(BaseModel):
    case_details: str


class RunStarted(BaseModel):
    run_id: str | None
