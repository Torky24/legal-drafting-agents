from collections.abc import Iterable

from pydantic import BaseModel, field_validator

from legal_agent import text
from legal_agent.checks import Check, describe
from legal_agent.memory import Caution, Field, Kind, Lesson, Section, Template
from legal_agent.prompts.format import cautions, listed, numbered, outline, titled

PREVIEW_CHARACTERS = 700


SORT = """\
New documents were uploaded. The start of each is shown below.

File every one of them with classify_document, all in the same turn. Documents are the same kind when \
they are the same legal instrument with the same structure, whatever the parties or facts. Reuse an \
existing kind when a document fits it, and name a new kind in snake_case after the document's own title \
when none fits. Pass null for anything that is not a finished legal document, such as notes or a \
description of a case, so it is not learned from.

Kinds of document already in the firm's memory: {existing}.

{previews}

Reply in one sentence with how you sorted them.
"""


LEARN = """\
These are the firm's past documents of one kind: {kind}.

{documents}
{existing}{shared}
"""


EXISTING = """
A template already exists from earlier documents of this kind:

{template}

Keep what still holds, and change or add only where the documents above show something it lacks or \
contradict it.
"""


SHARED = """
The firm's other kinds of document already use these fields, and have this fixed text in common:

{template}

Where the documents above hold the same piece of information, use the same field name, label and type, \
so one thing has one name in every kind. Where they have the same headings and lines, use the same wording.
"""


FIELDS = """\
List the fields: every piece of information that changes from case to case in these documents, such as \
names, addresses, reference numbers, dates and amounts. One field per distinct piece of information, in \
the order it first appears. Name each in snake_case. Give amounts as they are written but without the \
currency symbol, and take each example from one of the documents exactly as written there. Include only \
values that stand on their own in the document; facts told in running prose are not fields. A field is \
something any case of this kind could have, so an item only one document has, such as one case's \
particular loss, is not a field.

Mark a field personal when its value identifies a particular person or company or is private to them: \
a name, an address, a telephone number or e-mail address, an employee, case or registration number, a \
salary. A court, a statute or a kind of contract is not personal. Code removes every personal value \
from what the firm's memory keeps as a pattern, so nothing of one client is carried into another's \
document.
"""


SECTIONS = """\
The fields have been defined:

{fields}

Now list the sections of this kind of document, in the order the documents have them, each with its \
heading line exactly as written, including its # marks.

Code compared the documents and found these headings in every one of them, in this order: {headings}. \
Each of them has to be the heading of a section, or be named in the content of the section it sits inside.

Code also found lines starting with these labels in every one of them: {labels}. Each label has to \
appear, exactly as written, in the content of the section its line belongs to.

A section is fixed when its body is the same in every document apart from field values. Give that body \
with each changing value replaced by its {{field_name}}, using only the fields above, and keep the \
labels, emphasis, line breaks and separator lines exactly as the documents have them. A heading that has \
only further headings under it is a fixed section with empty content.

A section is written when someone composes its body for each case. Give guidance instead: what it \
covers and in what order, the sub-headings and wording the firm reuses (quoted exactly), what appears \
only in some cases and what triggers it, and how detailed it is. A section that only some documents \
have is a written section whose guidance says when it applies.

Code will fill each fixed section with every past document's own values and compare the result with \
that document, line by line, so a fixed line has to match the documents exactly.
"""


EXTRAS = """\
The fields have been defined:

{fields}

List three things.

Calculations: every amount these documents work out from other values, such as a severance figure that \
is a number of monthly salaries, or a total that is the sum of its items. A formula may contain only \
field names, numbers, + - * / and parentheses, for example 6 * monthly_salary or \
item_one + item_two + item_three. No function names, no words, no equals sign. Code will run each \
formula on every past document's values and compare the result with the amount that document states. \
It keeps a formula that holds in most of the documents, so one document that departs from the others \
is no reason to leave a formula out.

Operands: when a formula needs a value the documents state but the list above lacks, such as a salary \
given in a sentence, define it here as a new field and use its name in the formula, and mark it personal when it is private to a \
person or company, as a salary is. Leave this empty when the list above is enough.

Cautions: anything in these documents that looks like a mistake or an inconsistency and must not be \
copied into new documents, such as dates that cannot be right given the other dates, a statute named \
differently in different documents, or a stated period that does not match the dates. Name the document \
each one is in.
"""


RECORD = """\
Give this past document's value for every field, exactly as written in it. Use null for a field the \
document does not have.

{document}
"""


