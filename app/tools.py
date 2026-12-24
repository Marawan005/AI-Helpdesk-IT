"""The tool gateway: typed input, timeouts, retries, structured errors and fault injection.

Every call returns {"ok": True, "data": ...} or {"ok": False, "error": {code, message, retryable}}.
The student id comes from the server context; no tool accepts it as an argument.
"""
import concurrent.futures
import time
from dataclasses import dataclass
from datetime import date
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import approvals, catalog, memory, planner, rules

CATALOG_TOOLS = {"search_courses", "get_course", "list_sections", "search_policy"}


class ToolError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Query(Args):
    query: str = Field(min_length=1, max_length=300, description="Topic, words or question")


class Course(Args):
    course_code: str = Field(min_length=3, max_length=12, description="Course code, e.g. CS301")


class Courses(Args):
    course_codes: list[str] = Field(default=[], max_length=8,
                                    description="Course codes. Leave empty to list every eligible course.")


class Sections(Args):
    section_ids: list[str] = Field(min_length=1, max_length=8, description="Section ids, e.g. CS301-02")


class Plan(Args):
    target_credits: int = Field(ge=1, le=24, description="Total credits wanted, including current ones")
    excluded_days: list[str] = Field(default=[], description="Days to keep free, e.g. Friday")
    interests: list[str] = Field(default=[], description="Topics, e.g. ai, security")
    earliest_start: str | None = Field(default=None, pattern=r"^\d\d:\d\d$", description="e.g. 10:00")
    latest_end: str | None = Field(default=None, pattern=r"^\d\d:\d\d$")


class Proposal(Args):
    action: Literal["register", "drop", "waitlist"]
    section_ids: list[str] = Field(min_length=1, max_length=8,
                                   description="Section ids. Put a course and its co-requisite lab together.")


class Reason(Args):
    reason: str = Field(min_length=3, max_length=500, description="Why a human advisor is needed")


class Preference(Args):
    key: Literal["days", "times", "interests", "load"]
    value: str = Field(min_length=1, max_length=200)


class Nothing(Args):
    pass


class Group(Args):
    group: Literal["discover", "plan", "act", "policy"]


@dataclass
class Context:
    store: object
    student_id: str
    today: date
    autonomy: str = "propose"  # advise | propose | prepare
    catalog_client: object = None  # MCP client; None means call the functions directly
    index: object = None
    category: str = "model_escalation"
    case_id: str | None = None
    case_data: dict | None = None


def _catalog_call(name: str, context: Context, arguments: dict) -> dict:
    if context.catalog_client is not None:
        try:
            return context.catalog_client.call(name, arguments)
        except Exception as exc:
            raise ToolError("MCP_UNAVAILABLE", f"catalog service failed: {exc}"[:200], True) from exc
    if name == "search_policy":
        return catalog.search_policy(context.index, arguments["query"])
    function = getattr(catalog, name)
    return function(context.store, *arguments.values())


def _record(context: Context, args: Nothing) -> dict:
    data, student = context.store.catalog(), context.store.student(context.student_id)
    sections = data["sections"]
    return {"program": data["programs"][student["program"]]["name"], "standing": student["standing"],
            "holds": student["holds"], "gpa": student["gpa"],
            "earned_credits": rules.earned_credits(student, data),
            "passed": sorted(rules.passed(student)),
            "registered": [{"section_id": s, "days": sections[s]["days"], "start": sections[s]["start"]}
                           for s in student["enrolled"]],
            "waitlisted": student["waitlisted"],
            "registered_credits": rules.load(student["enrolled"], data),
            "credit_limit": rules.credit_limit(student),
            "preferences": memory.preferences(context.store, context.student_id, context.today.isoformat())}


