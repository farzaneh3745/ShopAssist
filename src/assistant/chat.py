YES_WORDS = {"yes", "y", "yeah", "yep", "sure", "ok", "okay", "go ahead", "please do", "do it"}
NO_WORDS = {"no", "n", "nope", "don't", "do not", "stop", "never mind"}

DONE_MESSAGES = {
    "cancel": "Done, your order is now cancelled.",
    "return": "Done, your return request is registered.",
}

def missing_field(request):
    action = request.get("action")
    if action in ("track", "cancel", "return") and not request.get("order_id"):
        return "order_id"
    if action in ("return", "open_ticket") and not request.get("reason"):
        return "reason"
    return None

def missing_question(request):
    if request.get("action") == "other":
        return "I can help with your own orders: tracking, cancelling, returns or opening a ticket. What would you like to do?"
    field = missing_field(request)
    if field == "order_id":
        return "Which order do you mean? Please tell me the order number."
    if field == "reason":
        return "Could you tell me a bit more about the problem?"
    return None

def merge_request(pending, new, customer_text):
    if new.get("action") not in ("other", pending["action"]):
        return new 
    merged = dict(pending)
    if new.get("order_id"):
        merged["order_id"] = new["order_id"]
    elif missing_field(pending) == "order_id" and len(customer_text.split()) == 1:
        merged["order_id"] = customer_text.strip()  
    if new.get("reason"):
        merged["reason"] = new["reason"]
    elif missing_field(pending) == "reason":
        merged["reason"] = customer_text 
    return merged

def answer(backend, user, request):
    action = request["action"]
    order_id = request["order_id"]

    if action == "track":
        order = backend.get_order(user, order_id)
        if order is None:
            return "I cannot find this order.", None
        reply = f"Your order is **{order.status}**."
        if order.late:
            reply += " It is late, sorry about that."
        return reply, None

    if action in ("cancel", "return"):
        decision = backend.handle_request(user, order_id, action, confirmed=False)
        reply = decision.reason
        if decision.outcome == "ticket":
            ticket_id = backend.open_ticket(user, order_id, request.get("reason") or decision.reason, rule_id=decision.rule_id)
            reply += f" I opened ticket #{ticket_id} for you."
        return reply,decision

    if action == "open_ticket":
        ticket_id = backend.open_ticket(user, order_id, request["reason"], rule_id="customer")
        return f"I opened ticket #{ticket_id}. A staff member will look at it.", None
    
def make_reply(backend, user, request, writer=None):
    question = missing_question(request)
    if question:
        if request.get("action") == "other":
            return question, None
        return question, {"type": "details", "request": request}

    reply, decision = answer(backend, user, request)
    if writer:
        try:
            reply = writer(reply)
        except Exception:
            pass
    if decision:
         reply += f" (rule {decision.rule_id})" 
    if decision and decision.outcome == "allow":
        return reply + "\n\nShall I go ahead? (yes / no)", {"type": "confirm", "request": request}
    return reply, None

def respond(backend, user, waiting, customer_text, understand, writer=None):
    if waiting and waiting["type"] == "confirm":
        return confirm_step(backend, user, waiting["request"], customer_text)
    request = understand(customer_text)
    if waiting and waiting["type"] == "details":
        request = merge_request(waiting["request"], request, customer_text)
    return make_reply(backend, user, request, writer)

def confirm_step(backend, user, request, customer_text):
    text = customer_text.strip().lower().rstrip(".!")
    if text in YES_WORDS:
        decision = backend.handle_request(user, request["order_id"], request["action"], confirmed=True)
        if decision.outcome == "allow":
            return DONE_MESSAGES[request["action"]] + " (This is a simulation, nothing real was changed.)", None
        return f"{decision.reason} (rule {decision.rule_id})", None
    if text in NO_WORDS:
        return "OK, I didn't change anything.", None
    return "Please answer yes or no.", {"type": "confirm", "request": request}