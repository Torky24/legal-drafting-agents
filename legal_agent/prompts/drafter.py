from pydantic import BaseModel

from legal_agent import text
from legal_agent.checks import Finding
from legal_agent.draft import Draft, Part
from legal_agent.memory import Kind
from legal_agent.prompts.format import cautions, numbered

CHOOSE = """\
A lawyer described a new case. Decide which kind of document from the firm's memory it calls for.

Kinds of document in the firm's memory:

{kinds}

Give the name of the one that fits. Give null when none of them fits, and say what is needed instead; \
do not pick the closest one.

Case details:

{case_details}
"""


EXTRACT = """\
Fill in the template's fields for a new case. Your reply has one entry per field.

Give each value exactly as it should appear in the document, in the same form as the field's example. \
Use null when the case details do not give the value; never guess or carry a value over from an example.

Case details:

{case_details}
"""


WRITE = """\
You are drafting a new {kind} for the case below. Code has already filled in the fixed sections \
exactly; you write the body of one of the remaining sections.

Reply with the body of that one section in markdown and nothing else: no heading (code adds it), no \
preface, no closing note. Follow the section's guidance and reuse the firm's wording where it gives \
some. If the guidance says the section appears only in some cases and this case is not one of them, \
reply with the single word OMIT and the section is left out.
"""

GROUNDING = """\
Every name, date and event has to come from the case details. Where the section needs a detail the \
case details do not give, write [MISSING: what is needed] in its place rather than inventing it. Every \
amount has to be one of the values listed below or a result of the calculate tool; amounts from \
anywhere else are rejected.
"""

CONTEXT = """\
Case details:

{case_details}

Values for this case:

{values}

Cautions from past documents, which must not be repeated:

{cautions}

Lessons from lawyers' corrections (seen once: a suggestion; seen twice or more: a rule):

{lessons}

One of the firm's past documents of this kind, with its personal details replaced by [labels], for \
tone and level of detail only; none of its facts belong in the new document:

{example}

{standing}

{skeleton}

"""


SECTION = """\
Write the body of the section {heading}.

Guidance from the firm's memory:

{guidance}
{problems}"""


REVISE = """\
You drafted a new {kind} for the case below, and the reviewer has read it. Decide for yourself whether \
the reviewer is right about one of your sections, using only the case details.
"""

REVISION = """\
The reviewer wrote this to you about the section {heading}:

{notes}

Your version of the section is:

{body}

The firm's guidance for the section:

{guidance}

If the reviewer is right, reply with the corrected body of the section, changing only what the notes \
require. If the case details already support the section as it stands, set body to null and the section \
stays as it is. Either way, answer the reviewer in one or two sentences: what you changed, or why the \
section should stand. The lawyer reads your answer next to the reviewer's note.
"""


class Revision(BaseModel):
    body: str | None
    reply: str


class Choice(BaseModel):
    kind: str | None
    reason: str


def choose(kinds: list[Kind], case_details: str) -> str:
    described = [
        f"- {kind.name}: sections {', '.join(text.plain(section.heading) for section in kind.template().sections[:6])}"
        for kind in kinds
    ]
    return CHOOSE.format(kinds="\n".join(described) or "None yet.", case_details=case_details)


def extract(case_details: str) -> str:
    return EXTRACT.format(case_details=case_details)


def brief(draft: Draft) -> str:
    standing = "The new document as it stands, with the written sections still empty:"
    return WRITE.format(kind=draft.kind.label) + "\n" + GROUNDING + "\n" + context(draft, standing, draft.skeleton)


def revision(draft: Draft, part: Part, notes: list[str]) -> str:
    lead = REVISE.format(kind=draft.kind.label) + "\n" + GROUNDING + "\n"
    asked = REVISION.format(
        heading=text.plain(part.heading) or "the opening",
        notes="\n".join(f"- {note}" for note in notes),
        body=part.body,
        guidance=part.guidance,
    )
    return lead + context(draft, "The new document as it stands:", draft.text) + asked


def context(draft: Draft, standing: str, document: str) -> str:
    return CONTEXT.format(
        case_details=draft.case_details,
        values=valued(draft),
        cautions=cautions(draft.template),
        lessons=numbered(draft.lessons),
        example=example(draft),
        standing=standing,
        skeleton=document,
    )


def valued(draft: Draft) -> str:
    labels = draft.template.labels()
    return "\n".join(f"- {labels.get(name, name)}: {value}" for name, value in draft.values.items()) or "None."


def example(draft: Draft) -> str:
    return draft.template.anonymise(next(iter(draft.kind.sources().values()), ""))


def section(part: Part, problems: list[Finding]) -> str:
    return SECTION.format(
        heading=text.plain(part.heading) or "the opening",
        guidance=part.guidance,
        problems=earlier_version(part, problems),
    )


def earlier_version(part: Part, problems: list[Finding]) -> str:
    if not problems:
        return ""
    reasons = "\n".join(f"- {finding.message}" for finding in problems)
    return f"\nYour earlier version of this section was:\n\n{part.body}\n\nIt had these problems, so fix them:\n\n{reasons}"
