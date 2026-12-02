from collections.abc import Callable
from pathlib import Path
from threading import RLock

from pydantic import TypeAdapter

from legal_agent.memory.template import Record, Template

DOCUMENTS = "documents"
TEMPLATE_FILE = "template.json"
RECORDS_FILE = "records.json"
RECORDS = TypeAdapter(list[Record])
WRITING = RLock()


class Kind:
    def __init__(self, root: Path):
        self.root = root
        self.name = root.name
        self.label = root.name.replace("_", " ")

    @property
    def learned(self) -> bool:
        return self.template().verified

    def template(self) -> Template:
        pattern, records = self.root / TEMPLATE_FILE, self.root / RECORDS_FILE
        template = Template.model_validate_json(pattern.read_text()) if pattern.exists() else Template()
        if records.exists():
            template.records = RECORDS.validate_json(records.read_text())
        return template

    def save(self, template: Template) -> None:
        template.protect()
        with WRITING:
            self.write(RECORDS_FILE, RECORDS.dump_json(template.records, indent=2).decode())
            self.write(TEMPLATE_FILE, template.model_dump_json(indent=2, exclude={"records"}))

    def write(self, name: str, text: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        unfinished = self.root / f"{name}.writing"
        unfinished.write_text(text)
        unfinished.replace(self.root / name)

    def update(self, change: Callable[[Template], None]) -> Template:
        with WRITING:
            template = self.template()
            change(template)
            self.save(template)
        return template

    def documents(self) -> dict[str, str]:
        return read_folder(self.root / DOCUMENTS)

    def sources(self) -> dict[str, str]:
        approved = {record.name for record in self.template().records if record.origin == "approved"}
        return {name: text for name, text in self.documents().items() if name not in approved}

    def add(self, name: str, text: str) -> None:
        write_file(self.root / DOCUMENTS, name, text)

    def unlearned(self) -> list[str]:
        template = self.template()
        recorded = {record.name for record in template.records} if template.verified else set()
        return [name for name in self.documents() if name not in recorded]

    def approve(self, name: str, text: str, values: dict[str, str]) -> None:
        self.add(name, text)
        self.update(lambda template: template.remember([Record(name=name, origin="approved", values=values)]))


def read_folder(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text() for path in sorted(folder.glob("*")) if path.is_file()}


def write_file(folder: Path, name: str, text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / Path(name).name).write_text(text)
