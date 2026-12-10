import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from src.assistant.chat import missing_question
from src.assistant.llm import understand_request
from src.backend import Backend

DB_PATH = ROOT / "data" / "demo.db"

backend = Backend(str(DB_PATH))
user = backend.get_user("customer1")  


def answer(request):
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


st.set_page_config(page_title="ShopAssist", page_icon="🛒")
st.title("🛒 ShopAssist")
st.caption("Customer support chat. All actions are simulated.")

with st.sidebar:
    st.subheader(f"Logged in as {user.username}")
    st.write("Your orders:")
    orders = backend.list_my_orders(user)
    st.dataframe(
        [{"Order": order.order_id, "Status": order.status} for order in orders],
        hide_index=True,
        column_config={"Order": st.column_config.TextColumn(width="small")},
    )

if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "Hi! I can help you track an order, cancel it, request a return or open a ticket. What can I do for you?"}]

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

customer_text = st.chat_input("Type your message...")
if customer_text:
    st.session_state.messages.append({"role": "user", "content": customer_text})
    try:
        request = understand_request(customer_text)
    except Exception:
        st.error("The assistant is not available right now. Please try again in a moment.")
        st.session_state.messages.pop()
        st.stop()

    question = missing_question(request)
    if question:
        reply = question
    else:
        reply = answer(request)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.rerun()