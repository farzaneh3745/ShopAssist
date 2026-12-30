import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backend import Backend  

backend = Backend(str(ROOT / "data" / "demo.db"))
DEMO_USERS = ["customer1", "customer2", "staff1", "admin1"]

CHAT = st.Page("customer_chat.py", title="Chat", icon="🛒")
STAFF = st.Page("staff_dashboard.py", title="Staff dashboard", icon="🎫")
ADMIN = st.Page("admin_rules.py", title="Shop rules", icon="⚙️")

def show_login():
    st.set_page_config(page_title="ShopAssist", page_icon="🛒", layout="centered")
    st.title("🛒 ShopAssist")
    st.subheader("Log in")
    username = st.selectbox("Who are you?", DEMO_USERS)
    if st.button("Log in"):
        st.session_state.username = username
        st.session_state.staff_username = username
        st.session_state.admin_username = username
        st.rerun()

if "username" not in st.session_state:
    st.navigation([st.Page(show_login, title="Log in")]).run()
    st.stop()

user = backend.get_user(st.session_state.username)
if user.role == "admin":
    pages = [ADMIN]
elif user.role == "staff":
    pages = [STAFF]
else:
    pages = [CHAT]

st.navigation(pages).run()