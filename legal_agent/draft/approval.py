from difflib import unified_diff
from pathlib import Path

from pydantic import BaseModel


class Approval(BaseModel):
    name: str
    document: str
    values: dict[str, str]
    original: str | None = None

    @property
    def file_name(self) -> str:
        return f"{Path(self.name).stem}.md"

    @property
    def edited(self) -> bool:
        return self.original is not None and self.original != self.document

    @property
    def changed(self) -> int:
        return sum(line[:1] in "+-" for line in self.changes[2:])

    @property
    def changes(self) -> list[str]:
        return list(
            unified_diff(
                (self.original or "").splitlines(), self.document.splitlines(), "draft", "lawyer's version", lineterm=""
            )
        )
