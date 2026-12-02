import re
from typing import Literal

from pydantic import BaseModel, Field

from legal_agent import text
from legal_agent.agents.agent import Tool
from legal_agent.draft import Draft
from legal_agent.memory import Kind, Lesson, Memory
from legal_agent.memory.formula import amount, evaluate

SNAKE_CASE = r"^[a-z][a-z0-9_]*$"
OPERATOR = re.compile(r"[-+*/]")
MULTIPLIER = 100
Scope = Literal["this_kind", "every_kind"]


class ClassifyDocument(BaseModel):
    name: str = Field(description="File name of the uploaded document")
    kind: str | None = Field(
        pattern=SNAKE_CASE,
        description="snake_case name of the kind of legal document, reusing an existing kind when it fits. null when this is not a finished legal document, such as notes or a case brief.",
    )
    reason: str = Field(description="One sentence on why")


class Filed(BaseModel):
    name: str
    kind: str | None
    learned_from: bool


class Calculate(BaseModel):
    expression: str = Field(
        description="Arithmetic on amounts from the case details, using + - * / and parentheses, for example 180000 + 45000"
    )


class Calculated(BaseModel):
    expression: str
    result: str


class RecordLesson(BaseModel):
    instruction: str = Field(description="What to do when drafting, as one instruction")
    evidence: str = Field(description="The lawyer's change that showed it")
    applies_to: Scope = Field(
        description="every_kind for how the firm writes any document, such as date format, tone or the signature block; this_kind for anything about this kind of document"
    )
    repeats: int | None = Field(description="Number of the existing lesson this repeats, or null for a new lesson")


class LessonRecorded(BaseModel):
    applies_to: Scope
    times_seen: int


def classify_document(memory: Memory) -> Tool:
    def file(arguments: ClassifyDocument) -> Filed:
        if arguments.name not in memory.inbox():
            raise ValueError(f"There is no uploaded document called {arguments.name}")
        memory.file(arguments.name, arguments.kind)
        return Filed(name=arguments.name, kind=arguments.kind, learned_from=arguments.kind is not None)

    return Tool(
        "classify_document",
        "File an uploaded document under the kind of legal document it is",
        ClassifyDocument,
        Filed,
        file,
    )


def calculate(draft: Draft) -> Tool:
    given = text.numbers(draft.case_details) | text.numbers(" ".join(draft.values.values()))

    def work_out(arguments: Calculate) -> Calculated:
        known = given | {round(value, 2) for value in draft.calculated}
        invented = sorted(number for number in text.numbers(arguments.expression) - known if number > MULTIPLIER)
        if invented or not OPERATOR.search(arguments.expression):
            raise ValueError(
                f"Combine amounts from the case details. Not among them: {invented or arguments.expression}"
            )
        result = evaluate(arguments.expression)
        draft.calculated.append(result)
        return Calculated(expression=arguments.expression, result=amount(result))

    return Tool(
        "calculate",
        "Evaluate arithmetic. An amount that is not among the case's values must come from here.",
        Calculate,
        Calculated,
        work_out,
    )


def record_lesson(kind: Kind, shared: Kind) -> Tool:
    holders: dict[Scope, Kind] = {"this_kind": kind, "every_kind": shared}
    listed = [(scope, index) for scope, holder in holders.items() for index in range(len(holder.template().lessons))]

    def record(arguments: RecordLesson) -> LessonRecorded:
        if arguments.repeats is None:
            anonymise = kind.template().anonymise
            lesson = Lesson(instruction=anonymise(arguments.instruction), evidence=anonymise(arguments.evidence))
            holders[arguments.applies_to].update(lambda template: template.lessons.append(lesson))
            return LessonRecorded(applies_to=arguments.applies_to, times_seen=1)
        if not 1 <= arguments.repeats <= len(listed):
            raise ValueError(f"There is no lesson number {arguments.repeats}")
        scope, index = listed[arguments.repeats - 1]
        lessons = (
            holders[scope]
            .update(lambda template: setattr(template.lessons[index], "seen", template.lessons[index].seen + 1))
            .lessons
        )
        return LessonRecorded(applies_to=scope, times_seen=lessons[index].seen)

    return Tool(
        "record_lesson",
        "Record what a lawyer's edit teaches, or count a repeat of an existing lesson",
        RecordLesson,
        LessonRecorded,
        record,
    )
