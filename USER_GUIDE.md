# SmartSchedule AI: user guide (version 3)

## 1. The week
Mon-Fri, 6 periods a day, lunch after period 3 (8.40-11.10, lunch 11.10-12.00, 12.00-2.30). Saturday is not scheduled; its
note is printed in the PDF. Change this on Generate > Week structure.

## 2. How your Excel maps to the system
| In the Excel | In the system |
|---|---|
| OB, DL, DT&PI (own teacher per section) | Teaching assignments (one row per section) |
| PROJECT WORK, COUNSELLING | Teaching assignments with no teacher |
| HCI/SPM, IOT/CSF, NLP/BDA, GPS/Industry 4.0 | Electives (Open Elective-1..4) + Elective classes |
| Class Teacher | Sections > Class teacher |
| Room 201 / 202 / 203 / 214 | Classroom on the Generate page |
| Heading, timings, Saturday line | Generate > Edit heading and timings |

## 3. Electives in detail
Open Elective-1 (4 h/week) is attended by CSE-01..04 together. It has three classes:
* HCI: Dr.N.Sharmili, sections 01,02,03,04 (one class for everyone)
* SPM: Mrs.D.Sarvani, sections 01,02
* SPM: Mrs.D.Indu, sections 03,04
The solver finds periods when all four sections are free, all three teachers are free and three rooms are free, and puts the
three classes in different rooms at that time. A section's timetable shows only its own classes. Leave "Students" empty unless
you want a minimum room size.

## 4. Generating
Generate > choose all sections, a year, or selected sections > choose classrooms (or Auto) > Generate.
* A teacher is never in two places at once. This holds across all years: when you generate one year, every other year's
  classes are treated as busy.
* A section's theory classes all happen in one classroom for the week. Auto picks one free room per section.
* A subject repeats on the same day only when needed (it is allowed, as in your Excel, but avoided where possible).
* Labs: set "Lab session length" on the subject (for example 3). One lab session = 3 periods in a row, on one day, before or
  after lunch (never across it), in a lab room that hosts one class at a time. Add lab rooms under Rooms and labs (type Lab).
* Teachers' weekly limits and unavailable periods are respected.
* Result messages say exactly what is wrong when a timetable is impossible (for example a teacher over the weekly limit).

## 5. Editing
Timetables > click a class: Move (day/period/room), Swap with another class, Change teacher, Remove. Everything is checked for
clashes first. An elective period moves as a whole. Lab sessions move as a whole.

## 6. PDFs
Timetables > Export PDF (selected section, teacher or room) or PDF of all sections (one page per section).

## 7. Your data
Stored in backend/data/smartschedule.db and kept between runs. Backup & restore (Academic data) saves or loads everything as one
file. Earlier versions created the database file in whichever folder the server was started from, so starting from a different
folder looked like "lost data". That is fixed.

## 8. Things to check once
* Section sizes were set to 60, 60, 60 and 65 (matching the room seats). Correct them under Sections if different.
* Teacher names follow your screenshots; names missing there (for example Mrs.V S Swathi Priya) follow the Excel.
* The Excel shows CSELAB rooms in two places; they are not modelled. Add lab rooms and lab subjects if you need them.
