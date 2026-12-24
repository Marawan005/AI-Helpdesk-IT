"""Seeded generator for the fictional Northbridge University data.

Run: python data/generate.py   (writes data/seed/catalog.json and students.json)
"""
import json
import pathlib
import random

SEED = 2027
OUT = pathlib.Path(__file__).resolve().parent / "seed"

# code | title | credits | prerequisites ("," = AND, "/" = OR) | co-requisites | tags
COURSES = """
ENG101|Academic Writing|3|||writing,general
ENG102|Technical Communication|3|ENG101||writing,general
ETH201|Ethics in Computing|3|||ethics,general
HUM101|World Cultures|3|||humanities,general
ECO101|Principles of Economics|3|||economics,general
PSY101|Introduction to Psychology|3|||psychology,general
COM201|Public Speaking|3|ENG101||communication,general
PHY101|Physics I|3|MATH101/MATH111|PHY101L|science
PHY101L|Physics I Laboratory|1||PHY101|science,lab
MATH101|College Algebra|3|||math
MATH111|Precalculus|3|||math
MATH201|Calculus I|4|MATH101/MATH111||math
MATH202|Calculus II|4|MATH201||math
MATH205|Discrete Mathematics|3|MATH101/MATH111||math,theory
MATH210|Linear Algebra|3|MATH201||math,ai
MATH310|Numerical Methods|3|MATH202,MATH210||math
STAT201|Probability and Statistics|3|MATH201||statistics,data
STAT301|Statistical Modelling|3|STAT201||statistics,data
STAT302|Experimental Design|3|STAT201||statistics,research
CS101|Programming I|4|||programming
CS102|Programming II|4|CS101||programming
CS201|Data Structures|4|CS102||programming,theory
CS202|Computer Organisation|3|CS102||systems,hardware
CS210|Web Development|3|CS102||web
CS230|Databases|3|CS102||databases,data
CS301|Algorithms|3|CS201,MATH205||theory,algorithms
CS302|Operating Systems|3|CS201,CS202||systems
CS310|Software Engineering|3|CS201||software
CS315|Computer Networks|3|CS202||networks,systems
CS320|Artificial Intelligence|3|CS201,STAT201|CS320L|ai
CS320L|Artificial Intelligence Laboratory|1||CS320|ai,lab
CS330|Advanced Databases|3|CS230,CS201||databases
CS340|Cybersecurity Fundamentals|3|CS315||security
CS350|Human-Computer Interaction|3|CS210||design,web
CS360|Programming Languages|3|CS201||theory,programming
CS420|Machine Learning|3|CS320/DS301,MATH210||ai,machine-learning,data
CS421|Deep Learning|3|CS420||ai,machine-learning
CS430|Distributed Systems|3|CS302,CS315||systems
CS440|Network Security|3|CS340||security,networks
CS450|Mobile Development|3|CS210,CS201||web,mobile
CS460|Compilers|3|CS301,CS360||theory,systems
CS490|Computer Science Capstone|3|CS310||capstone
DS101|Introduction to Data Science|3|||data
DS201|Data Wrangling|3|DS101,CS102||data,programming
DS210|Data Visualisation|3|DS101||data,design
DS301|Applied Machine Learning|3|DS201,STAT201||ai,machine-learning,data
DS310|Big Data Systems|3|DS201,CS230||data,databases,systems
DS320|Time Series Analysis|3|STAT301||statistics,data
DS401|Data Ethics and Governance|3|DS101||ethics,data
DS490|Data Science Capstone|3|DS301||capstone
BUS101|Introduction to Business|3|||business
BUS201|Financial Accounting|3|BUS101||business,finance
BUS210|Marketing|3|BUS101||business,marketing
IS201|Information Systems|3|BUS101||information-systems
IS301|Systems Analysis and Design|3|IS201||information-systems,design
IS310|Enterprise Systems|3|IS201,CS230||information-systems
IS320|IT Project Management|3|IS201||information-systems,management
IS401|Business Intelligence|3|IS301,STAT201||information-systems,data
IS490|Information Systems Capstone|3|IS301||capstone
""".strip().splitlines()

CAPSTONES = {"CS490", "DS490", "IS490"}

