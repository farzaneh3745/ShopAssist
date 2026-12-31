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

- Rules are read from the database, so the admin can change them (Lokesh, #4)
- Backend functions for the admin page and the staff page (Lokesh, #5)
- Full Olist dataset loaded locally, 99,441 orders; report in docs/olist_load_report.md (Lokesh, #6)
- Approving a ticket now carries out the action, e.g. the return; bug found while testing (Lokesh)
- Orders for scenarios 21-50 added to the demo database, 29 orders in total (Lokesh)
- Staff page: login for staff and admin only; ticket queue sorted by waiting time; case view with the order's history(Sharani,#7)
- Staff page: approve or reject a ticket with a reason code, preview the message the customer will get, undo the latest change (Sharani, #7)
- Staff page: list of already decided tickets, with who decided and why (Sharani, #7)
- Admin page: login for admin only; shows the active rules and the current return window (Sharani, #8)
- Admin page: change the return window (1 to 90 days) with a confirmation step; every change creates a new rule version, with a version history and a compare view (Sharani, #8)
- 30 new scenarios (21-50): 8 normal, 5 disputed, 6 out-of-policy, 4 duplicate, 7 unauthorized; real Olist orders, day counts checked against the simulation date (Sharani, #9)
- Scenario 33: a disputed return 20 days after delivery is now rejected under R4 (not a ticket); added a note on disputes to docs/rules_v1.md and removed the xfail mark in the scenario test (Sharani, #9)
- Reviewed, tested and merged PRs #11 to #23; all 98 tests pass (Farzaneh)
- Created the v1.0 issues #18 to #22 (Farzaneh)
- Released v0.2 (Farzaneh)

**Next (v1.0, by 4 Jan)**
- Account onboarding: sign-up for new customers (Sharani, #19)
- Usability review with 3 people (Sharani, #10)
- Test five full journeys after integration (Lokesh, #21)
- One login for all three pages (Farzaneh, #18)
- Run the comparison on all 50 scenarios (Farzaneh, #20)
- README and architecture diagram (Farzaneh, #3)
- Demo script and presentation practice (All, #22)

## Week 6 (29 Dec 2026 – 4 Jan 2027)

**Done**
- Journey 1 of 5 for #21 (accepted return, R3): end-to-end test with before/after state checks, result recorded in evaluation/journeys.md (Lokesh, #21, 29 Dec)
- Journey 2 of 5 for #21 (rejected return, R4): preview and confirmed request both reject naming the 14-day window and 20-day age; order stays delivered, no change row or ticket; result recorded in evaluation/journeys.md (Lokesh, #21, 30 Dec)
- Journey 3 of 5 for #21 (ticket escalation, R5): grey-area return opens a staff ticket with no state change; staff1 approval carries out the return (order return_requested, change row + audit); result recorded in evaluation/journeys.md (Lokesh, #21, 31 Dec)
- Ran the menu vs Gemini comparison on all 50 scenarios: Failures listed in evaluation/results.md (Farzaneh, #20)
- One login for all three pages: one app (streamlit run app/main.py), each role sees only its own page (Farzaneh, #18)
- Reviewed, tested and merged PR #24; all 101 tests pass (Farzaneh)
