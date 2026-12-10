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
- Built the backend: rules engine for R1–R10, SQLite database, ownership checks, confirm-before-change, duplicate protection,   tickets, staff undo and change history (Lokesh)
- Wrote the Olist loader and a small demo database built from the scenario orders (Lokesh)
- Wrote 47 automated tests with pytest, including all 20 scenarios; all pass (Lokesh)
- Reorganised the repository into folders: app, src/assistant, src/backend, scripts, tests, experiments (Farzaneh)
- Built the customer chat page in Streamlit (Farzaneh)
- Connected the chat page to the backend: track, cancel and return checks, and opening tickets (Farzaneh)

**Next (to finish v0.1, by 11 Dec)**
- Farzaneh: menu-based baseline, and the v0.1 release tag
- Sharani: remove the two note lines in docs/proposal.md