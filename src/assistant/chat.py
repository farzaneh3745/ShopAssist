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