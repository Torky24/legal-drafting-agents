from collections import defaultdict

from legal_agent.agents import tools
from legal_agent.agents.agent import Agent
from legal_agent.agents.board import DRAFTER, LAWYER, REVIEWER, Board
from legal_agent.agents.llm import LLM
from legal_agent.checks import Check, Finding, check, errors, report, summary
from legal_agent.draft import Draft, Part
from legal_agent.memory import Kind, Memory, Template
from legal_agent.parallel import parallel
from legal_agent.prompts import drafter as prompts
from legal_agent.prompts import instructions
from legal_agent.prompts.drafter import Choice, Revision
from legal_agent.runs import DRAFT, REVIEW, Run, Step
from legal_agent.text import count


class NoFittingKind(RuntimeError):
    pass


class Drafter(Agent):
    def __init__(self, llm: LLM):
        super().__init__(DRAFTER, instructions.DRAFTER, llm)

    def choose(self, memory: Memory, case_details: str, run: Run) -> Kind:
        step = run.step(DRAFT, self.name, "Deciding which kind of document this case calls for")
        choice = self.ask(step, prompts.choose(memory.learned(), case_details), Choice)
        kind = next((kind for kind in memory.learned() if kind.name == choice.kind), None)
        if kind is None:
            step.fail("Nothing in the firm's memory fits this case", choice.reason)
            raise NoFittingKind(f"Nothing in the firm's memory fits this case. {choice.reason}")
        step.done(f"This calls for a {kind.label}", choice.reason, kind=kind.name)
        return kind

    def extract(self, template: Template, case_details: str, run: Run) -> dict[str, str]:
        step = run.step(DRAFT, self.name, "Reading the case and filling in the fields")
        values = self.values(step, template, prompts.extract(case_details))
        missing = [field.label for field in template.fields if field.name not in values]
        step.done(
            f"Filled in {len(values)} of {len(template.fields)} fields",
            f"Not in the case details: {', '.join(missing)}" if missing else "Every field was in the case details",
            values=values,
        )
        return values

    def write(self, draft: Draft, run: Run) -> list[Check]:
        results = self.write_sections(draft, draft.written, [], "Writing", "Wrote", run)
        problems = [finding for finding in errors(results) if finding.section]
        failed = [part for part in draft.written if part.id in {finding.section for finding in problems}]
        if failed:
            results = self.write_sections(draft, failed, problems, "Fixing", "Fixed", run)
        return results

    def write_sections(
        self, draft: Draft, parts: list[Part], problems: list[Finding], doing: str, did: str, run: Run
    ) -> list[Check]:
        sections = count(len(parts), "section")
        step = run.step(DRAFT, self.name, f"{doing} {sections} at once", produces="document", parts=draft.dump())
        brief = prompts.brief(draft)
        parallel(lambda part: self.write_section(draft, part, brief, problems, step), parts)
        words = f"{len(draft.text.split())} words in the document"
        step.done(f"{did} {sections}", words, produces="document", parts=draft.dump())
        results = check(draft)
        report(run, DRAFT, "Checked the draft", results)
        return results

    def write_section(self, draft: Draft, part: Part, brief: str, problems: list[Finding], step: Step) -> None:
        mine = [finding for finding in problems if finding.section == part.id]
        request = brief + prompts.section(part, mine)
        draft.write(part, self.act(step, request, [tools.calculate(draft)], tag=part.id))

    def hand_off(self, draft: Draft, results: list[Check], board: Board) -> None:
        missing = [field.label for field in draft.template.fields if field.name not in draft.values]
        omitted = [part.id for part in draft.written if part.omitted]
        message = [f"The draft is ready for review: {summary(results)}."]
        message += [f"The case details did not give: {', '.join(missing)}."] if missing else []
        message += [f"I left out: {', '.join(omitted)}."] if omitted else []
        board.post(self.name, REVIEWER, " ".join(message))

    def revise(self, draft: Draft, board: Board) -> None:
        notes = defaultdict(list)
        for message in board.take(self.name):
            notes[message.section].append(message.text)
        parts = [part for part in draft.written if part.id in notes]
        if not parts:
            return
        sections = count(len(parts), "section")
        step = board.run.step(REVIEW, self.name, f"Answering the reviewer on {sections}")
        earlier = {part.id: part.body for part in parts}
        answers = parallel(lambda part: self.reconsider(draft, part, notes[part.id], step), parts)
        for part, answer in zip(parts, answers):
            part.body = (answer.body or "").strip() or part.body
        rejected = {finding.section for finding in errors(check(draft))}
        for part, answer in zip(parts, answers):
            asked = " ".join(notes[part.id])
            if part.body == earlier[part.id]:
                outcome = f"I left the section as it was. {answer.reply}"
            elif part.id in rejected:
                part.body = earlier[part.id]
                outcome = "My revision failed the code checks, so the earlier version stands."
            else:
                outcome = f"I revised the section. {answer.reply}"
            board.post(self.name, LAWYER, f"{outcome} The reviewer had written: {asked}", part.id)
        revised = sum(part.body != earlier[part.id] for part in parts)
        step.done(f"Revised {revised} of {sections}", produces="document", parts=draft.dump(), revised=revised)
        report(board.run, REVIEW, "Checked the draft", check(draft))

    def reconsider(self, draft: Draft, part: Part, notes: list[str], step: Step) -> Revision:
        request = prompts.revision(draft, part, notes)
        return self.ask(step, request, Revision, [tools.calculate(draft)], tag=part.id)
