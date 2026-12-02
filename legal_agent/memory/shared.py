from collections import Counter

from legal_agent.memory.template import Field, Section, Template, placeholders, snake_case
from legal_agent.text import HEADING, PLACEHOLDER

OPENING = ""

Line = tuple[str, str]


def agreed_names(templates: list[Template]) -> list[dict[str, str]]:
    labelled = [labelled_lines(template) for template in templates]
    changes: list[dict[str, str]] = [{} for template in templates]
    for key in labelled[0]:
        if not all(key in lines for lines in labelled):
            continue
        for used in zip(*(lines[key] for lines in labelled)):
            agreed = Counter(used).most_common(1)[0][0]
            for change, own in zip(changes, used):
                change.setdefault(own, agreed)
    return [safe(template, change) for template, change in zip(templates, changes)]


def common(templates: list[Template]) -> tuple[list[Field], list[Section]]:
    first, *others = templates
    sections = common_sections(first, others)
    used = {name for section in sections for name in placeholders(section.content)}
    return [field for field in first.fields if field.name in used], sections


def outline(template: Template) -> dict[str, list[str]]:
    under: dict[str, list[str]] = {OPENING: []}
    current = OPENING
    for section in template.sections:
        body = section.content if section.type == "fixed" else ""
        for line in map(str.strip, [section.heading, *body.splitlines()]):
            heading = HEADING.match(line)
            if heading:
                current = OPENING if len(heading.group(1)) == 1 else line
                under.setdefault(current, [])
            elif line.strip("-"):
                under[current].append(line)
    return under


def labelled_lines(template: Template) -> dict[Line, list[str]]:
    found = [
        ((heading, PLACEHOLDER.sub("{}", line)), PLACEHOLDER.findall(line))
        for heading, lines in outline(template).items()
        for line in lines
        if PLACEHOLDER.search(line) and any(character.isalnum() for character in PLACEHOLDER.sub("", line))
    ]
    seen = Counter(key for key, names in found)
    return {key: names for key, names in found if seen[key] == 1}


def safe(template: Template, change: dict[str, str]) -> dict[str, str]:
    targets = Counter(change.values())
    taken = set(template.labels())
    return {
        own: agreed for own, agreed in change.items() if own != agreed and agreed not in taken and targets[agreed] == 1
    }


def common_sections(first: Template, others: list[Template]) -> list[Section]:
    outlines = [outline(template) for template in others]
    sections = []
    for heading, lines in outline(first).items():
        if not all(heading in other for other in outlines):
            continue
        common = [line for line in lines if all(line in other[heading] for other in outlines)]
        if heading or common:
            sections.append(
                Section(id=snake_case(heading or "opening"), heading=heading, type="fixed", content="\n".join(common))
            )
    return sections
