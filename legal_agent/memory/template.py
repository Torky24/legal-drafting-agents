import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, create_model, field_validator
from pydantic import Field as Described

from legal_agent.memory.formula import amount, evaluate, names
from legal_agent.text import PLACEHOLDER, contact, mentions, redact, shape

NAME = re.compile(r"[a-z][a-z0-9_]*")
NOT_NAME = re.compile(r"[^a-z0-9]+")
REVIEWER = "the reviewer"
SHORTEST_PERSONAL_VALUE = 4


def snake_case(name: str) -> str:
    cleaned = NOT_NAME.sub("_", name.lower()).strip("_")
    if not cleaned:
        raise ValueError("a name needs at least one letter or digit")
    return cleaned if cleaned[0].isalpha() else f"n_{cleaned}"


Name = Annotated[str, AfterValidator(snake_case)]


class Field(BaseModel):
    name: Name
    label: str
    type: Literal["text", "date", "amount", "number"]
    description: str
    example: str
    personal: bool = False


class Calculation(BaseModel):
    name: Name
    label: str
    formula: str

    @field_validator("formula")
    @classmethod
    def arithmetic(cls, formula: str) -> str:
        try:
            names(formula)
        except SyntaxError:
            raise ValueError(
                f"{formula!r} is not arithmetic. Use only field names, numbers, + - * / and parentheses, for example 6 * monthly_salary"
            )
        return formula


class Section(BaseModel):
    id: Name
    heading: str
    type: Literal["fixed", "written"]
    content: str


class Caution(BaseModel):
    text: str
    source: str


class Lesson(BaseModel):
    instruction: str
    evidence: str
    seen: int = 1


class Record(BaseModel):
    name: str
    origin: Literal["uploaded", "approved"]
    values: dict[str, str]


class Template(BaseModel):
    fields: list[Field] = []
    calculations: list[Calculation] = []
    sections: list[Section] = []
    cautions: list[Caution] = []
    lessons: list[Lesson] = []
    records: list[Record] = []
    verified: bool = False

    def labels(self) -> dict[str, str]:
        return {item.name: item.label for item in [*self.fields, *self.calculations]}

    def values_model(self) -> type[BaseModel]:
        properties = {
            field.name: (
                str | None,
                Described(description=f"{field.label} ({field.type}). {field.description} Example: {field.example}"),
            )
            for field in self.fields
        }
        return create_model("CaseValues", __config__=ConfigDict(extra="forbid"), **properties)

    def calculate(self, values: dict[str, str]) -> dict[str, str]:
        calculated = {}
        for calculation in self.calculations:
            try:
                calculated[calculation.name] = amount(evaluate(calculation.formula, values | calculated))
            except (ValueError, ZeroDivisionError):
                continue
        return calculated

    def fill(self, section: Section, values: dict[str, str]) -> str:
        return fill(section.content, values, self.labels())

    def remember(self, records: list[Record]) -> None:
        self.records = list(
            ({record.name: record for record in self.records} | {record.name: record for record in records}).values()
        )
        self.protect()

    def personal(self) -> dict[str, str]:
        labels = {field.name: field.label for field in self.fields if field.personal}
        found = {
            value: labels[name]
            for record in self.records
            for name, value in record.values.items()
            if name in labels and len(value) >= SHORTEST_PERSONAL_VALUE
        }
        return dict(sorted(found.items(), key=lambda item: -len(item[0])))

    def anonymise(self, text: str) -> str:
        for value, label in self.personal().items():
            text = redact(text, value, f"[{label}]")
        return text

    def protect(self) -> None:
        for field in self.fields:
            field.personal = field.personal or contact(field.example)
        known = self.personal()
        for field in self.fields:
            field.personal = field.personal or any(mentions(field.example, value) for value in known)
        for field in self.fields:
            field.example = shape(field.example) if field.personal else self.anonymise(field.example)
            field.description = self.anonymise(field.description)
        for section in self.sections:
            section.heading, section.content = self.anonymise(section.heading), self.anonymise(section.content)
        for caution in self.cautions:
            caution.text = self.anonymise(caution.text)
        for lesson in self.lessons:
            lesson.instruction, lesson.evidence = self.anonymise(lesson.instruction), self.anonymise(lesson.evidence)

    def adopt(self, learned: "Template") -> None:
        noted = [caution for caution in self.cautions if caution.source == REVIEWER]
        self.fields, self.calculations, self.sections = learned.fields, learned.calculations, learned.sections
        self.cautions, self.verified = learned.cautions + noted, learned.verified
        self.remember(learned.records)

    def note(self, cautions: list[str]) -> None:
        self.cautions += [Caution(text=text, source=REVIEWER) for text in cautions]

    def rename(self, changes: dict[str, str]) -> None:
        for field in self.fields:
            field.name = changes.get(field.name, field.name)
        for section in self.sections:
            section.content = PLACEHOLDER.sub(
                lambda match: f"{{{changes.get(match.group(1), match.group(1))}}}", section.content
            )
        for calculation in self.calculations:
            calculation.formula = NAME.sub(lambda match: changes.get(match.group(), match.group()), calculation.formula)
        for record in self.records:
            record.values = {changes.get(name, name): value for name, value in record.values.items()}


def placeholders(text: str) -> list[str]:
    return list(dict.fromkeys(PLACEHOLDER.findall(text)))


def fill(text: str, values: dict[str, str], labels: dict[str, str]) -> str:
    return PLACEHOLDER.sub(
        lambda match: values.get(match.group(1)) or f"[MISSING: {labels.get(match.group(1), match.group(1))}]", text
    )