def _eligibility(context: Context, args: Courses) -> dict:
    data, student = context.store.catalog(), context.store.student(context.student_id)
    notes = [f"A {h} hold blocks registration." for h in student["holds"]]

    def together(course: dict) -> set[str]:
        """Co-requisites count as taken at the same time only if the student could take them too."""
        return {c for c in course["corequisites"]
                if not rules.eligibility(student, c, data, set(data["courses"][c]["corequisites"]))}

    if args.course_codes:
        out = []
        for raw in args.course_codes:
            code = catalog.course_code(raw)
            course = data["courses"].get(code)
            issues = rules.eligibility(student, code, data, concurrent=together(course) if course else set())
            entry = {"course": code, "eligible": not issues, "reasons": [f"{i.message} [{i.policy}]" for i in issues]}
            if course and course["corequisites"]:
                entry["take_together_with"] = course["corequisites"]
            out.append(entry)
        return {"courses": out, "notes": notes}
    eligible = []
    open_courses = {s["course_code"] for s in data["sections"].values() if s["enrolled"] < s["capacity"]}
    for code, course in data["courses"].items():
        if code in open_courses and not rules.eligibility(student, code, data, together(course)):
            required = code in data["programs"][student["program"]]["required"]
            eligible.append((not required, code, f"{code} {course['title']}" + (" (required)" if required else "")))
    return {"eligible_courses": [e[2] for e in sorted(eligible)], "notes": notes}


def _validate(context: Context, args: Sections) -> dict:
    data, student = context.store.catalog(), context.store.student(context.student_id)
    ids = [catalog.section_id(s) for s in args.section_ids]
    new = [s for s in ids if s not in student["enrolled"]]
    return {"section_ids": ids, **rules.check_register(student, new, data, context.today)}


def _plan(context: Context, args: Plan) -> dict:
    data, student = context.store.catalog(), context.store.student(context.student_id)
    return planner.build_plan(student, data, context.today, **args.model_dump())


def _propose(context: Context, args: Proposal) -> dict:
    if context.autonomy == "advise":
        raise ToolError("NOT_ALLOWED", "Advise-only mode: explain the steps, do not propose actions.")
    ids = [catalog.section_id(s) for s in args.section_ids]
    outcome = approvals.propose(context.store, context.student_id, args.action, ids, context.today)
    if outcome["ok"]:
        return {"proposed": True, **outcome["data"]}
    data = context.store.catalog()
    alternatives = []
    if args.action != "drop":
        student = context.store.student(context.student_id)
        wanted = {data["sections"][s]["course_code"] for s in ids if s in data["sections"]}
        alternatives = [s for s, v in data["sections"].items() if v["course_code"] in wanted and s not in ids
                        and rules.check_register(student, [s], data, context.today)["ok"]]
    return {"proposed": False, "issues": outcome["error"]["issues"], "valid_alternative_sections": alternatives}


def _escalate(context: Context, args: Reason) -> dict:
    context.case_id = memory.open_case(context.store, context.student_id, context.category,
                                       {**(context.case_data or {}), "reason": args.reason})
    return {"case_id": context.case_id, "message": "Sent to a human advisor. Reply expected within two "
                                                   "working days [ADV-2.1]."}


def _preference(context: Context, args: Preference) -> dict:
    saved = memory.save_preference(context.store, context.student_id, args.key, args.value)
    return {"saved": saved, "message": None if saved else "Not saved: the student has not turned on memory."}


@dataclass(frozen=True)
class Spec:
    description: str
    model: type[Args]
    handler: Callable | None  # None: served by the catalog MCP server
    expects: tuple[str, ...]  # keys a correct result must contain
    writes: bool = False
    timeout: float = 10.0


SPECS = {
    "search_courses": Spec("Search the catalog by topic or keyword.", Query, None, ("courses",)),
    "get_course": Spec("Get one course: description, credits, prerequisites, sections.", Course, None, ("found",)),
    "list_sections": Spec("List next term's sections of a course with days, times and seats.", Course, None,
                          ("sections",)),
    "search_policy": Spec("Search university policy. Use it before stating any rule.", Query, None, ("sections",),
                          timeout=30.0),
    "get_student_record": Spec("The signed-in student's record: passed courses, holds, current sections.",
                               Nothing, _record, ("passed", "registered")),
    "check_eligibility": Spec("Which courses the student may take, or why not.", Courses, _eligibility, ("notes",)),
    "validate_schedule": Spec("Check sections for time conflicts, prerequisites and credit limits.", Sections,
                              _validate, ("ok", "issues")),
    "build_plan": Spec("Build a valid study plan for next term from preferences.", Plan, _plan,
                       ("add", "total_credits")),
    "propose_action": Spec("Propose register, drop or waitlist. The student must press Approve; this never "
                           "changes anything by itself.", Proposal, _propose, ("proposed",), writes=True),
    "escalate_to_advisor": Spec("Send an exception, override or unresolved case to a human advisor.", Reason,
                                _escalate, ("case_id",), writes=True),
    "save_preference": Spec("Remember a preference the student asked you to keep.", Preference, _preference,
                            ("saved",), writes=True),
    "change_task": Spec("Switch tool group when the current tools cannot do the task.", Group, lambda c, a:
                        {"group": a.group}, ("group",)),
}


