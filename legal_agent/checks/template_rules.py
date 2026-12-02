from legal_agent import text
from legal_agent.checks.findings import Check, Finding
from legal_agent.memory import Calculation, Template
from legal_agent.memory.formula import names
from legal_agent.memory.template import fill, placeholders


def verify(template: Template, documents: dict[str, str]) -> list[Check]:
    return [
        Check(name=name, findings=[Finding(severity="error", message=problem) for problem in rule(template, documents)])
        for name, rule in TEMPLATE_RULES.items()
    ]


def incomplete(template: Template, documents: dict[str, str]) -> list[str]:
    recorded = {record.name for record in template.records}
    problems = [] if template.sections else ["No sections have been defined"]
    if len(documents) < 2:
        problems.append("A pattern has to be seen in at least two documents, and this kind has only one")
    return problems + [f"{name} has no record of its field values" for name in documents if name not in recorded]


def undefined_placeholders(template: Template, documents: dict[str, str]) -> list[str]:
    defined = template.labels()
    return [
        f"The section {section.id} uses {{{name}}}, which is not a defined field"
        for section in template.sections
        if section.type == "fixed"
        for name in placeholders(section.content)
        if name not in defined
    ]


def undefined_operands(template: Template, documents: dict[str, str]) -> list[str]:
    defined = {field.name for field in template.fields}
    return [
        f"The calculation {calculation.name} = {calculation.formula} uses {name}, which is not a defined field"
        for calculation in template.calculations
        for name in names(calculation.formula)
        if name not in defined
    ]


def missing_headings(template: Template, documents: dict[str, str]) -> list[str]:
    return [
        f'Every past document has the heading "{heading}" but no section has it as its heading or in its content'
        for heading in text.common_headings(documents.values())
        if owner(template, heading) is None
    ]


def missing_labels(template: Template, documents: dict[str, str]) -> list[str]:
    written = text.normalise(" ".join(f"{section.heading} {section.content}" for section in template.sections)).lower()
    return [
        f'Every past document has a line starting "{label}:" but no section has it in its content'
        for label in text.common_labels(documents.values())
        if f"{label.lower()}:" not in written
    ]


def unreproduced_text(template: Template, documents: dict[str, str]) -> list[str]:
    records = [record for record in template.records if record.name in documents]
    labels = template.labels()
    problems = []
    for section in template.sections:
        for line in text.lines(section.content) if section.type == "fixed" else []:
            matched = sum(
                text.contains(documents[record.name], fill(line, record.values, labels)) for record in records
            )
            if records and not supported(matched, len(records)):
                problems.append(
                    f"In {section.id}, the line `{line}` filled with each document's recorded values matches only {matched} of {len(records)} past documents"
                )
    return problems


def wrong_calculations(template: Template, documents: dict[str, str]) -> list[str]:
    return [
        f"{calculation.name} = {calculation.formula} does not give the amounts written in the past documents"
        for calculation in unreliable_calculations(template, documents)
    ]


def unreliable_calculations(template: Template, documents: dict[str, str]) -> list[Calculation]:
    unreliable = []
    for calculation in template.calculations:
        results = [
            (record, template.calculate(record.values).get(calculation.name))
            for record in template.records
            if record.name in documents
        ]
        matched = sum(
            text.number(result) in text.numbers(documents[record.name]) for record, result in results if result
        )
        if not supported(matched, len(results)):
            unreliable.append(calculation)
    return unreliable


def personal_details(template: Template, documents: dict[str, str]) -> list[str]:
    kept = {
        "a field": " ".join(f"{field.description} {field.example}" for field in template.fields),
        "a section": " ".join(f"{section.heading} {section.content}" for section in template.sections),
        "a caution": " ".join(caution.text for caution in template.cautions),
        "a lesson": " ".join(f"{lesson.instruction} {lesson.evidence}" for lesson in template.lessons),
    }
    found = [
        f"A past document's {label} is written out in {where} of the template"
        for value, label in template.personal().items()
        for where, written in kept.items()
        if text.mentions(written, value)
    ]
    return list(dict.fromkeys(found))


def supported(matched: int, documents: int) -> bool:
    return matched >= 2 and matched * 2 >= documents


def owner(template: Template, heading: str) -> str | None:
    wanted = heading.lower()
    titled = next((section.id for section in template.sections if text.plain(section.heading).lower() == wanted), None)
    return titled or next(
        (section.id for section in template.sections if wanted in text.normalise(section.content).lower()), None
    )


TEMPLATE_RULES = {
    "The template has sections and a record for every past document": incomplete,
    "Every field used in the template is defined": undefined_placeholders,
    "Every calculation uses only defined fields": undefined_operands,
    "Every heading the past documents share is in the template": missing_headings,
    "Every labelled line the past documents share is in the template": missing_labels,
    "The fixed text, filled with each document's values, reproduces the past documents": unreproduced_text,
    "Every calculation gives the amounts written in the past documents": wrong_calculations,
    "No personal detail from a past document is written into the template": personal_details,
}
