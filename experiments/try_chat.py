from src.assistant.chat import missing_question

requests = [
    {"action": "track", "order_id": "B456", "reason": None},
    {"action": "cancel", "order_id": None, "reason": None},
    {"action": "return", "order_id": "A123", "reason": None},
    {"action": "return", "order_id": "A123", "reason": "too small"},
    {"action": "other", "order_id": "C789", "reason": None},
]

for request in requests:
    print("Request: ", request)
    print("Question:", missing_question(request))
    print()