import pytest
from conftest import (
    CALCULATIONS,
    CASE,
    DOCUMENT_A,
    DOCUMENT_B,
    FIELDS,
    SECTIONS,
    FakeLLM,
    calling,
    change,
    dump,
    messages,
    steps,
    values_in,
)

from legal_agent import stages
from legal_agent.agents import NoFittingKind, Team
from legal_agent.draft import Approval
from legal_agent.memory import Caution, Lesson, Section
from legal_agent.runs import EventType, Run

GOOD_BODY = "The contract was worth €300. Award damages of €600."
INVENTED = "Award damages of €999."
CLAIMS = {"kind": "claims", "reason": "A contract dispute seeking money."}


def review(*recipients, section="claim"):
    finding = {"section": section, "issue": "Too vague.", "suggestion": "Name the breach."}
    return {"summary": "Reviewed."} | {
        f"for_{to}": [finding] * recipients.count(to) for to in ("learner", "drafter", "lawyer")
    }


def drafting(**answers):
    return FakeLLM(**{"Choice": CLAIMS, "CaseValues": values_in, "text": GOOD_BODY, "Review": review(), **answers})


def learning(**answers):
    built = {
        "Fields": {"fields": dump(FIELDS)},
        "Sections": {"sections": dump(SECTIONS)},
        "Extras": {"calculations": dump(CALCULATIONS), "operands": [], "cautions": []},
        "CaseValues": values_in,
    }
    return FakeLLM(**{**built, **answers})


def test_drafting_fills_fields_then_fixed_text_by_code_then_the_drafter_writes_only_the_rest(kind, memory, run):
    document = stages.draft(memory, CASE, Team.of(drafting()), run).text

    assert (
        document
        == "# CLAIM FOR DAMAGES\n\n**Case No.:** CFD-9  \n**Court:** Regional Court Bonn\n\n## STATEMENT OF CLAIM\n\n"
        + GOOD_BODY
        + "\n"
    )
    assert steps(run) == [
        ("you", "done", "Described the case"),
        ("drafter", "done", "This calls for a claims"),
        ("drafter", "done", "Filled in 3 of 3 fields"),
        ("code", "done", "Filled in the fixed sections"),
        ("drafter", "done", "Wrote 1 section"),
        ("code", "done", "Checked the draft"),
        ("reviewer", "done", "Reviewed the draft"),
        ("you", "waiting", "Your turn: read, edit or approve the draft"),
    ]


def test_a_section_that_fails_a_check_is_sent_back_once_with_its_text_and_the_reason(kind, memory, run):
    llm = drafting(text=[INVENTED, GOOD_BODY])

    stages.draft(memory, CASE, Team.of(llm), run)

    assert INVENTED in llm.asked("text")[1] and "€999 is neither among the case's values" in llm.asked("text")[1]
    assert steps(run, "draft")[4:] == [
        ("drafter", "done", "Wrote 1 section"),
        ("code", "failed", "Checked the draft"),
        ("drafter", "done", "Fixed 1 section"),
        ("code", "done", "Checked the draft"),
    ]


BETTER_BODY = "Delivery was late. The contract was worth €300. Award damages of €600."
ASKED = "The reviewer had written: Too vague. Name the breach."


def revising(body, reply):
    return drafting(Review=review("drafter", "lawyer"), Revision={"body": body, "reply": reply})


def test_the_reviewer_sends_a_fix_over_the_board_and_the_drafter_revises_and_answers(kind, memory, run):
    llm = revising(BETTER_BODY, "Named the breach.")

    document = stages.draft(memory, CASE, Team.of(llm), run)

    assert "Too vague. Name the breach." in llm.asked("Revision")[0] and GOOD_BODY in llm.asked("Revision")[0]
    assert BETTER_BODY in document.text
    assert messages(run) == [
        ("drafter", "reviewer", "The draft is ready for review: all 8 checks passed."),
        ("reviewer", "drafter", "Too vague. Name the breach."),
        ("reviewer", "you", "Too vague. Name the breach."),
        ("drafter", "you", f"I revised the section. Named the breach. {ASKED}"),
    ]
    assert "The draft is ready for review: all 8 checks passed." in llm.asked("Review")[0]
    assert steps(run, "review") == [
        ("reviewer", "done", "Reviewed the draft"),
        ("drafter", "done", "Revised 1 of 1 section"),
        ("code", "done", "Checked the draft"),
        ("you", "waiting", "Your turn: read, edit or approve the draft"),
    ]
    assert [note["sender"] for note in run.events[-1].data["notes"]] == ["reviewer", "drafter"]


