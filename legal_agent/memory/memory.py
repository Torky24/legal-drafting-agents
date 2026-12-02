from pathlib import Path

from legal_agent.memory.kind import Kind, read_folder, write_file
from legal_agent.memory.template import Field, Lesson, Section, Template

INBOX = "_inbox"
SET_ASIDE = "_set_aside"
SHARED = "_shared"


class Memory:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.shared = Kind(self.root / SHARED)

    def inbox(self) -> dict[str, str]:
        return read_folder(self.root / INBOX)

    def set_aside(self) -> dict[str, str]:
        return read_folder(self.root / SET_ASIDE)

    def upload(self, name: str, text: str) -> None:
        write_file(self.root / INBOX, name, text)

    def discard(self, name: str) -> None:
        (self.root / INBOX / Path(name).name).unlink(missing_ok=True)

    def file(self, name: str, kind: str | None) -> None:
        text = self.inbox()[name]
        if kind is None:
            write_file(self.root / SET_ASIDE, name, text)
        else:
            Kind(self.root / kind).add(name, text)
        self.discard(name)

    def kinds(self) -> list[Kind]:
        if not self.root.exists():
            return []
        return [Kind(path) for path in sorted(self.root.iterdir()) if path.is_dir() and not path.name.startswith("_")]

    def kind(self, name: str) -> Kind | None:
        return next((kind for kind in self.kinds() if kind.name == name), None)

    def learned(self) -> list[Kind]:
        return [kind for kind in self.kinds() if kind.learned]

    def unlearned(self) -> list[Kind]:
        return [kind for kind in self.kinds() if kind.unlearned()]

    def vocabulary(self, kind: Kind) -> Template:
        others = [other.template() for other in self.learned() if other.name != kind.name]
        fields = {field.name: field for template in reversed(others) for field in template.fields}
        return Template(fields=list(fields.values()), sections=self.shared.template().sections)

    def share(self, fields: list[Field], sections: list[Section]) -> None:
        lessons = self.shared.template().lessons
        self.shared.save(Template(fields=fields, sections=sections, lessons=lessons, verified=bool(sections)))

    def lessons(self, kind: Kind) -> list[Lesson]:
        return kind.template().lessons + self.shared.template().lessons
