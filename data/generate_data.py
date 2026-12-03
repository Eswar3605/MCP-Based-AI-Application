"""Programmatic synthetic dataset for the campus database (data/campus.db).

Design
------
* **No external datasets.** Every record is generated in Python.
* **Deterministic.** A fixed seed (config.DATA_SEED) means every machine builds
  exactly the same database, so evaluation ground truth stays valid.
* **Anchor records + generated filler.** Eight hand-written "anchor" students
  carry the facts used by specific test cases (e.g. Rahul Verma's low MA301
  attendance). Seventy-two further students are generated randomly to give the
  queries realistic volume (counts, aggregations, joins).
* **Supports failure scenarios.** There is deliberately no GPA, phone number or
  dean information, so "unanswerable" test cases have a correct answer of
  "not available". Student emails exist so that PII masking can be tested.

Run directly:  python -m data.generate_data
"""
from __future__ import annotations

import random
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_SEED, DB_PATH  # noqa: E402

CURRENT_TERM = "Fall 2026"
PREVIOUS_TERM = "Spring 2026"

SCHEMA = """
DROP VIEW  IF EXISTS attendance_summary;
DROP TABLE IF EXISTS attendance;
DROP TABLE IF EXISTS enrollments;
DROP TABLE IF EXISTS assignments;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS students;

CREATE TABLE students (
    student_id   INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    department   TEXT NOT NULL,
    year         INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    email        TEXT NOT NULL            -- PII: masked by the MCP server
);

CREATE TABLE courses (
    course_code  TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    instructor   TEXT NOT NULL,
    department   TEXT NOT NULL,
    credits      INTEGER NOT NULL,
    room         TEXT NOT NULL,
    schedule     TEXT NOT NULL
);

CREATE TABLE enrollments (
    student_id   INTEGER NOT NULL REFERENCES students(student_id),
    course_code  TEXT    NOT NULL REFERENCES courses(course_code),
    term         TEXT    NOT NULL,        -- 'Fall 2026' = current, 'Spring 2026' = completed
    grade        TEXT,                    -- NULL while the course is in progress
    PRIMARY KEY (student_id, course_code)
);

CREATE TABLE assignments (
    assignment_id INTEGER PRIMARY KEY,
    course_code   TEXT NOT NULL REFERENCES courses(course_code),
    title         TEXT NOT NULL,
    due_date      TEXT NOT NULL,          -- ISO date YYYY-MM-DD
    weight_pct    INTEGER NOT NULL
);

CREATE TABLE attendance (                 -- current-term courses only
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    course_code     TEXT    NOT NULL REFERENCES courses(course_code),
    classes_held    INTEGER NOT NULL,
    classes_attended INTEGER NOT NULL,
    PRIMARY KEY (student_id, course_code)
);

CREATE VIEW attendance_summary AS
SELECT a.student_id, s.name, a.course_code, a.classes_held, a.classes_attended,
       ROUND(100.0 * a.classes_attended / a.classes_held, 1) AS attendance_pct
FROM attendance a JOIN students s USING (student_id);
"""

COURSES = [
    ("CS501", "Large Language Models", "Dr. Kavitha Rao", "Computer Science", 4, "B-204", "Mon/Wed 10:00-11:30"),
    ("CS502", "Machine Learning", "Dr. Suresh Pillai", "Computer Science", 4, "B-110", "Tue/Thu 09:00-10:30"),
    ("CS510", "Database Systems", "Dr. Anand Joshi", "Computer Science", 3, "A-301", "Mon/Wed 14:00-15:15"),
    ("CS520", "Computer Networks", "Dr. Fathima Begum", "Computer Science", 3, "A-205", "Tue/Thu 11:00-12:15"),
    ("CS530", "Software Engineering", "Dr. Naveen Kumar", "Computer Science", 3, "B-012", "Fri 09:00-11:30"),
    ("DS420", "Data Visualization", "Dr. Lakshmi Iyer", "Data Science", 3, "C-015", "Fri 14:00-16:30"),
    ("DS430", "Natural Language Processing", "Dr. Deepa Krishnan", "Data Science", 4, "C-110", "Mon/Wed 16:00-17:30"),
    ("EE410", "Embedded Systems", "Dr. Prakash Rao", "Electrical Eng.", 3, "E-101", "Tue/Thu 14:30-15:45"),
    ("MA301", "Probability & Statistics", "Dr. Ramesh Gupta", "Mathematics", 3, "A-102", "Tue/Thu 13:00-14:15"),
    ("MA320", "Linear Algebra", "Dr. Sunita Menon", "Mathematics", 3, "A-104", "Mon/Wed 09:00-09:50"),
]