def test_the_drafter_can_disagree_with_the_reviewer_and_the_lawyer_is_told_both_sides(kind, memory, run):
    document = stages.draft(memory, CASE, Team.of(revising(None, "The case details name no breach.")), run)

    assert GOOD_BODY in document.text
    assert messages(run)[-1] == (
        "drafter",
        "you",
        f"I left the section as it was. The case details name no breach. {ASKED}",
    )
    assert steps(run, "review")[1] == ("drafter", "done", "Revised 0 of 1 section")


def test_a_revision_that_fails_the_code_checks_is_discarded_and_the_earlier_version_stands(kind, memory, run):
    document = stages.draft(memory, CASE, Team.of(revising(INVENTED, "Raised the damages.")), run)

    assert GOOD_BODY in document.text and INVENTED not in document.text
    assert messages(run)[-1][2].startswith("My revision failed the code checks, so the earlier version stands.")
    assert steps(run, "review")[-1] == ("you", "waiting", "Your turn: read, edit or approve the draft")


def test_a_review_that_fails_does_not_lose_the_draft(kind, memory, run):
    def unavailable(request):
        raise RuntimeError("The model is not available")

    with run:
        document = stages.draft(memory, CASE, Team.of(drafting(Review=unavailable)), run)

    assert GOOD_BODY in document.text
    assert steps(run, "review") == [
        ("reviewer", "failed", "Reviewing the draft with a fresh context"),
        ("you", "waiting", "Your turn: read, edit or approve the draft"),
    ]
    assert run.events[-1].data["ok"]


def test_a_note_about_the_template_goes_to_the_learner_who_records_it_as_a_caution(kind, memory, run):
    llm = drafting(Review=review("learner"), Cautions={"cautions": ["Do not leave the breach unnamed."]})

    stages.draft(memory, CASE, Team.of(llm), run)

    assert "Too vague. Name the breach." in llm.asked("Cautions")[0]
    assert [(caution.text, caution.source) for caution in kind.template().cautions] == [
        ("Do not leave the breach unnamed.", "the reviewer")
    ]
    assert steps(run, "review")[1] == ("learner", "done", "Added 1 caution to the memory")


def test_a_fix_for_a_section_the_drafter_did_not_write_goes_to_the_lawyer_instead(kind, memory, run):
    stages.draft(memory, CASE, Team.of(drafting(Review=review("drafter", section="caption"))), run)

    assert messages(run)[-1] == ("reviewer", "you", "Too vague. Name the breach.")
    assert [actor for actor, status, title in steps(run, "review")] == ["reviewer", "you"]


def test_a_field_the_case_does_not_give_is_left_for_the_lawyer(kind, memory, run):
    document = stages.draft(
        memory,
        CASE,
        Team.of(drafting(CaseValues={"case_number": "CFD-9", "court": None, "contract_value": "300"})),
        run,
    ).text

    assert "**Court:** [MISSING: Court]" in document
    assert steps(run)[2] == ("drafter", "done", "Filled in 2 of 3 fields")


def test_a_section_that_does_not_apply_to_the_case_is_left_out_of_the_document(kind, memory, run):
    assert "STATEMENT OF CLAIM" not in stages.draft(memory, CASE, Team.of(drafting(text="OMIT")), run).text


def test_a_case_no_kind_fits_stops_with_the_reason_instead_of_forcing_the_closest(kind, memory, run):
    llm = drafting(Choice={"kind": None, "reason": "This is a lease dispute; add past lease documents."})

    with pytest.raises(NoFittingKind), run:
        stages.draft(memory, CASE, Team.of(llm), run)

    assert steps(run)[-1] == ("drafter", "failed", "Nothing in the firm's memory fits this case")
    assert "lease dispute" in run.events[-1].data["error"]


def test_uploads_are_sorted_by_the_learner_then_the_memory_is_built_in_typed_steps_and_verified(memory, run):
    memory.upload("a.md", DOCUMENT_A)
    memory.upload("b.md", DOCUMENT_B)
    memory.upload("notes.md", "Call the client.")
    sort = calling(
        ("classify_document", {"name": "a.md", "kind": "claim_for_damages", "reason": "Title."}),
        ("classify_document", {"name": "b.md", "kind": "claim_for_damages", "reason": "Title."}),
        ("classify_document", {"name": "notes.md", "kind": None, "reason": "Notes."}),
    )

    stages.learn(memory, Team.of(learning(text=[sort, "Sorted."])), run)

    kind = memory.kind("claim_for_damages")
    template = kind.template()
    assert kind.learned and list(memory.set_aside()) == ["notes.md"]
    assert ([field.name for field in template.fields], [section.id for section in template.sections]) == (
        ["case_number", "court", "contract_value"],
        ["caption", "claim"],
    )
    assert {record.name: record.values["case_number"] for record in template.records} == {
        "a.md": "CFD-1",
        "b.md": "CFD-2",
    }
    assert sorted(steps(run)) == sorted(
        [
            ("you", "done", "Added 3 documents"),
            ("learner", "done", "Sorted the documents into 1 kind"),
            ("learner", "done", "Found 3 fields (claim for damages)"),
            ("learner", "done", "Found 2 sections (claim for damages)"),
            ("learner", "done", "Found 1 calculations and 0 cautions (claim for damages)"),
            ("learner", "done", "Recorded the values of 2 documents (claim for damages)"),
            ("code", "done", "Checked the memory against the documents (claim for damages)"),
        ]
    )


