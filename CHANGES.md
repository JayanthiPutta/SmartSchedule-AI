# Version 3: what changed from version 2

Replace the whole project folder (or at least backend/ and frontend/src/). Your old data is NOT used: version 3 stores
data in backend/data/smartschedule.db and starts from the college data in backend/app/college_data.json.

## Why generation failed before
* The three "Professional Electives" (DL, OB, DT&PI) are not shared periods in your Excel; they are ordinary subjects with a
  different teacher per section. They had been entered as electives.
* The elective subjects were also entered under Teaching assignments, so each section showed 70 periods instead of 30.
* Elective classes were assumed to split students evenly (82 or 123 per class), which fits no 60-seat room.
* Activities without a teacher (Project Work, Counselling) could not be entered.

## New / changed
* Elective model: an elective (e.g. Open Elective-1) is attended by several sections at once. Each "elective class" is a
  subject + teacher + the sections whose students sit in it. HCI for all four sections = one class. SPM split between two
  teachers = two classes (sections 1,2 and sections 3,4). All classes of an elective run together, in separate rooms.
* Section view shows only the classes that cover that section (like "HCI/SPM (Dr.NS, DS)" in the Excel).
* Teacher is optional for compulsory subjects (Project Work, Counselling).
* Labs: set the session length per subject (periods in a row); a lab session is always one block on one day, never across lunch.
* Classrooms: chosen on the Generate page per section, or Auto (one room per section for the whole week). Remembered.
* Generate: all sections / one year / selected sections. A teacher is never double booked, even across years (other years'
  classes are treated as busy). A final safety check refuses to save any timetable with a double booking.
* PDF: laid out like the Excel (heading, class teacher, room, times, LUNCH column, Saturday note, subject-teacher list).
  "PDF of all sections" gives one page per section.
* Email removed from teachers. Class teacher added to sections. Heading, timings and Saturday note are editable (Generate page).
* Data: database path fixed to backend/data/smartschedule.db; first start loads the college data; Backup & restore added.

## Files
backend/app: database.py models.py schemas.py solver.py pdf.py seed.py main.py college_data.json routers/timetable.py
routers/data.py (new) routers/resources.py (unchanged logic)  backend/tests/test_solver.py
frontend/src: pages/Manage.jsx pages/Generate.jsx pages/Timetable.jsx components/TimetableGrid.jsx styles.css
