import json

import pytest
from conftest import CASE, DOCUMENT_A

from legal_agent.agents import tools
from legal_agent.draft import Draft


def call(tool, **arguments):
    return tool.call(json.dumps(arguments))


def test_an_upload_is_filed_under_a_kind_which_is_created_the_first_time(memory):
    memory.upload("a.md", DOCUMENT_A)

    filed = call(tools.classify_document(memory), name="a.md", kind="claim_for_damages", reason="Its title.")

    assert filed.model_dump() == {"name": "a.md", "kind": "claim_for_damages", "learned_from": True}
    assert (list(memory.inbox()), [kind.name for kind in memory.kinds()]) == ([], ["claim_for_damages"])
    assert list(memory.kind("claim_for_damages").documents()) == ["a.md"]


def test_an_upload_that_is_not_a_finished_document_is_set_aside_and_never_learned_from(memory):
    memory.upload("notes.md", "Call the client on Monday.")

    filed = call(tools.classify_document(memory), name="notes.md", kind=None, reason="Notes.")

    assert filed.learned_from is False
    assert (list(memory.inbox()), memory.kinds(), list(memory.set_aside())) == ([], [], ["notes.md"])


def test_a_calculation_returns_a_typed_result_and_is_remembered_for_the_amount_check(kind):
    draft = Draft.start(kind, [], CASE, {})

    assert call(tools.calculate(draft), expression="300 * 2").model_dump() == {
        "expression": "300 * 2",
        "result": "600",
    }
    assert draft.calculated == [600.0]


def test_the_calculator_only_combines_amounts_from_the_case(kind):
    tool = tools.calculate(Draft.start(kind, [], CASE, {}))

    for invented in ("777777", "777777 + 0", "300 + 999999"):
        with pytest.raises(ValueError, match="Combine amounts from the case details"):
            call(tool, expression=invented)


def record(kind, memory, **arguments):
    lesson = {
        "instruction": "Say 'the Court'.",
        "evidence": "An edit.",
        "applies_to": "this_kind",
        "repeats": None,
        **arguments,
    }
    return call(tools.record_lesson(kind, memory.shared), **lesson)


def test_a_repeated_lesson_is_counted_instead_of_duplicated(kind, memory):
    record(kind, memory)
    repeated = record(kind, memory, repeats=1)

    assert (repeated.applies_to, repeated.times_seen) == ("this_kind", 2)
    assert len(kind.template().lessons) == 1


def test_a_lesson_about_how_the_firm_writes_is_kept_for_every_kind(kind, memory):
    record(kind, memory, instruction="Write dates day first.", applies_to="every_kind")
    repeated = record(kind, memory, repeats=1)

    assert (repeated.applies_to, repeated.times_seen) == ("every_kind", 2)
    assert kind.template().lessons == []
    assert [lesson.instruction for lesson in memory.shared.template().lessons] == ["Write dates day first."]
