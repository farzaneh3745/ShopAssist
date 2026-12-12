def missing_question(request):
    """Return a follow-up question if something is missing, or None if the request is complete."""
    action = request.get("action")

    if action == "other":
        return "I can help with your own orders: tracking, cancelling, returns or opening a ticket. What would you like to do?"

    if action in ("track", "cancel", "return") and not request.get("order_id"):
        return "Which order do you mean? Please tell me the order number."

    if action in ("return", "open_ticket") and not request.get("reason"):
        return "Could you tell me a bit more about the problem?"

    return None


def answer(backend, user, request):
    action = request["action"]
    order_id = request["order_id"]

    if action == "track":
        order = backend.get_order(user, order_id)
        if order is None:
            return "I cannot find this order."
        reply = f"Your order is **{order.status}**."
        if order.late:
            reply += " It is late, sorry about that."
        return reply

    if action in ("cancel", "return"):
        decision = backend.handle_request(user, order_id, action, confirmed=False)
        return f"{decision.reason} (rule {decision.rule_id})"

    if action == "open_ticket":
        ticket_id = backend.open_ticket(user, order_id, request["reason"], rule_id="customer")
        return f"I opened ticket #{ticket_id}. A staff member will look at it."
    
def make_reply(backend, user, request, writer=None):
    question = missing_question(request)
    if question:
        return question
    reply = answer(backend, user, request)
    if writer:
        try:
            reply = writer(reply)
        except Exception:
            pass 
    return reply