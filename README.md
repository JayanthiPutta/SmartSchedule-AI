# SmartSchedule AI (version 3)

Conflict-free college timetables using React + FastAPI + SQLite/PostgreSQL + Google OR-Tools (CP-SAT).
Version 3 is built around the IV CSE 2026-27 timetable: electives that run in parallel, activities without teachers,
labs in one continuous block, one classroom per section, and PDFs that look like the college's Excel sheet.

## Run it (Windows PowerShell, one command per line)

Terminal 1 (backend):
```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Terminal 2 (frontend):
```
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 and sign in with **admin / admin123**.

The first start loads the IV CSE data automatically (19 teachers, 4 sections, 13 subjects, 4 electives, 4 classrooms).
Nothing to type in. Open **Generate** and click Generate.

## Where is my data?
In **backend/data/smartschedule.db**, always, no matter which folder you start the server from. It is kept between runs.
Copy that folder, or use Academic data > Backup & restore, to give someone a copy.
Start again from the college data: stop the server, delete smartschedule.db, start the server.
(`python -m app.seed --reset` does the same from the backend folder.)

## Check the solver
`cd backend` then `pytest`. The last test generates the real IV CSE timetable (it can take up to a minute).

## More
USER_GUIDE.md explains every feature in detail. CHANGES.md lists what changed from version 2.
