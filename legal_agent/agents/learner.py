from typing import TypeVar

from pydantic import BaseModel, ValidationError

from legal_agent.agents import tools
from legal_agent.agents.agent import Agent
from legal_agent.agents.board import LEARNER, Board
from legal_agent.agents.llm import LLM
from legal_agent.checks import Check, errors, report, unreliable_calculations, verify
from legal_agent.memory import Calculation, Field, Kind, Memory, Record, Template
from legal_agent.memory.formula import names
from legal_agent.parallel import parallel
from legal_agent.prompts import instructions
from legal_agent.prompts import learner as prompts
from legal_agent.prompts.learner import Cautions, Correction, Extras, Fields, ProposedCalculation, Sections
from legal_agent.runs import CODE, LEARN, REVIEW, Run, reason
from legal_agent.text import count

Output = TypeVar("Output", bound=BaseModel)


class Learner(Agent):
    def __init__(self, llm: LLM):
        super().__init__(LEARNER, instructions.LEARNER, llm)

    def sort(self, memory: Memory, uploads: dict[str, str], run: Run) -> None:
        step = run.step(LEARN, self.name, "Sorting the documents by kind")
        self.act(step, prompts.sort(memory.kinds(), uploads), [tools.classify_document(memory)])
        filed = {kind.label: sum(name in uploads for name in kind.documents()) for kind in memory.kinds()}
        sorted_into = [f"{label}: {count}" for label, count in filed.items() if count]
        unsorted = list(memory.inbox())
        step.update(
            "failed" if unsorted else "done",
            f"Sorted the documents into {len(sorted_into)} {'kind' if len(sorted_into) == 1 else 'kinds'}",
            "; ".join(sorted_into + ([f"not sorted: {', '.join(unsorted)}"] if unsorted else [])),
        )

    def learn(self, kind: Kind, others: Template, run: Run) -> None:
        try:
            learned = self.build(kind, others, run)
        except Exception as error:
            title = f"Could not build the memory ({kind.label})"
            run.note(LEARN, self.name, title, reason(error), status="failed", kind=kind.name)
            return
        if kind.learned and not learned.verified:
            title = f"Kept the earlier memory, because the update did not pass ({kind.label})"
            run.note(LEARN, CODE, title, status="failed", kind=kind.name)
            return
        kind.update(lambda template: template.adopt(learned))

    def build(self, kind: Kind, others: Template, run: Run) -> Template:
        template, documents = kind.template(), kind.sources()
        about = prompts.learn(kind, others)

        def ask(doing: str, request: str, output: type[Output]) -> Output:
            step = run.step(LEARN, self.name, f"{doing} ({kind.label})", kind=kind.name)
            answer = self.ask(step, about + request, output)
            step.done(f"{answer.summary()} ({kind.label})", kind=kind.name)
            return answer

        fields = ask("Finding what changes from case to case", prompts.FIELDS, Fields).fields
        sections = ask("Working out the sections", prompts.sections(fields, documents.values()), Sections)
        extras = ask("Looking for calculations and mistakes", prompts.extras(fields), Extras)
        operands = [operand for operand in extras.operands if operand.name not in {field.name for field in fields}]
        template.sections, template.cautions = sections.sections, extras.cautions
        template.calculations = usable(extras.calculations, fields + operands)
        template.fields = fields + used(operands, template.calculations)
        results = self.record_and_verify(kind, template, run)

        unreliable = unreliable_calculations(template, documents)
        if unreliable:
            template.calculations = [item for item in template.calculations if item not in unreliable]
            template.fields = fields + used(operands, template.calculations)
            title = f"Discarded {len(unreliable)} calculations that do not reproduce the documents ({kind.label})"
            run.note(LEARN, CODE, title, ", ".join(item.name for item in unreliable), kind=kind.name)
            results = verified(kind, template, run)

        if errors(results):
            correction = ask("Correcting the template", prompts.repair(template, results), Correction)
            template.fields, template.sections = correction.fields, correction.sections
            results = self.record_and_verify(kind, template, run)
        template.verified = not errors(results)
        return template

    def record_and_verify(self, kind: Kind, template: Template, run: Run) -> list[Check]:
        documents = kind.sources()
        step = run.step(LEARN, self.name, f"Reading off each document's values ({kind.label})", kind=kind.name)

        def record(name: str) -> Record:
            values = self.values(step, template, prompts.record(documents[name]), tag=name)
            return Record(name=name, origin="uploaded", values=values)

        records = parallel(record, list(documents))
        template.remember(records)
        step.done(f"Recorded the values of {len(records)} documents ({kind.label})", kind=kind.name)
        return verified(kind, template, run)

    def remember(self, kind: Kind, board: Board) -> None:
        notes = [note.text for note in board.take(self.name)]
        if not notes:
            return
        step = board.run.step(REVIEW, self.name, "Taking the reviewer's notes into the memory", kind=kind.name)
        found = self.ask(step, prompts.notes(kind, notes), Cautions)
        kind.update(lambda template: template.note(found.cautions))
        added = count(len(found.cautions), "caution")
        step.done(f"Added {added} to the memory", "; ".join(found.cautions), kind=kind.name, added=len(found.cautions))

    def reflect(self, memory: Memory, kind: Kind, changes: list[str], run: Run) -> None:
        step = run.step(LEARN, self.name, "Working out what your edits teach")
        lessons = [tools.record_lesson(kind, memory.shared)]
        step.done("Updated the lessons", self.act(step, prompts.reflect(memory.lessons(kind), changes), lessons))


def usable(proposed: list[ProposedCalculation], fields: list[Field]) -> list[Calculation]:
    defined = {field.name for field in fields}
    calculations = []
    for proposal in proposed:
        try:
            calculation = Calculation(**proposal.model_dump())
        except ValidationError:
            continue
        if set(names(calculation.formula)) <= defined and calculation.name not in defined:
            calculations.append(calculation)
    return calculations


def used(operands: list[Field], calculations: list[Calculation]) -> list[Field]:
    needed = {name for calculation in calculations for name in names(calculation.formula)}
    return [operand for operand in operands if operand.name in needed]


def verified(kind: Kind, template: Template, run: Run) -> list[Check]:
    results = verify(template, kind.sources())
    report(run, LEARN, f"Checked the memory against the documents ({kind.label})", results, kind=kind.name)
    return results
