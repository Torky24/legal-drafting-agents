from conftest import change, steps

from legal_agent.memory import Calculation, Field, Lesson, Record, Section
from legal_agent.stages.learn import share

SUIT = """# DISMISSAL SUIT

**Case No.:** {case_no}  
**Court:** {venue}  

## DEFENDANT

**Court:** {appeal_court}  

## STATEMENT OF CLAIM

- Salary €{salary}, severance €{severance}.
"""
SUIT_VALUES = {
    "c.md": {
        "case_no": "DPS-1",
        "venue": "Labor Court Munich",
        "appeal_court": "Higher Labor Court Munich",
        "salary": "100",
    },
    "d.md": {
        "case_no": "DPS-2",
        "venue": "Labor Court Bonn",
        "appeal_court": "Higher Labor Court Cologne",
        "salary": "250",
    },
}


def text(name):
    return Field(name=name, label=name.replace("_", " ").capitalize(), type="text", description="A value.", example="x")


def suits(memory, **changes):
    for name, values in SUIT_VALUES.items():
        memory.upload(name, SUIT.format(**values, severance=int(values["salary"]) * 6))
        memory.file(name, "suits")
    suit = memory.kind("suits")
    change(
        suit,
        fields=[text("case_no"), text("venue"), text("appeal_court"), text("salary")],
        calculations=[Calculation(name="severance", label="Severance", formula="6 * salary")],
        sections=[
            Section(
                id="caption",
                heading="# DISMISSAL SUIT",
                type="fixed",
                content="**Case No.:** {case_no}  \n**Court:** {venue}",
            ),
            Section(id="defendant", heading="## DEFENDANT", type="fixed", content="**Court:** {appeal_court}"),
            Section(
                id="claim",
                heading="## STATEMENT OF CLAIM",
                type="written",
                content="State the salary and the severance.",
            ),
        ],
        records=[Record(name=name, origin="uploaded", values=values) for name, values in SUIT_VALUES.items()],
        verified=True,
        **changes,
    )
    return suit


def test_the_same_line_under_the_same_heading_is_the_same_field_and_gets_one_name(kind, memory, run):
    suit = suits(memory)

    share(memory, run)

    template, shared = suit.template(), memory.shared.template()
    assert steps(run) == [("code", "done", "Worked out what all 2 kinds of document share")]
    assert run.events[-1].data["detail"].startswith("2 fields and 2 lines of fixed text")
    assert "2 renamed" in run.events[-1].data["detail"]
    assert [field.name for field in template.fields] == ["case_number", "court", "appeal_court", "salary"]
    assert template.sections[0].content == "**Case No.:** {case_number}  \n**Court:** {court}"
    assert template.records[0].values["case_number"] == "DPS-1"
    assert suit.learned
    assert [field.name for field in shared.fields] == ["case_number", "court"]
    assert [(section.heading, section.content) for section in shared.sections] == [
        ("", "**Case No.:** {case_number}\n**Court:** {court}"),
        ("## STATEMENT OF CLAIM", ""),
    ]


def test_the_same_wording_under_a_different_heading_is_a_different_field(kind, memory, run):
    suit = suits(memory)

    share(memory, run)

    assert "**Court:** {appeal_court}" in suit.template().sections[1].content


def test_a_name_another_field_already_has_is_not_taken_over(kind, memory, run):
    suit = suits(memory, lessons=[])
    suit.update(lambda template: template.rename({"appeal_court": "court"}))

    share(memory, run)

    assert "1 renamed" in run.events[-1].data["detail"]
    assert [field.name for field in suit.template().fields] == ["case_number", "venue", "court", "salary"]
    assert [section.content for section in memory.shared.template().sections] == ["**Case No.:** {case_number}", ""]


def test_one_kind_alone_shares_nothing_and_lessons_for_every_kind_are_kept(kind, memory, run):
    change(
        memory.shared,
        fields=[text("case_number")],
        lessons=[Lesson(instruction="Write dates day first.", evidence="An edit.")],
    )

    share(memory, run)

    shared = memory.shared.template()
    assert (steps(run), shared.fields, shared.sections) == ([], [], [])
    assert [lesson.instruction for lesson in shared.lessons] == ["Write dates day first."]
