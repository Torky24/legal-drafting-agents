from legal_agent.memory import Field, Lesson, Template


def titled(documents: dict[str, str]) -> str:
    return "\n\n".join(f"=== {name} ===\n{document}" for name, document in documents.items())


def listed(fields: list[Field]) -> str:
    return "\n".join(f"- {field.name} ({field.type}): {field.label}. Example: {field.example}" for field in fields)


def outline(template: Template) -> str:
    return template.model_dump_json(indent=1, include={"fields", "sections"})


def cautions(template: Template) -> str:
    return "\n".join(f"- {caution.text} ({caution.source})" for caution in template.cautions) or "None."


def numbered(lessons: list[Lesson]) -> str:
    return (
        "\n".join(f"{number}. {lesson.instruction} (seen {lesson.seen}x)" for number, lesson in enumerate(lessons, 1))
        or "None yet."
    )
