import json
import time

import pytest
from conftest import CASE, DOCUMENT_A, FakeLLM, learn_everything, values_in
from fastapi.testclient import TestClient

from legal_agent.agents import Team
from legal_agent.api.app import app
from legal_agent.api.dependencies import firm_memory, new_team, run_store
from legal_agent.runs import Runs

ANSWERS = {
    "Choice": {"kind": "claims", "reason": "A contract dispute."},
    "CaseValues": values_in,
    "text": "The contract was worth €300.",
    "Review": {"summary": "Fine.", "for_learner": [], "for_drafter": [], "for_lawyer": []},
}


def unavailable():
    raise RuntimeError("The model is not available")


@pytest.fixture
def client(tmp_path, memory):
    store = Runs(tmp_path / "runs")
    app.dependency_overrides[firm_memory] = lambda: memory
    app.dependency_overrides[run_store] = lambda: store
    app.dependency_overrides[new_team] = lambda: lambda: Team.of(FakeLLM(**ANSWERS))
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def learned(client, memory):
    memory.upload("a.md", DOCUMENT_A)
    memory.file("a.md", "claims")
    memory.kind("claims").update(learn_everything)
    return client


def events_of(client, run_id):
    body = client.get(f"/api/runs/{run_id}/events").text
    return [json.loads(line.removeprefix("data: ")) for line in body.splitlines() if line.startswith('data: {"')]


def test_day_zero_is_empty_and_uploads_wait_unsorted_until_the_learner_files_them(client):
    assert client.get("/api/memory").json() == {"uploads": [], "kinds": []}

    uploaded = client.post("/api/uploads", files={"files": ("a.md", DOCUMENT_A)})

    assert uploaded.json() == {"uploads": ["a.md"], "kinds": []}
    assert client.delete("/api/uploads/a.md").json() == {"uploads": [], "kinds": []}


def test_learning_and_drafting_are_refused_until_there_is_something_to_work_from(client):
    assert client.post("/api/learn", json={}).status_code == 409
    assert client.post("/api/draft", json={"case_details": CASE}).status_code == 409


def test_a_kinds_memory_and_documents_can_be_read(learned):
    overview = learned.get("/api/memory").json()

    assert overview["kinds"] == [{"name": "claims", "documents": ["a.md"], "unlearned": [], "learned": True}]
    assert [field["name"] for field in learned.get("/api/memory/claims").json()["fields"]] == [
        "case_number",
        "court",
        "contract_value",
    ]
    assert learned.get("/api/memory/_shared").json()["fields"] == []


def test_the_shared_layer_can_be_read_but_nothing_can_be_approved_into_it(learned):
    approval = {"name": "x", "document": "text", "values": {}}

    assert learned.post("/api/memory/_shared/approve", json=approval).status_code == 422


def test_an_upload_that_is_not_text_is_refused(client):
    assert client.post("/api/uploads", files={"files": ("scan.pdf", b"\xff\xfe\x00")}).status_code == 422


def test_a_run_whose_last_line_was_cut_off_is_still_listed(client, tmp_path):
    (tmp_path / "runs").mkdir(exist_ok=True)
    started = '{"run_id":"cut","seq":0,"at":"2026-01-01T00:00:00Z","type":"run_started","data":{"name":"draft"}}'
    (tmp_path / "runs" / "cut.jsonl").write_text(started + '\n{"run_id":"cut","seq":1,"at":')

    assert [(run["id"], run["status"]) for run in client.get("/api/runs").json()] == [("cut", "interrupted")]


def test_unknown_kinds_and_runs_are_not_found(learned):
    assert learned.get("/api/memory/missing").status_code == 404
    assert learned.get("/api/memory/Bad Name").status_code == 422
    assert learned.get("/api/runs/missing/events").status_code == 404


def test_a_draft_run_needs_no_kind_from_the_caller_and_streams_its_events(learned):
    run_id = learned.post("/api/draft", json={"case_details": CASE}).json()["run_id"]
    events = events_of(learned, run_id)

    assert (events[0]["type"], events[0]["data"]) == ("run_started", {"name": "draft", "case_details": CASE})
    assert events[-1]["data"] == {"name": "draft", "ok": True}
    for _ in range(50):
        summary = learned.get("/api/runs").json()[0]
        if summary["status"] == "done":
            break
        time.sleep(0.02)
    assert (summary["id"], summary["name"], summary["status"], summary["model_calls"]) == (run_id, "draft", "done", 4)


def test_approving_a_draft_unchanged_adds_it_to_the_memory_without_a_run(learned):
    approval = {"name": "cfd_9", "document": "# CLAIM FOR DAMAGES", "values": {"case_number": "CFD-9"}}

    assert learned.post("/api/memory/claims/approve", json=approval).json() == {"run_id": None}
    assert "cfd_9.md" in learned.get("/api/memory").json()["kinds"][0]["documents"]
    assert learned.get("/api/memory/claims").json()["records"][-1] == {
        "name": "cfd_9.md",
        "origin": "approved",
        "values": {"case_number": "CFD-9"},
    }


def test_a_run_that_cannot_start_its_agent_is_reported_as_failed_instead_of_vanishing(learned):
    app.dependency_overrides[new_team] = lambda: unavailable

    run_id = learned.post("/api/draft", json={"case_details": CASE}).json()["run_id"]

    assert events_of(learned, run_id)[-1]["data"] == {
        "name": "draft",
        "ok": False,
        "error": "The model is not available",
    }


def test_an_edited_approval_starts_a_run_that_learns_from_the_edit(learned):
    approval = {
        "name": "cfd_9",
        "original": "# CLAIM",
        "document": "# CLAIM FOR DAMAGES",
        "values": {"case_number": "CFD-9"},
    }

    run_id = learned.post("/api/memory/claims/approve", json=approval).json()["run_id"]

    assert [event["data"]["title"] for event in events_of(learned, run_id) if event["type"] == "step_updated"][:2] == [
        "Edited and approved a draft",
        "Added the approved document to the firm's memory",
    ]
