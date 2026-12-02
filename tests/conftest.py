import json
from threading import Lock

import pytest

from legal_agent.agents import Reply, ToolCall
from legal_agent.memory import Calculation, Field, Memory, Record, Section
from legal_agent.runs import EventType, Run

SOURCE = """# CLAIM FOR DAMAGES

**Case No.:** {case_number}  
**Court:** {court}  

## STATEMENT OF CLAIM

- The contract was worth €{contract_value}.
- Award damages of €{damages} under § 280 BGB.
"""

CASE = "Case CFD-9 before the Regional Court Bonn. The contract was worth €300."
DOCUMENT_A = SOURCE.format(case_number="CFD-1", court="District Court Berlin", contract_value="100", damages="200")
DOCUMENT_B = SOURCE.format(case_number="CFD-2", court="Regional Court Hamburg", contract_value="250", damages="500")

FIELDS = [
    Field(name="case_number", label="Case number", type="text", description="The court's reference.", example="CFD-1"),
    Field(name="court", label="Court", type="text", description="The court filed in.", example="District Court Berlin"),
    Field(
        name="contract_value",
        label="Contract value",
        type="amount",
        description="Value of the contract.",
        example="100",
    ),
]
CALCULATIONS = [Calculation(name="damages", label="Damages", formula="2 * contract_value")]
SECTIONS = [
    Section(
        id="caption",
        heading="# CLAIM FOR DAMAGES",
        type="fixed",
        content="**Case No.:** {case_number}  \n**Court:** {court}",
    ),
    Section(
        id="claim",
        heading="## STATEMENT OF CLAIM",
        type="written",
        content="State the contract value and the damages sought.",
    ),
]
VALUES_OF = {
    "CFD-1": {"case_number": "CFD-1", "court": "District Court Berlin", "contract_value": "100"},
    "CFD-2": {"case_number": "CFD-2", "court": "Regional Court Hamburg", "contract_value": "250"},
    "CFD-9": {"case_number": "CFD-9", "court": "Regional Court Bonn", "contract_value": "300"},
}


class FakeLLM:
    model = "fake"

    def __init__(self, **answers):
        self.answers = answers
        self.requests = []
        self.lock = Lock()

    def complete(self, messages, tools, output=None, on_stream=None):
        request = messages[-1].get("content") or messages[-1].get("output")
        kind = output.__name__ if output else "text"
        with self.lock:
            self.requests.append((kind, request))
            answer = self.answers[kind]
            if isinstance(answer, list):
                answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if callable(answer):
            answer = answer(request)
        if isinstance(answer, Reply):
            return answer
        return Reply(
            text=answer if isinstance(answer, str) else json.dumps(answer),
            tool_calls=[],
            input_tokens=10,
            output_tokens=5,
        )

    def asked(self, kind):
        return [request for asked, request in self.requests if asked == kind]


def calling(*calls):
    tool_calls = [
        ToolCall(id=f"call_{index}", name=name, arguments=json.dumps(arguments))
        for index, (name, arguments) in enumerate(calls)
    ]
    return Reply(text="", tool_calls=tool_calls, input_tokens=10, output_tokens=5)


def values_in(request):
    return next(values for case_number, values in VALUES_OF.items() if case_number in request)


def dump(items):
    return [item.model_dump() for item in items]


def learn_everything(template):
    template.fields = FIELDS
    template.calculations = CALCULATIONS
    template.sections = SECTIONS
    template.verified = True
    template.records = [
        Record(name="a.md", origin="uploaded", values=VALUES_OF["CFD-1"]),
        Record(name="b.md", origin="uploaded", values=VALUES_OF["CFD-2"]),
    ]


def change(kind, **parts):
    return kind.update(lambda template: [setattr(template, name, value) for name, value in parts.items()])


def steps(run, stage=None):
    return [
        (event.data["actor"], event.data["status"], event.data["title"])
        for event in run.events
        if event.type == EventType.STEP_UPDATED
        and event.data["status"] != "running"
        and stage in (None, event.data["stage"])
    ]


def messages(run):
    return [
        (event.data["sender"], event.data["to"], event.data["text"])
        for event in run.events
        if event.type == EventType.MESSAGE_POSTED
    ]


@pytest.fixture
def memory(tmp_path):
    return Memory(tmp_path / "memory")


@pytest.fixture
def new_kind(memory):
    memory.upload("a.md", DOCUMENT_A)
    memory.upload("b.md", DOCUMENT_B)
    memory.file("a.md", "claims")
    memory.file("b.md", "claims")
    return memory.kind("claims")


@pytest.fixture
def kind(new_kind):
    new_kind.update(learn_everything)
    return new_kind


@pytest.fixture
def run(tmp_path):
    return Run(tmp_path / "runs", "test")
