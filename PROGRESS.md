# Progress Log

## Week 1 (23 – 29 Nov 2026)

**Done**
- Project allocated: ShopAssist (team GenAI_DSC120A_04)
- Created the GitHub repository and added Lokesh and Sharani as collaborators (Farzaneh)
- Split the work between team members (Farzaneh)
- Wrote proposal sections 1, 2, 3, 6, 7, 8, 11, 12 and 13 (Farzaneh)
- Wrote proposal sections 9 and 10, plus risks (Sharani)
- Wrote proposal sections 4 and 5, plus risks (Lokesh)
- Set up the project environment: requirements.txt and .env.example (Farzaneh)
- Built the Gemini request translator, the missing-info check and the reply writer (Farzaneh)
- Found that the reply writer dropped the word "simulated"; fixed it by making the prompt stricter (Farzaneh)

## Week 2 (30 Nov – 6 Dec 2026)

**Done**
- Reviewed the full proposal and fixed small wording issues (Farzaneh)

**Next (for v0.1, by 10 Dec)**
- Farzaneh: customer chat page in Streamlit
- Lokesh: load the Olist data into SQLite and write the first rules
- Sharani: first fictional shop rules and the first 20 test scenarios


## Week 3 (7 – 13 Dec 2026)

**Done**
- Updated the user stories and usability review details in the proposal (Sharani)
- Wrote the shop rules R1–R10 in docs/rules_v1.md (Sharani)
- Wrote the first 20 test scenarios in tests/scenarios/scenarios_v1.csv (Sharani)
- Built the backend: rules engine for R1–R10, SQLite database, ownership checks, confirm-before-change, duplicate protection, tickets, staff undo and change history (Lokesh)
- Wrote the Olist loader and a small demo database built from the scenario orders (Lokesh)
- Wrote 47 automated tests with pytest, including all 20 scenarios; all pass (Lokesh)
- Reorganised the repository into folders: app, src/assistant, src/backend, scripts, tests, experiments (Farzaneh)
- Built the customer chat page in Streamlit (Farzaneh)
- Connected the chat page to the backend: track, cancel and return checks, and opening tickets (Farzaneh)
- Built the menu-based baseline (no Gemini), with a switch in the sidebar (Farzaneh)
- Removed the two note lines in docs/proposal.md (Sharani)
- Published release v0.1 on GitHub (Farzaneh)

## Plan for v0.2 (by 28 Dec)

**Farzaneh**
- Confirmation step: the customer says yes or no before a cancel or return is carried out
- Conversation memory: if the assistant asks "which order?", the next message is linked to the same request
- Login page for customer, staff and admin (the role comes from login only)
- Use the Gemini reply writer for the final answers

**Lokesh**
- Read the rules from the rule_versions table instead of fixed values, so the admin can save a new version
- Backend functions for the admin rule editor (save and list rule versions)
- Load the full Olist data and check it
- Tests for the new parts, and run all 50 scenarios automatically

**Sharani**
- Staff dashboard page: open tickets, decisions with a reason, undo and history (the backend functions already exist)
- Admin rule editor page (together with Lokesh)
- Write the remaining 30 scenarios (50 in total)
- Find at least 3 people outside the team for the usability review


## Week 4,5 (12 – 28 Dec 2026)

**Done**
- Demo login page; the role comes from login only (Farzaneh)
- Conversation memory: the next message fills the missing order number or reason (Farzaneh)
- Confirmation step: cancel and return happen only after the customer says yes, in chat and menu (Farzaneh)
- Grey-area returns (R5, R6) now open a real ticket for staff (Farzaneh)
- Fixed the reply writer claiming actions were done; the rule id now always shows (Farzaneh)
- Switched to gemini-3.1-flash-lite because 3.5-flash often timed out (503/504) (Farzaneh)
- Added 7 automated tests for chat memory and confirmation; all 54 tests pass (Farzaneh, #1)
- Compared the menu with Gemini on 20 scenarios: Results in evaluation/results.md (Farzaneh, #2)

**Next (by 28 Dec)**
- Lokesh: read rules from the database (#4), backend functions for the admin page (#5), full Olist dataset (#6)
- Sharani: staff page (#7), admin page (#8), 30 more scenarios (#9), usability review (#10)
- Farzaneh: review teammates' work, then release v0.2- Lokesh v0.2 backend (26 Dec): rules read from the `rule_versions`
  table (#4, active version drives the return window, decisions/audit
  cite the version used); admin-editor backend API (#5)
  `get_active_rules()` / `list_rule_versions()` / admin-only
  `create_rule_version()`; staff-dashboard queries `ticket_detail()` /
  `list_closed_tickets()` / `dashboard_counts()`. Draft scenarios
  21-50 (from R1-R10, not Sharani's) integrated and marked draft, to
  swap for Sharani's own 30 (#9). 84 backend tests pass under real
  pytest; full-journey check 15/15. Full Olist load (#6) still needs
  the Kaggle CSVs in `data/raw/`.
- Update (26 Dec, #6 done): full Olist dataset loaded locally — 99,441 orders, data-quality counts match the proposal (8 delivered without delivery date; 160 without approval date, 14 of them delivered; 1,359 carrier-before-approval). See `docs/olist_load_report.md`. Raw CSVs/DB stay local and git-ignored.
- Update (26 Dec, PR #12 merged): Farzaneh merged Lokesh's v0.2 backend. Disputed returns keep as-is (R4 reject at 17+ days even if disputed); scenario 7 unchanged (demo DB). Sharani's scenarios 21-50 (#9, PR #13) seeded into the demo DB (29 orders total), Lokesh's draft scenarios removed. 83 tests pass + 1 xfail: scenario 33 expects an R5 ticket for a disputed 20-day return, which conflicts with the agreed R4 rule — team to fix the CSV or the rule.
