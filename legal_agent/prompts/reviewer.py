from pydantic import BaseModel

from legal_agent.checks import Check, describe
from legal_agent.draft import Draft, Part, assemble
from legal_agent.prompts.drafter import example, valued
from legal_agent.prompts.format import cautions, numbered

REVIEW = """\
Review the draft below before it reaches the lawyer who will sign it. Read it as someone who did not \
write it: your job is to catch what would embarrass the firm or harm the client if it were filed.

Check that every fact in the draft is supported by the case details and nothing was carried over from a \
past document; that names, dates and amounts agree between sections; that each legal ground is \
supported by the facts given; that the cautions and lessons were respected; and that nothing a lawyer \
would want to know before filing has gone unmentioned, such as a deadline that looks missed or a period \
that does not match the dates.

Report real problems only, each against the id of the section it is in. Your reply has one list for \
each of the three who can act on a problem. Put each problem in exactly one list, deciding in this order.

For the learner: the problem does not come from this case but from the firm's template or its past \
documents, so it would return in every future draft of this kind. Examples are wording in a fixed section \
that is wrong, a mistake the past documents share, and guidance that led the drafter astray. The learner \
records it in the firm's memory, and the lawyer is shown it too.

For the drafter: the problem is in one of the written sections ({written}) and the drafter can put it \
right from the case details alone. Examples are a statement the case details contradict or do not \
support, which the drafter can correct, cut back or replace with [MISSING: what is needed]; a name, date \
or amount that differs between sections; and something the section's guidance asks for that is missing \
although the case details give it. The drafter revises that section once.

For the lawyer: everything else, which is what needs legal judgement, concerns a field value, or needs \
information nobody has supplied.

Keep the summary to one sentence.

The drafter's message to you:

{messages}

Case details:

{case_details}

Values the drafter extracted from the case details:

{values}

Cautions:

{cautions}

Lessons:

{lessons}

Results of the automated checks:

{check_results}

The past document the drafter was shown for tone, with its personal details replaced by [labels]; none \
of its facts belong in the draft:

{example}

The draft. Each section says whether it is fixed text from the firm's template, filled in by code, or \
written by the drafter, and for a written section what guidance the drafter was given:

{document}
"""


class ReviewFinding(BaseModel):
    section: str
    issue: str
    suggestion: str


class Review(BaseModel):
    summary: str
    for_learner: list[ReviewFinding]
    for_drafter: list[ReviewFinding]
    for_lawyer: list[ReviewFinding]


def review(draft: Draft, results: list[Check], messages: list[str]) -> str:
    present = [part for part in draft.parts if not part.omitted]
    return REVIEW.format(
        written=", ".join(part.id for part in present if part.type == "written"),
        messages="\n".join(f"- {message}" for message in messages) or "None.",
        case_details=draft.case_details,
        cautions=cautions(draft.template),
        lessons=numbered(draft.lessons),
        check_results=describe(results),
        values=valued(draft),
        example=example(draft),
        document="\n\n".join(f"[{origin(part)}]\n{assemble([part])}" for part in present),
    )


def origin(part: Part) -> str:
    if part.type == "fixed":
        return f"section id: {part.id} | fixed text from the template"
    return f"section id: {part.id} | written by the drafter | guidance: {part.guidance}"