PROGRAMS = {
    "CS": {"name": "BSc Computer Science", "required": [
        "ENG101", "MATH111", "CS101", "CS102", "MATH205", "MATH201", "CS201", "CS202", "CS230", "STAT201",
        "MATH210", "CS301", "CS302", "CS310", "CS315", "ENG102", "ETH201", "CS320", "CS320L", "CS490"]},
    "DS": {"name": "BSc Data Science", "required": [
        "ENG101", "MATH111", "DS101", "CS101", "CS102", "MATH201", "STAT201", "MATH210", "DS201", "DS210",
        "CS230", "STAT301", "DS301", "DS310", "ENG102", "DS401", "DS490"]},
    "BIS": {"name": "BSc Business Information Systems", "required": [
        "ENG101", "MATH101", "BUS101", "CS101", "BUS201", "IS201", "CS102", "CS230", "BUS210", "MATH201",
        "STAT201", "IS301", "IS310", "IS320", "ENG102", "IS401", "IS490"]},
}

SLOTS = [("08:30", "09:45"), ("10:00", "11:15"), ("11:30", "12:45"), ("13:00", "14:15"),
         ("14:30", "15:45"), ("16:00", "17:15"), ("18:00", "19:15")]
PATTERNS = [["Mon", "Wed"], ["Tue", "Thu"], ["Mon", "Wed"], ["Tue", "Thu"], ["Fri"]]
TWO_SECTIONS = {"ENG101", "MATH101", "MATH201", "MATH205", "CS101", "CS102", "CS201", "CS230", "CS301",
                "CS302", "STAT201", "CS320", "CS320L", "DS101", "DS201", "BUS101", "IS201", "CS210",
                "ENG102", "ETH201", "PHY101", "PHY101L", "CS310", "MATH210", "HUM101", "PSY101", "CS315",
                "COM201", "MATH111", "ECO101", "CS420"}
INSTRUCTORS = ["Dr. Adler", "Dr. Basu", "Dr. Cardoso", "Dr. Dlamini", "Dr. Eriksen", "Dr. Farouk",
               "Dr. Grant", "Dr. Haddad", "Dr. Ito", "Dr. Jensen", "Dr. Kovacs", "Dr. Lund"]
# Fixed meeting times so that the key demo scenarios are stable.
FIXED = {"MATH201-01": (["Mon", "Wed"], 1), "CS301-01": (["Mon", "Wed"], 1), "CS301-02": (["Tue", "Thu"], 3),
         "CS230-01": (["Tue", "Thu"], 1), "CS320-01": (["Mon", "Wed"], 3), "CS320L-01": (["Fri"], 1),
         "PHY101-01": (["Tue", "Thu"], 2), "PHY101L-01": (["Fri"], 3)}
FULL_SECTIONS = {"CS230-01", "CS310-01", "DS201-01", "ENG102-02"}

FIRST = ["Alex", "Sam", "Noor", "Lee", "Mira", "Omar", "Ines", "Kai", "Lina", "Tariq", "Jo", "Rafa",
         "Zara", "Yuki", "Dana", "Femi", "Hana", "Ivo", "Priya", "Luca"]
LAST = ["Arden", "Bright", "Calder", "Dunmore", "Ellery", "Fairholm", "Glenn", "Hollis", "Ivers",
        "Juniper", "Kestrel", "Larkin", "Marlow", "Nyland", "Orwell", "Pryce"]

# id: (program, number of required courses completed, standing, holds, note)
STUDENTS = {
    "S001": ("CS", 10, "good", [], "typical second-year student"),
    "S002": ("CS", 6, "good", [], "has not passed Data Structures"),
    "S003": ("CS", 12, "probation", [], "probation: 12-credit limit"),
    "S004": ("CS", 9, "good", ["financial"], "financial hold"),
    "S005": ("CS", 18, "good", [], "near graduation"),
    "S006": ("CS", 0, "good", [], "new student"),
    "S007": ("CS", 13, "good", [], "third year"),
    "S008": ("DS", 8, "good", [], "data science second year"),
    "S009": ("DS", 12, "good", ["advising"], "advising hold"),
    "S010": ("DS", 15, "good", [], "data science final year"),
    "S011": ("BIS", 6, "good", [], "business systems second year"),
    "S012": ("BIS", 11, "good", [], "business systems third year"),
    "S013": ("CS", 7, "good", [], "evening preference"),
    "S014": ("CS", 11, "good", [], "interested in AI"),
    "S015": ("DS", 5, "probation", [], "probation data science"),
    "S016": ("CS", 16, "good", [], "heavy load"),
    "S017": ("BIS", 14, "good", [], "business systems final year"),
    "S018": ("CS", 4, "good", [], "first year"),
    "S019": ("CS", 10, "good", [], "second year"),
    "S020": ("CS", 6, "good", [], "second year"),
    "S021": ("CS", 12, "probation", [], "probation"),
    "S022": ("DS", 9, "good", ["financial"], "financial hold"),
    "S023": ("CS", 18, "good", [], "near graduation"),
    "S024": ("DS", 0, "good", [], "new student"),
    "S025": ("CS", 13, "good", [], "third year"),
    "S026": ("BIS", 9, "good", ["advising"], "advising hold"),
    "S027": ("DS", 12, "good", [], "third year"),
    "S028": ("CS", 8, "good", [], "second year"),
    "S029": ("BIS", 5, "good", [], "first year"),
    "S030": ("CS", 15, "good", [], "final year"),
}


