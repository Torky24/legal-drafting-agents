import pytest
from pydantic import ValidationError

from legal_agent.draft import Draft, Part, assemble
from legal_agent.memory import Calculation, Field


def test_fixed_sections_are_filled_word_for_word_from_the_case_values(kind):
    parts = Draft.start(kind, [], "", {"case_number": "CFD-9", "court": "Regional Court Bonn"}).parts

    assert parts[0].body == "**Case No.:** CFD-9  \n**Court:** Regional Court Bonn"
    assert (parts[1].body, parts[1].guidance) == (None, "State the contract value and the damages sought.")


def test_a_field_with_no_value_is_marked_for_the_lawyer_instead_of_guessed(kind):
    parts = Draft.start(kind, [], "", {"case_number": "CFD-9"}).parts

    assert "**Court:** [MISSING: Court]" in parts[0].body


def test_calculations_are_done_by_code_from_the_field_values(kind):
    assert kind.template().calculate({"contract_value": "1,250"}) == {"damages": "2,500"}
    assert kind.template().calculate({}) == {}
    assert Draft.start(kind, [], "", {"contract_value": "1,250"}).values["damages"] == "2,500"


def test_a_document_is_its_sections_in_order_under_their_headings():
    parts = [
        Part("a", "# TITLE", "fixed", "Line"),
        Part("b", "## EMPTY", "fixed", ""),
        Part("c", "## BODY", "written", "Text"),
    ]

    assert assemble(parts) == "# TITLE\n\nLine\n\n## EMPTY\n\n## BODY\n\nText\n"


def test_the_fields_become_a_typed_model_with_one_property_per_field(kind):
    model = kind.template().values_model()

    assert list(model.model_fields) == ["case_number", "court", "contract_value"]
    assert model.model_validate({"case_number": "CFD-9", "court": None, "contract_value": "300"}).court is None


def test_names_are_normalised_by_code_and_a_formula_that_is_not_arithmetic_is_rejected():
    assert (
        Field(name="Case No.", label="Case number", type="text", description="Reference.", example="CFD-1").name
        == "case_no"
    )
    with pytest.raises(ValidationError, match="is not arithmetic"):
        Calculation(name="total", label="Total", formula="sum of the items above")


def test_renaming_a_field_follows_it_into_formulas_and_records(kind):
    template = kind.update(lambda template: template.rename({"contract_value": "contract_price"}))

    assert template.calculations[0].formula == "2 * contract_price"
    assert template.records[0].values["contract_price"] == "100"
    assert template.calculate({"contract_price": "300"}) == {"damages": "600"}