def test_a_template_that_fails_verification_is_corrected_once_and_checked_again(new_kind, memory, run):
    wrong = [
        Section(id="caption", heading="# CLAIM FOR DAMAGES", type="fixed", content="**Tribunal:** {court}"),
        SECTIONS[1],
    ]
    corrected = {"fields": dump(FIELDS), "calculations": dump(CALCULATIONS), "sections": dump(SECTIONS)}
    llm = learning(Sections={"sections": dump(wrong)}, Correction=corrected)

    stages.learn(memory, Team.of(llm), run)

    assert "**Tribunal:** {court}" in llm.asked("Correction")[0]
    assert new_kind.learned
    assert [title for actor, status, title in steps(run) if actor == "code"] == [
        "Checked the memory against the documents (claims)"
    ] * 2


def test_a_template_that_still_fails_after_its_one_correction_is_not_usable_for_drafting(new_kind, memory, run):
    wrong = {
        "fields": dump(FIELDS),
        "calculations": [],
        "sections": [
            Section(
                id="caption", heading="# CLAIM FOR DAMAGES", type="fixed", content="**Tribunal:** {court}"
            ).model_dump()
        ],
    }

    stages.learn(memory, Team.of(learning(Sections={"sections": wrong["sections"]}, Correction=wrong)), run)

    assert not new_kind.learned
    assert new_kind.unlearned() == ["a.md", "b.md"]


def test_an_edited_approval_joins_the_memory_and_its_changes_become_lessons(kind, memory, run):
    lesson = calling(
        (
            "record_lesson",
            {
                "instruction": "Say 'the Court'.",
                "evidence": "Replaced 'this Honorable Court'.",
                "applies_to": "this_kind",
                "repeats": None,
            },
        )
    )

    approval = Approval(
        name="cfd_9", original="this Honorable Court", document="the Court", values={"case_number": "CFD-9"}
    )

    stages.approve(memory, kind, approval, Team.of(FakeLLM(text=[lesson, "Recorded one lesson."])), run)

    template = kind.template()
    assert [lesson.instruction for lesson in template.lessons] == ["Say 'the Court'."]
    assert (template.records[-1].name, template.records[-1].origin) == ("cfd_9.md", "approved")
    assert "cfd_9.md" in kind.documents()
    assert steps(run)[-1][2] == "Updated the lessons"


def test_a_draft_follows_the_lessons_of_its_kind_and_the_lessons_for_every_kind(kind, memory, run):
    change(kind, lessons=[Lesson(instruction="Name the breach.", evidence="An edit.")])
    change(memory.shared, lessons=[Lesson(instruction="Write dates day first.", evidence="An edit.")])
    llm = drafting()

    stages.draft(memory, CASE, Team.of(llm), run)

    assert all(
        "1. Name the breach. (seen 1x)\n2. Write dates day first. (seen 1x)" in request
        for request in [llm.asked("text")[0], llm.asked("Review")[0]]
    )


def test_a_new_kind_is_told_what_every_other_kind_shares_and_the_shared_layer_is_found_by_code(kind, memory, run):
    kind.add("old.md", DOCUMENT_A)
    change(memory.shared, fields=FIELDS[:1], sections=SECTIONS[:1])
    memory.upload("c.md", DOCUMENT_A)
    memory.upload("d.md", DOCUMENT_B)
    memory.file("c.md", "suits")
    memory.file("d.md", "suits")
    llm = learning()

    stages.learn(memory, Team.of(llm), run)

    told = {
        ("past documents of one kind: suits" in request): "already use these fields" in request
        and "contract_value" in request.split("already use these fields")[1]
        for request in llm.asked("Fields")
    }
    assert told == {True: True, False: False}
    assert ("code", "done", "Worked out what all 2 kinds of document share") in steps(run)
    assert [field.name for field in memory.shared.template().fields] == ["case_number", "court"]


def test_only_documents_without_a_record_are_new_to_learn_from(kind):
    kind.add("c.md", "# CLAIM FOR DAMAGES")

    assert kind.unlearned() == ["c.md"]


