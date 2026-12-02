from dataclasses import asdict, dataclass, field, replace
from typing import Any

from legal_agent.memory import Kind, Lesson, Template

OMIT = "OMIT"


@dataclass
class Part:
    id: str
    heading: str
    type: str
    body: str | None
    guidance: str = ""
    omitted: bool = False


@dataclass
class Draft:
    kind: Kind
    template: Template
    lessons: list[Lesson]
    case_details: str
    values: dict[str, str]
    parts: list[Part]
    calculated: list[float] = field(default_factory=list)

    @classmethod
    def start(cls, kind: Kind, lessons: list[Lesson], case_details: str, values: dict[str, str]) -> "Draft":
        template = kind.template()
        values = values | template.calculate(values)
        parts = [
            Part(section.id, section.heading, "fixed", template.fill(section, values))
            if section.type == "fixed"
            else Part(section.id, section.heading, "written", None, guidance=template.fill(section, values))
            for section in template.sections
        ]
        return cls(kind, template, lessons, case_details, values, parts)

    @property
    def text(self) -> str:
        return assemble(self.parts)

    @property
    def skeleton(self) -> str:
        return assemble(
            [replace(part, body=None, omitted=False) if part.type == "written" else part for part in self.parts]
        )

    @property
    def fixed(self) -> list[Part]:
        return [part for part in self.parts if part.type == "fixed"]

    @property
    def written(self) -> list[Part]:
        return [part for part in self.parts if part.type == "written"]

    def write(self, part: Part, body: str) -> None:
        part.body, part.omitted = ("", True) if body.strip() == OMIT else (body.strip(), False)

    def dump(self) -> list[dict[str, Any]]:
        return [asdict(part) for part in self.parts]


def assemble(parts: list[Part]) -> str:
    blocks = ["\n\n".join(text for text in (part.heading, part.body) if text) for part in parts if not part.omitted]
    return "\n\n".join(block for block in blocks if block) + "\n"