def schema(name: str) -> dict:
    """The compact JSON schema sent to the model."""
    spec = SPECS[name]
    full = spec.model.model_json_schema()
    properties = {}
    for key, value in full.get("properties", {}).items():
        options = value.get("anyOf")
        if options:
            value = {**options[0], **{k: v for k, v in value.items() if k != "anyOf"}}
        properties[key] = {k: v for k, v in value.items() if k in ("type", "description", "enum", "items")}
    return {"type": "function", "function": {"name": name, "description": spec.description, "parameters": {
        "type": "object", "properties": properties, "required": full.get("required", [])}}}


class Faults:
    """Switchable failures for tests, the simulator and the demo: error, timeout or bad_data."""

    def __init__(self, spec: str = ""):
        self.active = dict(item.split(":", 1) for item in spec.split(",") if ":" in item)

    def set(self, tool: str, kind: str | None) -> None:
        if tool not in SPECS or kind not in (None, "error", "timeout", "bad_data"):
            raise ValueError("unknown tool or fault kind")
        if kind is None:
            self.active.pop(tool, None)
        else:
            self.active[tool] = kind


class Gateway:
    def __init__(self, faults: Faults | None = None, retries: int = 2, timeout_scale: float = 1.0):
        self.faults, self.retries, self.timeout_scale = faults or Faults(), retries, timeout_scale
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    def execute(self, name: str, arguments: dict, context: Context) -> dict:
        spec = SPECS.get(name)
        if spec is None:
            return self._error("UNKNOWN_TOOL", f"There is no tool called {name}.", False, 0)
        try:
            parsed = spec.model.model_validate(arguments if isinstance(arguments, dict) else {})
        except ValidationError as exc:
            detail = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in exc.errors()[:4])
            return self._error("INVALID_ARGUMENTS", detail, False, 0)
        attempts = 1 if spec.writes else 1 + self.retries  # writes are never retried blindly
        for attempt in range(1, attempts + 1):
            future = self.pool.submit(self._run, name, spec, parsed, context)
            try:
                data = future.result(spec.timeout * self.timeout_scale)
                if not isinstance(data, dict) or any(k not in data for k in spec.expects):
                    raise ToolError("BAD_OUTPUT", f"{name} returned malformed data.", True)
                return {"ok": True, "data": data, "attempts": attempt}
            except concurrent.futures.TimeoutError:
                failure = ToolError("TIMEOUT", f"{name} did not answer in time.", True)
            except ToolError as exc:
                failure = exc
            except Exception as exc:  # a tool bug must not crash the conversation
                failure = ToolError("TOOL_FAILED", f"{name} failed: {type(exc).__name__}", False)
            if not failure.retryable or attempt == attempts:
                return self._error(failure.code, failure.message, failure.retryable, attempt)
            time.sleep(0.1 * 2 ** (attempt - 1))

    def _run(self, name, spec, parsed, context):
        fault = self.faults.active.get(name)
        if fault == "error":
            raise ToolError("INJECTED_ERROR", f"{name} is temporarily unavailable.", True)
        if fault == "timeout":
            time.sleep(spec.timeout * self.timeout_scale + 0.2)
            raise ToolError("TIMEOUT", f"{name} did not answer in time.", True)  # the handler never runs
        if fault == "bad_data":
            return {"garbage": "\x00"}
        if spec.handler is None:
            return _catalog_call(name, context, parsed.model_dump())
        return spec.handler(context, parsed)

    @staticmethod
    def _error(code: str, message: str, retryable: bool, attempts: int) -> dict:
        return {"ok": False, "error": {"code": code, "message": message, "retryable": retryable},
                "attempts": attempts}
