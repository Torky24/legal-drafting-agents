from legal_agent.agents import Board
from legal_agent.runs import EventType


def test_a_message_waits_on_the_board_until_its_recipient_takes_it_and_is_logged(run):
    board = Board(run, "review")

    board.post("reviewer", "drafter", "Name the breach.", "claim")
    board.post("reviewer", "you", "Check the deadline.")

    assert [message.text for message in board.take("drafter")] == ["Name the breach."]
    assert board.take("drafter") == []
    assert [message.text for message in board.take("you")] == ["Check the deadline."]
    assert [event.data["to"] for event in run.events if event.type == EventType.MESSAGE_POSTED] == ["drafter", "you"]
