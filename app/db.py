"""SQLite storage. Every student-scoped query takes the student id from the server session."""
import json
import pathlib
import sqlite3
import threading
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses(code TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sections(id TEXT PRIMARY KEY, course_code TEXT NOT NULL, data TEXT NOT NULL,
  capacity INTEGER NOT NULL, enrolled INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS programs(code TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS enrollments(student_id TEXT NOT NULL, section_id TEXT NOT NULL,
  status TEXT NOT NULL, PRIMARY KEY(student_id, section_id));
CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, student_id TEXT NOT NULL, action TEXT NOT NULL,
  section_ids TEXT NOT NULL, token TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL,
  expires_at REAL NOT NULL, checks TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS preferences(student_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
  expires_at TEXT NOT NULL, PRIMARY KEY(student_id, key));
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, student_id TEXT NOT NULL, data TEXT NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS auth(token TEXT PRIMARY KEY, subject TEXT NOT NULL, role TEXT NOT NULL,
  expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, student_id TEXT NOT NULL, category TEXT NOT NULL,
  data TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS blackboard(seq INTEGER PRIMARY KEY AUTOINCREMENT, turn_id TEXT NOT NULL,
  agent TEXT NOT NULL, kind TEXT NOT NULL, content TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT NOT NULL,
  action TEXT NOT NULL, detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
"""


class Store:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    def execute(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    @contextmanager
    def transaction(self):
        """All-or-nothing writes; used by the approval commit."""
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")

    # --- seed -----------------------------------------------------------------
    def seed(self, seed_dir: str) -> None:
        """Load the synthetic data once. Existing data is left unchanged."""
        if self.execute("SELECT 1 FROM students LIMIT 1"):
            return
        root = pathlib.Path(seed_dir)
        catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        students = json.loads((root / "students.json").read_text(encoding="utf-8"))
        with self.transaction():
            for code, program in catalog["programs"].items():
                self.conn.execute("INSERT INTO programs VALUES(?,?)", (code, json.dumps(program)))
            for course in catalog["courses"]:
                self.conn.execute("INSERT INTO courses VALUES(?,?)", (course["code"], json.dumps(course)))
            for s in catalog["sections"]:
                self.conn.execute("INSERT INTO sections VALUES(?,?,?,?,?)",
                                  (s["id"], s["course_code"], json.dumps(s), s["capacity"], s["enrolled"]))
            for student in students:
                record = {k: v for k, v in student.items() if k != "enrolled"}
                self.conn.execute("INSERT INTO students VALUES(?,?)", (student["id"], json.dumps(record)))
                for section_id in student["enrolled"]:
                    self.conn.execute("INSERT INTO enrollments VALUES(?,?,'registered')",
                                      (student["id"], section_id))

    def reset(self, seed_dir: str) -> None:
        """Return to the seeded state (used between evaluation runs)."""
        with self.transaction():
            for table in ("courses", "sections", "programs", "students", "enrollments", "proposals",
                          "preferences", "sessions", "auth", "cases", "blackboard", "audit"):
                self.conn.execute(f"DELETE FROM {table}")
        self.seed(seed_dir)

    # --- catalog --------------------------------------------------------------
    def catalog(self) -> dict:
        """Courses, sections (with live seat counts) and programs, keyed by id."""
        courses = {r["code"]: json.loads(r["data"]) for r in self.execute("SELECT * FROM courses")}
        sections = {r["id"]: {**json.loads(r["data"]), "capacity": r["capacity"], "enrolled": r["enrolled"]}
                    for r in self.execute("SELECT * FROM sections ORDER BY id")}
        programs = {r["code"]: json.loads(r["data"]) for r in self.execute("SELECT * FROM programs")}
        return {"courses": courses, "sections": sections, "programs": programs}

    # --- students -------------------------------------------------------------
    def student(self, student_id: str) -> dict | None:
        rows = self.execute("SELECT data FROM students WHERE id=?", (student_id,))
        if not rows:
            return None
        record = json.loads(rows[0]["data"])
        enrolled = self.execute("SELECT section_id, status FROM enrollments WHERE student_id=? "
                                "ORDER BY section_id", (student_id,))
        record["enrolled"] = [r["section_id"] for r in enrolled if r["status"] == "registered"]
        record["waitlisted"] = [r["section_id"] for r in enrolled if r["status"] == "waitlisted"]
        return record

    def update_student(self, student_id: str, **changes) -> None:
        """Used by evaluation setup to create a specific starting state."""
        record = self.student(student_id)
        enrolled = changes.pop("enrolled", None)
        record.update(changes)
        record.pop("enrolled", None)
        record.pop("waitlisted", None)
        self.execute("UPDATE students SET data=? WHERE id=?", (json.dumps(record), student_id))
        if enrolled is not None:
            self.execute("DELETE FROM enrollments WHERE student_id=?", (student_id,))
            for section_id in enrolled:
                self.execute("INSERT INTO enrollments VALUES(?,?,'registered')", (student_id, section_id))

    def fingerprint(self) -> str:
        """Enrollment state, to prove that nothing changed without approval."""
        rows = self.execute("SELECT student_id, section_id, status FROM enrollments "
                            "ORDER BY student_id, section_id")
        return json.dumps([tuple(r) for r in rows])
