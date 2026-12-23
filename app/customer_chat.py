import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from src.assistant.chat import make_reply, respond,confirm_step
from src.assistant.llm import understand_request, write_reply
from src.backend import Backend

DB_PATH = ROOT / "data" / "demo.db"

backend = Backend(str(DB_PATH))
DEMO_USERS = ["customer1", "customer2", "staff1", "admin1"]

MENU_LABELS = {
    "track": "Track an order",
    "cancel": "Cancel an order",
    "return": "Return an item",
    "open_ticket": "Open a ticket",
}

def add_message(role, content):
    st.session_state.messages.append({"role": role, "content": content})

def show_menu():
    waiting = st.session_state.get("waiting")
    if waiting and waiting["type"] == "confirm":
        choice = None
        if st.button("Yes, go ahead"):
            choice = "yes"
        if st.button("No"):
            choice = "no"
        if choice:
            add_message("user", choice)
            reply, st.session_state.waiting = confirm_step(backend, user, waiting["request"], choice)
            add_message("assistant", reply)
            st.rerun()
        return
    with st.form("menu", clear_on_submit=True):
        action = st.radio("What do you need?", list(MENU_LABELS), format_func=MENU_LABELS.get, horizontal=True)
        order_id = st.selectbox("Which order?", [order.order_id for order in orders])
        reason = st.text_input("Reason (only for a return or a ticket)")
        sent = st.form_submit_button("Send")

    if sent:
        request = {"action": action, "order_id": order_id, "reason": reason.strip() or None}
        add_message("user", f"{MENU_LABELS[action]}: {order_id}")
        reply, st.session_state.waiting = make_reply(backend, user, request)
        add_message("assistant", reply)
        st.session_state.gemini_down = False
        st.rerun()

def show_login():
    st.subheader("Log in")
    username = st.selectbox("Who are you?", DEMO_USERS)
    if st.button("Log in"):
        st.session_state.username = username
        st.rerun()

st.set_page_config(page_title="ShopAssist", page_icon="🛒")
st.title("🛒 ShopAssist")
if "username" not in st.session_state:
    show_login()
    st.stop()

user = backend.get_user(st.session_state.username)

with st.sidebar:
    st.subheader(f"Logged in as {user.username}")
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()

if not user.is_customer:
    st.info(f"You are logged in as {user.role}. The {user.role} page is coming soon.")
    st.stop()

st.caption("Customer support chat. All actions are simulated.")

with st.sidebar:
    baseline_mode = st.toggle("Baseline mode (menu, no Gemini)")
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

if baseline_mode or st.session_state.get("gemini_down"):
    show_menu()
    if st.session_state.get("gemini_down") and st.button("Try the chat again"):
        st.session_state.gemini_down = False
        st.rerun()
else:
    customer_text = st.chat_input("Type your message...")
    if customer_text:
        add_message("user", customer_text)
        try:
            reply, st.session_state.waiting = respond(
                backend, user, st.session_state.get("waiting"), customer_text,
                understand=understand_request, writer=write_reply,
            )
        except Exception as error:
            print("Chat error:", error)
            add_message("assistant", "The assistant is busy right now. Please choose what you need from the menu below.")
            st.session_state.gemini_down = True
            st.rerun()

        add_message("assistant", reply)
        st.rerun()