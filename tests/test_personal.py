import json

from conftest import CALCULATIONS, CASE, DOCUMENT_A, DOCUMENT_B, FIELDS, SECTIONS, FakeLLM, dump, values_in

from legal_agent import stages
from legal_agent.agents import Team, tools
from legal_agent.checks import check, verify
from legal_agent.draft import Draft
from legal_agent.memory import Caution, Field
from legal_agent.prompts import drafter as prompts

VALUES = {"case_number": "CFD-9", "court": "Regional Court Bonn", "contract_value": "300", "damages": "600"}
LEAK_RULE = "No personal detail from a past document is written into the template"
LEAK_CHECK = "No personal detail from a past document is in the draft"


def personal_court(template):
    template.fields[1].personal = True


def failed(results):
    return [result.name for result in results if result.findings]


def drafted(kind, body):
    document = Draft.start(kind, [], CASE, VALUES)
    document.write(document.written[-1], body)
    return check(document)


def test_a_personal_field_keeps_only_the_shape_of_its_example(kind):
    template = kind.update(personal_court)

    assert template.fields[1].example == "Xxxxxxxx Xxxxx Xxxxxx"
    assert template.fields[0].example == "CFD-1"


def test_code_marks_a_field_personal_when_its_example_is_a_contact_or_names_a_past_client(kind):
    contact = Field(name="email", label="Email", type="text", description="Contact.", example="m.schmidt@firm.de")
    judge = Field(
        name="judge", label="Judge", type="text", description="Who sits.", example="At the District Court Berlin"
    )

    def unmarked(template):
        personal_court(template)
        template.fields += [contact, judge]

    template = kind.update(unmarked)

    assert [(field.personal, field.example) for field in template.fields[-2:]] == [
        (True, "x.xxxxxxx@xxxx.xx"),
        (True, "Xx xxx Xxxxxxxx Xxxxx Xxxxxx"),
    ]
    assert failed(verify(template, kind.documents())) == []


def test_a_personal_value_is_replaced_by_its_label_wherever_the_pattern_would_keep_it(kind):
    def written_out(template):
        personal_court(template)
        template.sections[1].content = "Open as the District Court Berlin filing did."
        template.cautions = [Caution(text="a.md misnames the Regional Court Hamburg.", source="a.md")]

    template = kind.update(written_out)

    assert template.sections[1].content == "Open as the [Court] filing did."
    assert template.cautions[0].text == "a.md misnames the [Court]."


def test_the_template_file_holds_the_pattern_and_the_records_are_kept_apart(kind):
    kind.update(personal_court)
    pattern = (kind.root / "template.json").read_text()
    records = json.loads((kind.root / "records.json").read_text())

    assert "records" not in json.loads(pattern)
    assert "District Court Berlin" not in pattern and "Regional Court Hamburg" not in pattern
    assert [record["values"]["court"] for record in records] == ["District Court Berlin", "Regional Court Hamburg"]
    assert [record.name for record in kind.template().records] == ["a.md", "b.md"]


def test_a_template_with_a_past_clients_detail_written_into_it_fails_verification(kind):
    template = kind.template()
    personal_court(template)
    template.sections[1].content = "Open as the District Court Berlin filing did."

    assert failed(verify(template, kind.documents())) == [LEAK_RULE]

    template.protect()

    assert failed(verify(template, kind.documents())) == []


def test_a_draft_that_repeats_a_past_clients_detail_fails_its_check(kind):
    kind.update(personal_court)

    leaked = drafted(kind, "The contract was worth €300, as before the Regional Court Hamburg.")
    own = drafted(kind, "The contract was worth €300, before the Regional Court Bonn.")

    assert failed(leaked) == [LEAK_CHECK]
    assert failed(own) == []


def test_the_past_document_shown_for_tone_has_its_personal_details_replaced(kind):
    kind.update(personal_court)

    shown = prompts.example(Draft.start(kind, [], CASE, VALUES))

    assert "**Court:** [Court]" in shown and "District Court Berlin" not in shown
    assert "**Case No.:** CFD-1" in shown


def test_a_lesson_never_keeps_a_personal_detail_even_when_it_is_for_every_kind(kind, memory):
    kind.update(personal_court)
    lesson = {
        "instruction": "Name the court in full, as in District Court Berlin.",
        "evidence": "An edit.",
        "applies_to": "every_kind",
        "repeats": None,
    }

    tools.record_lesson(kind, memory.shared).call(json.dumps(lesson))

    assert memory.shared.template().lessons[0].instruction == "Name the court in full, as in [Court]."


def test_kinds_are_learned_one_after_another_and_a_later_kind_is_given_the_earlier_names(memory, run):
    for name, document, kind in [("a.md", DOCUMENT_A, "claims"), ("c.md", DOCUMENT_A, "suits")]:
        memory.upload(name, document)
        memory.file(name, kind)
    for name, document, kind in [("b.md", DOCUMENT_B, "claims"), ("d.md", DOCUMENT_B, "suits")]:
        memory.upload(name, document)
        memory.file(name, kind)
    llm = FakeLLM(
        Fields={"fields": dump(FIELDS)},
        Sections={"sections": dump(SECTIONS)},
        Extras={"calculations": dump(CALCULATIONS), "operands": [], "cautions": []},
        CaseValues=values_in,
    )

    stages.learn(memory, Team.of(llm), run)

    about = [request.split("one kind: ")[1].split(".")[0] for asked, request in llm.requests if "one kind: " in request]
    first, later = llm.asked("Fields")
    assert about == ["claims"] * 3 + ["suits"] * 3
    assert "already use these fields" not in first
    assert "contract_value" in later.split("already use these fields")[1]
