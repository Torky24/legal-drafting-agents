from datetime import timedelta

from legal_agent import text
from legal_agent.checks.findings import Check, Finding
from legal_agent.checks.template_rules import owner
from legal_agent.draft import Draft, Part


def check(draft: Draft) -> list[Check]:
    documents = list(draft.kind.sources().values())
    written = [part for part in draft.written if not part.omitted]
    grounded = (
        text.numbers(draft.case_details)
        | text.numbers(" ".join(draft.values.values()))
        | {round(value, 2) for value in draft.calculated}
    )
    return [
        Check(
            name="Every section of the template is in the draft",
            findings=[finding for part in written for finding in unwritten(part)],
        ),
        Check(name="Every heading the firm always uses is in the draft", findings=dropped_headings(draft, documents)),
        Check(name="Nothing is left for you to supply", findings=missing_information(draft)),
        Check(name="Every field value is in the case details", findings=unsupported_values(draft)),
        Check(
            name="Every amount comes from the case details or a calculation",
            findings=[finding for part in written for finding in ungrounded_amounts(part, grounded)],
        ),
        Check(
            name="Every citation appears in the firm's past documents",
            findings=[
                finding for part in written for finding in unfamiliar_citations(part, draft.case_details, documents)
            ],
        ),
        Check(
            name="Every date comes from the case details",
            findings=[finding for part in written for finding in ungrounded_dates(part, draft)],
        ),
        Check(
            name="No personal detail from a past document is in the draft",
            findings=[finding for part in written for finding in leaked_details(part, draft)],
        ),
    ]


def unwritten(part: Part) -> list[Finding]:
    if (part.body or "").strip():
        return []
    return [
        Finding(
            severity="error", section=part.id, message=f"The section {part.heading or part.id} has not been written"
        )
    ]


def dropped_headings(draft: Draft, documents: list[str]) -> list[Finding]:
    present = text.normalise(draft.text).lower()
    return [
        Finding(
            severity="error",
            section=owner(draft.template, heading),
            message=f'The heading "{heading}" is in every past document but not in the draft',
        )
        for heading in text.common_headings(documents)
        if heading.lower() not in present
    ]


def missing_information(draft: Draft) -> list[Finding]:
    items = sorted({item.strip() for part in draft.parts for item in text.MISSING.findall(part.body or "")})
    unfilled = sorted({name for part in draft.written for name in text.PLACEHOLDER.findall(part.body or "")})
    return [Finding(severity="warning", message=f"You need to supply: {item}") for item in items] + [
        Finding(severity="error", message=f"The draft still contains the unfilled placeholder {{{name}}}")
        for name in unfilled
    ]


def unsupported_values(draft: Draft) -> list[Finding]:
    labels, calculated = draft.template.labels(), draft.template.calculate(draft.values)
    return [
        Finding(
            severity="warning",
            message=f"{labels.get(name, name)} was filled in as {value}, which the case details do not say as written",
        )
        for name, value in draft.values.items()
        if name not in calculated and not text.stated(draft.case_details, value)
    ]


def ungrounded_amounts(part: Part, grounded: set[float]) -> list[Finding]:
    return [
        Finding(
            severity="error",
            section=part.id,
            message=f"In {part.heading}, the amount €{amount} is neither among the case's values nor a result of the calculate tool",
        )
        for amount in text.euro_amounts(part.body or "")
        if (value := text.number(amount)) is not None and value not in grounded
    ]


def unfamiliar_citations(part: Part, case_details: str, documents: list[str]) -> list[Finding]:
    familiar = {citation for source in [*documents, case_details] for citation in text.citations(source)}
    return [
        Finding(
            severity="warning",
            section=part.id,
            message=f"{citation} is cited in {part.heading} but in none of the firm's past documents; verify it",
        )
        for citation in sorted(text.citations(part.body or "") - familiar)
    ]


def ungrounded_dates(part: Part, draft: Draft) -> list[Finding]:
    given = text.dates(draft.case_details) | text.dates(" ".join(draft.values.values()))
    grounded = given | {day + timedelta(days=offset) for day in given for offset in (-1, 1)}
    return [
        Finding(
            severity="warning",
            section=part.id,
            message=f"{day:%B %-d, %Y} appears in {part.heading} but is not a date from the case details or the day next to one",
        )
        for day in sorted(text.dates(part.body or "") - grounded)
    ]


def leaked_details(part: Part, draft: Draft) -> list[Finding]:
    given = set(draft.values.values())
    return [
        Finding(
            severity="error",
            section=part.id,
            message=f"{part.heading} contains {value}, the {label.lower()} of a past document, which this case does not give",
        )
        for value, label in draft.template.personal().items()
        if value not in given and text.mentions(part.body or "", value) and not text.stated(draft.case_details, value)
    ]
