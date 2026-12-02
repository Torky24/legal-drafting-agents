from conftest import CASE, change

from legal_agent.checks import check, errors, verify
from legal_agent.draft import Draft
from legal_agent.memory import Calculation, Section

VALUES = {"case_number": "CFD-9", "court": "Regional Court Bonn", "contract_value": "300", "damages": "600"}


def failed(results):
    return [result.name for result in results if result.findings]


def verified(kind):
    return verify(kind.template(), kind.documents())


def draft(kind, body):
    document = Draft.start(kind, [], CASE, VALUES)
    document.write(document.written[-1], body)
    return check(document)


def test_a_template_that_reproduces_every_past_document_passes(kind):
    assert failed(verified(kind)) == []


def test_documents_without_a_record_and_headings_without_a_section_are_reported(new_kind):
    change(new_kind, sections=[Section(id="caption", heading="# CLAIM FOR DAMAGES", type="fixed", content="")])

    assert [finding.message for finding in errors(verified(new_kind))] == [
        "a.md has no record of its field values",
        "b.md has no record of its field values",
        'Every past document has the heading "STATEMENT OF CLAIM" but no section has it as its heading or in its content',
        'Every past document has a line starting "Case No.:" but no section has it in its content',
        'Every past document has a line starting "Court:" but no section has it in its content',
    ]


def test_a_labelled_line_every_past_document_has_must_be_in_the_template(kind):
    kind.update(lambda template: setattr(template.sections[0], "content", "**Case No.:** {case_number}"))

    assert [finding.message for finding in errors(verified(kind))] == [
        'Every past document has a line starting "Court:" but no section has it in its content'
    ]


def test_fixed_text_that_does_not_reproduce_the_past_documents_is_rejected(kind):
    kind.update(
        lambda template: setattr(
            template.sections[0], "content", "**Case No.:** {case_number}  \n**Court:** {court} (first instance)"
        )
    )

    assert failed(verified(kind)) == [
        "The fixed text, filled with each document's values, reproduces the past documents"
    ]


def test_a_calculation_must_give_the_amounts_the_past_documents_actually_state(kind):
    change(kind, calculations=[Calculation(name="damages", label="Damages", formula="3 * contract_value")])

    assert failed(verified(kind)) == ["Every calculation gives the amounts written in the past documents"]


def test_a_written_section_using_only_the_case_values_passes(kind):
    assert failed(draft(kind, "The contract was worth €300. Award damages of €600 under § 280 BGB.")) == []


def test_an_invented_amount_is_an_error_against_the_section_that_contains_it(kind):
    findings = errors(draft(kind, "Award damages of €999."))

    assert [(finding.section, "€999" in finding.message) for finding in findings] == [("claim", True)]


def test_an_unwritten_section_is_an_error_and_missing_details_are_left_for_the_lawyer(kind):
    assert [finding.section for finding in errors(draft(kind, ""))] == ["claim"]
    assert [
        finding.message for result in draft(kind, "Filed on [MISSING: filing date].") for finding in result.findings
    ] == ["You need to supply: filing date"]


def test_citations_and_dates_the_firm_has_not_used_are_flagged_not_blocked(kind):
    results = draft(kind, "See § 823 BGB. Notice was given on March 3, 2025.")

    assert errors(results) == []
    assert len(failed(results)) == 2


def test_a_calculation_over_a_field_that_does_not_exist_is_reported_not_crashed_on(kind):
    change(kind, calculations=[Calculation(name="damages", label="Damages", formula="2 * contract_price")])

    assert failed(verified(kind)) == [
        "Every calculation uses only defined fields",
        "Every calculation gives the amounts written in the past documents",
    ]


def test_a_shared_heading_may_live_inside_the_section_it_belongs_to(kind):
    merged = Section(
        id="caption",
        heading="# CLAIM FOR DAMAGES",
        type="written",
        content="Write the caption, then the sub-heading ## STATEMENT OF CLAIM and the claim.",
    )
    change(kind, sections=[merged])

    assert "Every heading the past documents share is in the template" not in failed(verified(kind))


def test_a_heading_every_past_document_has_must_be_in_the_draft_and_names_the_section_to_fix(kind):
    merged = Section(
        id="everything",
        heading="# CLAIM FOR DAMAGES",
        type="written",
        content="Write the caption, then ## STATEMENT OF CLAIM and the claim.",
    )
    change(kind, sections=[merged])
    document = Draft.start(kind, [], CASE, VALUES)
    document.write(document.parts[0], "The contract was worth €300.")

    findings = errors(check(document))

    assert [(finding.section, finding.message) for finding in findings] == [
        ("everything", 'The heading "STATEMENT OF CLAIM" is in every past document but not in the draft')
    ]


def test_a_pattern_seen_in_only_one_document_is_not_a_rule(kind):
    change(
        kind,
        sections=[*kind.template().sections, Section(id="venue", heading="", type="fixed", content="Filed in Berlin.")],
    )
    kind.add("a.md", kind.documents()["a.md"] + "\nFiled in Berlin.\n")

    assert failed(verified(kind)) == [
        "The fixed text, filled with each document's values, reproduces the past documents"
    ]


def test_one_document_is_not_enough_to_learn_a_kind(kind):
    (kind.root / "documents" / "b.md").unlink()

    assert "A pattern has to be seen in at least two documents, and this kind has only one" in [
        finding.message for finding in errors(verified(kind))
    ]


def test_a_field_value_the_case_details_do_not_state_is_flagged_for_the_lawyer(kind):
    document = Draft.start(kind, [], CASE, VALUES | {"court": "Regional Court Munich"})

    flagged = [finding.message for result in check(document) for finding in result.findings]

    assert "Court was filled in as Regional Court Munich, which the case details do not say as written" in flagged


def test_a_placeholder_left_in_a_written_section_is_an_error(kind):
    assert "Nothing is left for you to supply" in failed(
        draft(kind, "Call {phone_number}. The contract was worth €300.")
    )


def test_amounts_and_dates_are_read_in_the_forms_documents_use():
    from legal_agent import text

    assert text.euro_amounts("EUR 7,250, then 18,000 euros and 39,000 € on top of €300") == [
        "18,000",
        "300",
        "39,000",
        "7,250",
    ]
    assert len(text.dates("on 3 February 2012 and February 4, 2012 and 2012-02-05")) == 3