# Classes held so far this term, per course (used for attendance).
CLASSES_HELD = {"CS501": 30, "CS502": 30, "CS510": 34, "CS520": 28, "CS530": 14,
                "DS420": 14, "DS430": 30, "EE410": 28, "MA301": 36, "MA320": 32}

ASSIGNMENTS = [
    (1, "CS501", "Prompt engineering lab", "2026-11-20", 10),
    (2, "CS501", "RAG mini-project", "2026-12-04", 20),
    (3, "CS501", "Final project: LLM-powered system", "2026-12-15", 40),
    (4, "CS502", "Gradient descent homework", "2026-11-18", 10),
    (5, "CS502", "Kaggle-style competition report", "2026-12-10", 30),
    (6, "CS510", "SQL query optimisation", "2026-11-25", 15),
    (7, "CS510", "Transaction isolation essay", "2026-12-08", 15),
    (8, "DS420", "Dashboard design critique", "2026-11-22", 20),
    (9, "MA301", "Bayes theorem problem set", "2026-11-19", 10),
    (10, "MA301", "Midterm 2", "2026-12-02", 30),
    (11, "CS520", "Socket programming lab", "2026-11-27", 15),
    (12, "CS520", "Network simulation report", "2026-12-11", 25),
    (13, "CS530", "Requirements specification", "2026-11-21", 20),
    (14, "CS530", "Team sprint review", "2026-12-09", 30),
    (15, "DS430", "Sentiment classifier", "2026-11-26", 20),
    (16, "DS430", "Transformer fine-tuning project", "2026-12-14", 35),
    (17, "EE410", "Microcontroller lab", "2026-11-24", 15),
    (18, "EE410", "IoT prototype demo", "2026-12-12", 35),
    (19, "MA320", "Eigenvalues problem set", "2026-11-23", 10),
    (20, "MA320", "Final exam", "2026-12-17", 50),
]

# ---- Anchor students: facts referenced by evaluation test cases ----------
ANCHOR_STUDENTS = [
    (1, "Asha Rao", "Computer Science", 3),
    (2, "Vikram Iyer", "Computer Science", 4),
    (3, "Meera Nair", "Data Science", 2),
    (4, "Rahul Verma", "Electrical Eng.", 3),
    (5, "Sneha Kulkarni", "Data Science", 4),
    (6, "Arjun Menon", "Computer Science", 1),
    (7, "Priya Shah", "Mathematics", 2),
    (8, "Karthik Reddy", "Computer Science", 4),
]
# (student_id, course_code, term, grade)
ANCHOR_ENROLLMENTS = [
    (1, "CS501", CURRENT_TERM, None), (1, "CS502", PREVIOUS_TERM, "A"), (1, "CS510", PREVIOUS_TERM, "B+"),
    (2, "CS501", CURRENT_TERM, None), (2, "CS510", PREVIOUS_TERM, "A"), (2, "MA301", PREVIOUS_TERM, "A-"),
    (3, "CS502", CURRENT_TERM, None), (3, "DS420", PREVIOUS_TERM, "A"), (3, "MA301", PREVIOUS_TERM, "B"),
    (4, "CS502", PREVIOUS_TERM, "B"), (4, "MA301", CURRENT_TERM, None), (4, "EE410", CURRENT_TERM, None),
    (5, "CS501", CURRENT_TERM, None), (5, "DS420", PREVIOUS_TERM, "A-"), (5, "DS430", CURRENT_TERM, None),
    (6, "CS510", CURRENT_TERM, None), (6, "MA301", CURRENT_TERM, None),
    (7, "MA301", PREVIOUS_TERM, "A"), (7, "MA320", CURRENT_TERM, None),
    (8, "CS501", CURRENT_TERM, None), (8, "CS502", PREVIOUS_TERM, "B+"), (8, "CS510", PREVIOUS_TERM, "A-"),
]
# (student_id, course_code, classes_attended) for anchor current-term courses
ANCHOR_ATTENDANCE = {
    (1, "CS501"): 28, (2, "CS501"): 29,
    (3, "CS502"): 27,               # 90.0 %
    (4, "MA301"): 24,               # 66.7 %  -> below 75 %: detained (test m_02)
    (4, "EE410"): 25,
    (5, "CS501"): 26, (5, "DS430"): 29,
    (6, "CS510"): 23,               # 67.6 %  -> below 75 % (test m_06)
    (6, "MA301"): 30,
    (7, "MA320"): 31, (8, "CS501"): 30,
}