REPAIR = """\
The template built from these documents failed these checks:

{problems}

This is the template:

{template}

Reply with the whole template again, corrected so the checks pass. Change only what the problems require.
"""


NOTES = """\
The reviewer read a new draft of a {kind} and sent you these notes. They are about the firm's template or \
its past documents, not about that one case:

{notes}

Cautions already in the firm's memory for this kind of document:

{cautions}

Reply with the cautions to add to the memory: one for each note that describes a concrete mistake a \
drafter could repeat when writing a section, and that no existing caution already covers. Leave out \
anything about the document's language or layout and anything a lawyer has to decide. Word each as a general caution, \
without the names or facts of the case that was reviewed. Reply with an empty list when nothing is new.
"""


REFLECT = """\
A lawyer edited a draft the drafter wrote. Work out what the changes below teach.

Some changes only correct this one case: a fact that was wrong, or a detail only this matter has. Those \
teach nothing general and are not recorded. Other changes show how the lawyer wants this kind of \
document written: wording they prefer, something they always add or remove, an order they want. Those \
are lessons.

Call record_lesson once for each lesson, all in the same turn. A lesson about how the firm writes any \
document, such as how dates are written, tone or the signature block, applies to every kind; a lesson \
about this kind of document's content applies to this kind. When a change repeats a lesson already \
recorded, pass that lesson's number so it is counted again instead of duplicated.

Lessons already recorded:

{lessons}

The lawyer's changes:

{changes}

Reply in two or three sentences with what you recorded and what you chose not to record.
"""


class Fields(BaseModel):
    fields: list[Field]

    @field_validator("fields")
    @classmethod
    def named_once(cls, fields: list[Field]) -> list[Field]:
        return unique(fields, [field.name for field in fields], "field name")

    def summary(self) -> str:
        return f"Found {len(self.fields)} fields"


class Sections(BaseModel):
    sections: list[Section]

    @field_validator("sections")
    @classmethod
    def identified_once(cls, sections: list[Section]) -> list[Section]:
        return unique(sections, [section.id for section in sections], "section id")

    def summary(self) -> str:
        return f"Found {len(self.sections)} sections"


class ProposedCalculation(BaseModel):
    name: str
    label: str
    formula: str


class Extras(BaseModel):
    calculations: list[ProposedCalculation]
    operands: list[Field]
    cautions: list[Caution]

    def summary(self) -> str:
        return f"Found {len(self.calculations)} calculations and {len(self.cautions)} cautions"


class Correction(BaseModel):
    fields: list[Field]
    sections: list[Section]

    def summary(self) -> str:
        return "Corrected the template"


class Cautions(BaseModel):
    cautions: list[str]


def unique(items: list, names: list[str], what: str) -> list:
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"Each {what} may be used once. Used more than once: {', '.join(repeated)}")
    return items


def sort(kinds: list[Kind], uploads: dict[str, str]) -> str:
    existing = ", ".join(kind.name for kind in kinds) or "none yet"
    return SORT.format(
        existing=existing, previews=titled({name: document[:PREVIEW_CHARACTERS] for name, document in uploads.items()})
    )


def learn(kind: Kind, others: Template) -> str:
    known = kind.template()
    return LEARN.format(
        kind=kind.name,
        documents=titled(kind.documents()),
        existing=EXISTING.format(template=outline(known)) if known.verified else "",
        shared=SHARED.format(template=outline(others)) if others.fields and not known.verified else "",
    )


def sections(fields: list[Field], documents: Iterable[str]) -> str:
    documents = list(documents)
    headings = "; ".join(text.common_headings(documents))
    labels = "; ".join(f"{label}:" for label in text.common_labels(documents))
    return SECTIONS.format(fields=listed(fields), headings=headings, labels=labels)


def extras(fields: list[Field]) -> str:
    return EXTRAS.format(fields=listed(fields))


def record(document: str) -> str:
    return RECORD.format(document=document)


def repair(template: Template, results: list[Check]) -> str:
    return REPAIR.format(problems=describe(results), template=outline(template))


def notes(kind: Kind, messages: list[str]) -> str:
    return NOTES.format(
        kind=kind.label,
        notes="\n".join(f"- {message}" for message in messages),
        cautions=cautions(kind.template()),
    )


def reflect(lessons: list[Lesson], changes: list[str]) -> str:
    return REFLECT.format(lessons=numbered(lessons), changes="\n".join(changes))
