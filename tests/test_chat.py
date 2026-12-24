import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from seed_demo_db import seed  
from src.assistant.chat import merge_request, respond  
from src.backend import Backend  

PROCESSING = "15bed8e2fec7fdbadb186b57c46c92f2"  # customer1, can be cancelled
SHIPPED = "ee64d42b8cf066f35eac1cf57de1aa85"     # customer1, already shipped


@pytest.fixture
def backend(tmp_path):
    db_path = tmp_path / "test.db"
    seed(db_path)
    return Backend(str(db_path))


def fake_gemini(answers):
    answers = iter(answers)
    return lambda text: next(answers)


def test_memory_fills_the_order_number():
    pending = {"action": "cancel", "order_id": None, "reason": None}
    new = {"action": "other", "order_id": None, "reason": None}
    merged = merge_request(pending, new, PROCESSING)
    assert merged["action"] == "cancel"
    assert merged["order_id"] == PROCESSING


def test_memory_uses_the_message_as_reason():
    pending = {"action": "return", "order_id": "X", "reason": None}
    new = {"action": "other", "order_id": None, "reason": None}
    assert merge_request(pending, new, "it is too small")["reason"] == "it is too small"


def test_new_topic_replaces_the_pending_request():
    pending = {"action": "cancel", "order_id": None, "reason": None}
    new = {"action": "track", "order_id": SHIPPED, "reason": None}
    assert merge_request(pending, new, "where is it")["action"] == "track"


def test_cancel_happens_only_after_yes(backend):
    user = backend.get_user("customer1")
    gemini = fake_gemini([
        {"action": "cancel", "order_id": None, "reason": None},
        {"action": "other", "order_id": None, "reason": None},
    ])
    reply, waiting = respond(backend, user, None, "cancel my order", gemini)
    assert waiting["type"] == "details"
    reply, waiting = respond(backend, user, waiting, PROCESSING, gemini)
    assert waiting["type"] == "confirm"
    assert backend.get_order(user, PROCESSING).status == "processing"  # nothing changed yet
    reply, waiting = respond(backend, user, waiting, "yes", gemini)
    assert waiting is None
    assert backend.get_order(user, PROCESSING).status == "canceled"


def test_no_changes_nothing(backend):
    user = backend.get_user("customer1")
    gemini = fake_gemini([{"action": "cancel", "order_id": PROCESSING, "reason": None}])
    reply, waiting = respond(backend, user, None, "cancel it", gemini)
    reply, waiting = respond(backend, user, waiting, "no", gemini)
    assert "didn't change" in reply
    assert backend.get_order(user, PROCESSING).status == "processing"


def test_unclear_answer_asks_again(backend):
    user = backend.get_user("customer1")
    gemini = fake_gemini([{"action": "cancel", "order_id": PROCESSING, "reason": None}])
    reply, waiting = respond(backend, user, None, "cancel it", gemini)
    reply, waiting = respond(backend, user, waiting, "hmm maybe", gemini)
    assert waiting["type"] == "confirm"
    assert backend.get_order(user, PROCESSING).status == "processing"


def test_rejected_request_does_not_ask_for_confirmation(backend):
    user = backend.get_user("customer1")
    gemini = fake_gemini([{"action": "cancel", "order_id": SHIPPED, "reason": None}])
    reply, waiting = respond(backend, user, None, "cancel it", gemini)
    assert waiting is None
    assert "R2" in reply