FIRST_NAMES = [
    "Aditya", "Divya", "Rohan", "Kavya", "Siddharth", "Ananya", "Harish", "Nandini", "Varun",
    "Pooja", "Manoj", "Lakshmi", "Ganesh", "Swathi", "Pranav", "Ishita", "Suresh", "Deepika",
    "Naveen", "Ritika", "Akash", "Bhavana", "Kiran", "Revathi", "Tarun", "Shreya", "Vinay",
    "Anjali", "Gokul", "Keerthana", "Abhishek", "Madhuri", "Sanjay", "Harini", "Yash", "Aparna",
]
LAST_NAMES = [
    "Sharma", "Krishnan", "Patel", "Subramanian", "Das", "Joshi", "Bhat", "Chatterjee", "Pillai",
    "Naidu", "Gupta", "Hegde", "Mishra", "Banerjee", "Shetty", "Rajan", "Desai", "Prasad",
    "Kapoor", "Mehta", "Srinivasan", "Ghosh", "Agarwal", "Kamath",
]
DEPARTMENTS = ["Computer Science", "Data Science", "Electrical Eng.", "Mathematics"]
DEPT_WEIGHTS = [0.40, 0.25, 0.20, 0.15]
DEPT_COURSES = {
    "Computer Science": ["CS501", "CS502", "CS510", "CS520", "CS530", "MA301"],
    "Data Science": ["CS501", "CS502", "DS420", "DS430", "MA301", "MA320"],
    "Electrical Eng.": ["EE410", "CS520", "CS502", "MA301", "MA320"],
    "Mathematics": ["MA301", "MA320", "DS420", "CS502"],
}
GRADES = ["A", "A-", "B+", "B", "B-", "C+", "C"]
GRADE_WEIGHTS = [0.18, 0.17, 0.20, 0.18, 0.12, 0.09, 0.06]
N_GENERATED_STUDENTS = 72


def _email(name: str) -> str:
    first, last = name.lower().split(" ", 1)
    return f"{first}.{last.replace(' ', '')}@example.edu"


def generate_records(seed: int = DATA_SEED) -> dict[str, list[tuple]]:
    """Return every table's rows. Pure function of the seed."""
    rng = random.Random(seed)

    students = [(sid, n, d, y, _email(n)) for sid, n, d, y in ANCHOR_STUDENTS]
    used = {s[1] for s in students}
    sid = len(students)
    while len(students) < len(ANCHOR_STUDENTS) + N_GENERATED_STUDENTS:
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        if name in used:
            continue
        used.add(name)
        sid += 1
        dept = rng.choices(DEPARTMENTS, DEPT_WEIGHTS)[0]
        students.append((sid, name, dept, rng.randint(1, 4), _email(name)))

    enrollments = list(ANCHOR_ENROLLMENTS)
    attendance = []
    for (s, c), attended in ANCHOR_ATTENDANCE.items():
        attendance.append((s, c, CLASSES_HELD[c], attended))

    for s_id, _name, dept, year, _email_ in students[len(ANCHOR_STUDENTS):]:
        pool = DEPT_COURSES[dept][:]
        rng.shuffle(pool)
        n_courses = rng.randint(3, 4)
        for i, course in enumerate(pool[:n_courses]):
            current = i < 2 or (year == 1)  # first-years have only current courses
            if current:
                enrollments.append((s_id, course, CURRENT_TERM, None))
                held = CLASSES_HELD[course]
                # Most students attend well; ~12 % fall below the 75 % threshold.
                pct = rng.uniform(0.55, 0.74) if rng.random() < 0.12 else rng.uniform(0.76, 1.0)
                attendance.append((s_id, course, held, round(held * pct)))
            else:
                grade = rng.choices(GRADES, GRADE_WEIGHTS)[0]
                enrollments.append((s_id, course, PREVIOUS_TERM, grade))

    return {
        "students": students,
        "courses": COURSES,
        "enrollments": enrollments,
        "assignments": ASSIGNMENTS,
        "attendance": attendance,
    }


def build_database(db_path: Path = DB_PATH, seed: int = DATA_SEED) -> dict[str, int]:
    """(Re)create the SQLite database and return row counts per table."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    rec = generate_records(seed)
    con = sqlite3.connect(db_path)
    try:
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO students VALUES (?,?,?,?,?)", rec["students"])
        con.executemany("INSERT INTO courses VALUES (?,?,?,?,?,?,?)", rec["courses"])
        con.executemany("INSERT INTO enrollments VALUES (?,?,?,?)", rec["enrollments"])
        con.executemany("INSERT INTO assignments VALUES (?,?,?,?,?)", rec["assignments"])
        con.executemany("INSERT INTO attendance VALUES (?,?,?,?)", rec["attendance"])
        con.commit()
    finally:
        con.close()
    return {k: len(v) for k, v in rec.items()}


if __name__ == "__main__":
    counts = build_database()
    print(f"Created {DB_PATH}")
    for table, n in counts.items():
        print(f"  {table:<12} {n:>4} rows")
