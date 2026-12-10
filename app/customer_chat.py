import sys
from pathlib import Path
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.assistant.chat import missing_question
from src.assistant.llm import understand_request

st.set_page_config(page_title="ShopAssist", page_icon="🛒")
st.title("🛒 ShopAssist")
st.caption("Customer support chat. All actions are simulated.")

if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "Hi! I can help you track an order, cancel it, request a return or open a ticket. What can I do for you?"}
    ]


# Show the whole conversation
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
         st.markdown(message["content"])



# The customer's turn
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
        reply = f"Got it: {request['action']} for order {request['order_id']}. (The backend is not connected yet.)"  

    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.rerun()