def test_a_failure_inside_a_run_is_recorded_before_it_is_raised(kind, memory, tmp_path):
    with pytest.raises(KeyError):
        with Run(tmp_path, "draft") as run:
            stages.draft(memory, CASE, Team.of(FakeLLM()), run)

    assert (run.events[-1].type, run.events[-1].data["ok"]) == (EventType.RUN_FINISHED, False)


def test_calculations_that_are_not_arithmetic_or_do_not_reproduce_the_documents_are_discarded_by_code(
    new_kind, memory, run
):
    proposed = [
        {"name": "damages", "label": "Damages", "formula": "2 * contract_value"},
        {"name": "prose", "label": "Prose", "formula": "twice the contract value"},
        {"name": "unknown", "label": "Unknown", "formula": "2 * contract_price"},
        {"name": "wrong", "label": "Wrong", "formula": "3 * contract_value"},
    ]

    stages.learn(memory, Team.of(learning(Extras={"calculations": proposed, "operands": [], "cautions": []})), run)

    assert [calculation.name for calculation in new_kind.template().calculations] == ["damages"]
    assert new_kind.learned
    assert ("code", "done", "Discarded 1 calculations that do not reproduce the documents (claims)") in steps(run)


def test_a_value_a_formula_needs_becomes_a_field_only_while_a_kept_formula_uses_it(new_kind, memory, run):
    proposed = [
        {"name": "damages", "label": "Damages", "formula": "2 * contract_value"},
        {"name": "wrong", "label": "Wrong", "formula": "3 * penalty"},
    ]
    operands = [FIELDS[2].model_dump(), {**FIELDS[2].model_dump(), "name": "penalty", "label": "Penalty"}]

    extras = {"calculations": proposed, "operands": operands, "cautions": []}

    stages.learn(
        memory,
        Team.of(
            learning(
                Fields={"fields": dump(FIELDS[:2])},
                Extras=extras,
                CaseValues=lambda request: {**values_in(request), "penalty": None},
            )
        ),
        run,
    )

    template = new_kind.template()
    assert [field.name for field in template.fields] == ["case_number", "court", "contract_value"]
    assert [calculation.name for calculation in template.calculations] == ["damages"]
    assert new_kind.learned


def test_a_kind_that_cannot_be_built_is_reported_without_stopping_the_others(new_kind, memory, run):
    memory.upload("lease.md", "# LEASE\n\n**Tenant:** A")
    memory.file("lease.md", "leases")

    def fields(request):
        if "leases" in request:
            raise RuntimeError("model unavailable")
        return {"fields": dump(FIELDS)}

    with run:
        stages.learn(memory, Team.of(learning(Fields=fields)), run)

    assert new_kind.learned and not memory.kind("leases").learned
    assert ("learner", "failed", "Could not build the memory (leases)") in steps(run)
    assert run.events[-1].data["ok"] is True


def relearning(kind, memory, **answers):
    change(kind, cautions=[Caution(text="Name the breach.", source="the reviewer")])
    kind.add("c.md", DOCUMENT_A.replace("CFD-1", "CFD-9").replace("District Court Berlin", "Regional Court Bonn"))
    return Team.of(learning(**answers))


def test_relearning_a_kind_keeps_the_cautions_the_reviewer_sent_and_the_lawyers_lessons(kind, memory, run):
    change(kind, lessons=[Lesson(instruction="Say 'the Court'.", evidence="An edit.")])

    stages.learn(memory, relearning(kind, memory), run)

    template = kind.template()
    assert kind.learned and len(template.records) == 3
    assert [caution.source for caution in template.cautions] == ["the reviewer"]
    assert [lesson.instruction for lesson in template.lessons] == ["Say 'the Court'."]


def test_a_failed_update_leaves_the_working_memory_in_place(kind, memory, run):
    def unavailable(request):
        raise RuntimeError("The model is not available")

    stages.learn(memory, relearning(kind, memory, Fields=unavailable), run)

    assert kind.learned and kind.unlearned() == ["c.md"]
    assert ("learner", "failed", "Could not build the memory (claims)") in steps(run)


def test_an_update_that_does_not_verify_does_not_replace_a_verified_memory(kind, memory, run):
    broken = {"sections": dump([Section(id="caption", heading="# CLAIM FOR DAMAGES", type="fixed", content="Wrong.")])}

    stages.learn(memory, relearning(kind, memory, Sections=broken, Correction={"fields": dump(FIELDS), **broken}), run)

    assert kind.learned and kind.template().sections[0].content != "Wrong."
    assert steps(run)[-1] == ("code", "failed", "Kept the earlier memory, because the update did not pass (claims)")