def parse_course(line):
    code, title, credits, prereqs, coreqs, tags = line.split("|")
    level = int("".join(c for c in code if c.isdigit())[0]) * 100
    return {"code": code, "title": title, "credits": int(credits), "level": level,
            "prerequisites": [group.split("/") for group in prereqs.split(",") if group],
            "corequisites": [c for c in coreqs.split(",") if c], "tags": tags.split(","),
            "min_credits": 90 if code in CAPSTONES else 0,
            "description": f"{title}: a {level}-level course covering {', '.join(tags.split(','))}."}


def build_sections(courses, rng):
    sections = []
    for course in courses:
        for number in range(1, 3 if course["code"] in TWO_SECTIONS else 2):
            section_id = f"{course['code']}-{number:02d}"
            days, slot = rng.choice(PATTERNS), rng.randrange(len(SLOTS))
            if section_id in FIXED:
                days, slot = FIXED[section_id]
            capacity = rng.choice([25, 30, 35, 40])
            enrolled = capacity if section_id in FULL_SECTIONS else rng.randrange(8, capacity - 3)
            sections.append({"id": section_id, "course_code": course["code"], "days": days,
                             "start": SLOTS[slot][0], "end": SLOTS[slot][1], "capacity": capacity,
                             "enrolled": enrolled, "instructor": rng.choice(INSTRUCTORS),
                             "room": f"B{rng.randrange(101, 320)}"})
    return sections


def build_students(catalog, sections, rng):
    by_code = {c["code"]: c for c in catalog}
    students = []
    for index, (sid, (program, done, standing, holds, note)) in enumerate(STUDENTS.items()):
        required = PROGRAMS[program]["required"]
        completed = []
        for code in required[:done]:
            grade = rng.choice(["A", "A", "B", "B", "B", "C"])
            completed.append({"course": code, "grade": grade})
        if sid == "S002" and completed:
            completed = [c for c in completed if c["course"] != "CS201"]
        if standing == "probation" and len(completed) > 3:
            completed[-2]["grade"] = "D"
        credits = sum(by_code[c["course"]]["credits"] for c in completed)
        if done >= 15:  # elective and transfer credit for senior students
            credits += 30
            transfer = 30
        else:
            transfer = 0
        passed = {c["course"] for c in completed if c["grade"] in "ABC"}
        current, taken_slots, load = [], [], 0
        for code in required[done:] + ["HUM101", "PSY101", "ECO101"]:
            course = by_code[code]
            ready = all(any(option in passed for option in group) for group in course["prerequisites"])
            if not ready or course["corequisites"] or course["min_credits"] or done == 0:
                continue
            for section in (s for s in sections if s["course_code"] == code and s["id"] not in FULL_SECTIONS):
                clash = any(set(section["days"]) & set(d) and section["start"] < e and s < section["end"]
                            for d, s, e in taken_slots)
                cap = 12 if standing == "probation" else 15
                if not clash and load + course["credits"] <= cap:
                    current.append(section["id"])
                    taken_slots.append((section["days"], section["start"], section["end"]))
                    load += course["credits"]
                    break
            if load >= 6 + (index % 3) * 3:
                break
        points = {"A": 4, "B": 3, "C": 2, "D": 1, "F": 0}
        gpa = round(sum(points[c["grade"]] for c in completed) / len(completed), 2) if completed else 0.0
        students.append({"id": sid, "name": f"{FIRST[index % len(FIRST)]} {LAST[index % len(LAST)]}",
                         "program": program, "standing": standing, "holds": holds, "gpa": gpa,
                         "transfer_credits": transfer, "completed": completed, "enrolled": current,
                         "pin": f"{rng.randrange(0, 10000):04d}", "note": note})
    return students


def generate():
    rng = random.Random(SEED)
    courses = [parse_course(line) for line in COURSES]
    sections = build_sections(courses, rng)
    students = build_students(courses, sections, rng)
    return {"programs": PROGRAMS, "courses": courses, "sections": sections}, students


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    catalog, students = generate()
    for name, data in (("catalog.json", catalog), ("students.json", students)):
        (OUT / name).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(catalog['courses'])} courses, {len(catalog['sections'])} sections, {len(students)} students")


if __name__ == "__main__":
    main()
