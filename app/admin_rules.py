"""Admin rule editor (Sharani's part, v0.2).

The admin sees the active shop rules and every saved version, changes the
return window and saves the change as a NEW rule version. Old versions are
never edited, so every past decision can be traced to the rules it used.

All saving goes through the Backend (Lokesh): get_active_rules,
list_rule_versions and create_rule_version. The role comes from the login
(backend.get_user), never from anything typed in a chat.

Needs the v0.2 backend (pull request #12).

Run:  python -m streamlit run app/admin_rules.py
"""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from src.backend import Backend

DB_PATH = ROOT / "data" / "demo.db"
backend = Backend(str(DB_PATH))

ADMIN_USERS = ["admin1"]

st.set_page_config(page_title="ShopAssist admin", layout="wide")


# -- helpers --------------------------------------------------------------
def flash(kind: str, text: str):
    st.session_state.flash = (kind, text)


def rule_text(rule) -> str:
    if rule is None:
        return "(not present)"
    return f"{rule.get('condition', '')} -> {rule.get('outcome', '')}"


def rule_changes(old_rules: list, new_rules: list) -> list:
    """Rows for every rule that differs between two versions."""
    old = {r.get("id"): r for r in old_rules}
    new = {r.get("id"): r for r in new_rules}
    rows = []
    for rid in sorted(set(old) | set(new), key=str):
        if old.get(rid) != new.get(rid):
            rows.append({"Rule": rid,
                         "Before": rule_text(old.get(rid)),
                         "After": rule_text(new.get(rid))})
    return rows


# -- the v0.2 backend must be there ---------------------------------------
needed = ("get_active_rules", "list_rule_versions", "create_rule_version")
if not all(hasattr(backend, name) for name in needed):
    st.error("This page needs the v0.2 backend (Lokesh's pull request #12). "
             "Update your code and run it again.")
    st.stop()


# -- login ----------------------------------------------------------------
def show_login():
    st.title("ShopAssist: admin login")
    username = st.selectbox("Who are you?", ADMIN_USERS)
    if st.button("Log in"):
        st.session_state.admin_username = username
        st.rerun()


username = st.session_state.get("admin_username")
if not username:
    show_login()
    st.stop()

admin = backend.get_user(username)
if admin is None or admin.role != "admin":
    st.error("This page is only for admin accounts.")
    st.session_state.pop("admin_username", None)
    st.stop()

with st.sidebar:
    st.write(f"Logged in as **{admin.username}** ({admin.role})")
    if st.button("Log out"):
        st.session_state.pop("admin_username", None)
        st.rerun()

st.title("Shop rules")

if "flash" in st.session_state:
    kind, text = st.session_state.pop("flash")
    (st.success if kind == "success" else st.error)(text)

active = backend.get_active_rules()
versions = backend.list_rule_versions()
current_window = int(active["params"]["return_window_days"])

col1, col2, col3 = st.columns(3)
col1.metric("Active version", active["version"])
col2.metric("Return window (days)", current_window)
col3.metric("Saved versions", len(versions))

# -- current rules --------------------------------------------------------
st.subheader(f"Active rules ({active['version']})")
st.dataframe(active["rules"], width="stretch", hide_index=True)
st.caption("Created on " + str(active["created_at"]) +
           ". The window shown above is what decisions use. The texts are "
           "reference text. A change always creates a new version.")

# -- edit -----------------------------------------------------------------
st.subheader("Create a new version")
st.warning("Only the **return window** changes how decisions are made. "
           "The rule texts in the table above are the original wording and "
           "do not update when the window changes, so always read the window "
           "value. The cancellable states and the other rules are fixed in "
           "the code for now.")

new_window = st.number_input(
    "Return window in days (1 to 90)",
    min_value=1, max_value=90, value=current_window, step=1,
    key=f"window_{active['version']}",
)

if new_window == current_window:
    st.info("The window is the same as in the active version, so there is "
            "nothing to save yet.")
else:
    st.info(f"The new version will use a return window of {int(new_window)} "
            f"days instead of {current_window}. Past decisions keep citing "
            f"{active['version']}.")

confirm = st.checkbox("I confirm that I want to create a new rule version",
                      key=f"confirm_{active['version']}")

if st.button("Save as new version", type="primary",
             disabled=(new_window == current_window or not confirm)):
    new_version = backend.create_rule_version(
        admin, active["rules"], return_window_days=int(new_window))
    if new_version:
        flash("success", f"Saved {new_version} with a return window of "
                         f"{int(new_window)} days. It is now the active version.")
    else:
        flash("error", "The version was not saved. The window must be a whole "
                       "number from 1 to 90, and your role must be admin.")
    st.rerun()

# -- history --------------------------------------------------------------
st.subheader("All versions")
st.dataframe(
    [
        {
            "Version": v["version"],
            "Created": v["created_at"],
            "Return window (days)": v["params"]["return_window_days"],
            "Active": "yes" if v["version"] == active["version"] else "",
        }
        for v in versions
    ],
    width="stretch",
    hide_index=True,
)

# -- compare --------------------------------------------------------------
if len(versions) >= 2:
    st.subheader("Compare two versions")
    names = [v["version"] for v in versions]
    by_name = {v["version"]: v for v in versions}
    left, right = st.columns(2)
    older = left.selectbox("From", names, index=len(names) - 2, key="cmp_from")
    newer = right.selectbox("To", names, index=len(names) - 1, key="cmp_to")
    a, b = by_name[older], by_name[newer]
    wa = a["params"]["return_window_days"]
    wb = b["params"]["return_window_days"]
    if wa == wb:
        st.write(f"Return window: {wa} days in both versions.")
    else:
        st.write(f"Return window: **{wa} days** in {older}, "
                 f"**{wb} days** in {newer}.")
    changes = rule_changes(a["rules"], b["rules"])
    if changes:
        st.dataframe(changes, width="stretch", hide_index=True)
    else:
        st.write("The rule texts are identical in both versions.")
