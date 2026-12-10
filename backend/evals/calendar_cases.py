"""Runs Sarjy's real agent (model, prompt, tools) through five whole conversations, in English, in
Arabic, in a mix, with tasks, and combined, and checks the calendar and the reply after every
message. The first three add several events, correct one, change several, remove several and clear
a day; the fourth adds tasks next to an event and marks one done; the last mixes adding, changing,
removing and marking done in each message, all in one update_calendar call. Every day they use is in the prompt's
calendar, so a list_events call counts as a problem, as do two update_calendar calls in one
message. The calendar is kept in memory, so nothing touches the database.

    uv run --native-tls python evals/calendar_cases.py           # all five
    uv run --native-tls python evals/calendar_cases.py arabic    # flows whose name has these words
    uv run --native-tls python evals/calendar_cases.py --model openrouter:google/gemma-4-31b-it:free

Without --model it runs the app's own agent, fallbacks included. With --model ("groq:..." or
"openrouter:...") that model runs alone, so its failures are its own. Writes a report to
evals/results/.
"""

import argparse
import asyncio
import re
import sys
import time
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from sarjy.agent import middleware, tools
from sarjy.agent.context import SarjyContext
from sarjy.agent.graph import build_graph, graph, to_step
from sarjy.config import settings
from sarjy.data.models import Event

TIMEZONE = "Africa/Cairo"
ZONE = ZoneInfo(TIMEZONE)
ARABIC = re.compile(r"[؀-ۿ]")
TODAY = datetime.now(ZONE).date()


class MemoryCalendar:
    """Stands in for EventRepository."""

    def __init__(self) -> None:
        self.events: dict = {}

    async def list_between(self, _session, _user_id, start, end):
        found = [e for e in self.events.values() if e.starts_at < end and e.ends_at > start]
        return sorted(found, key=lambda e: e.starts_at)

    async def get_owned(self, _session, event_ids, _user_id):
        return {i: self.events[i] for i in event_ids if i in self.events}

    async def create(self, _session, user_id, items):
        created = [Event(id=uuid4(), user_id=user_id, **item) for item in items]
        self.events |= {event.id: event for event in created}
        return created

    async def update(self, _session, changes):
        for event, fields in changes:
            for name, value in fields.items():
                setattr(event, name, value)

    async def delete(self, _session, events):
        for event in events:
            self.events.pop(event.id, None)


async def no_memory_write(*_args, **_kwargs):
    return None


def next_day(weekday: int) -> date:
    """The next date with this weekday (Monday is 0), after today."""
    return TODAY + timedelta(days=(weekday - TODAY.weekday() - 1) % 7 + 1)


def weekday_dates(weekday: int) -> set[date]:
    """The dates a bare weekday name can mean: today if it is that day, or the next one."""
    return {next_day(weekday)} | ({TODAY} if TODAY.weekday() == weekday else set())


def at(day: date, hour_minute: str) -> datetime:
    hour, minute = map(int, hour_minute.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


def local(event: Event) -> tuple[datetime, datetime]:
    return event.starts_at.astimezone(ZONE), event.ends_at.astimezone(ZONE)


def titled(events: list[Event], *words: str) -> list[Event]:
    return [e for e in events if any(w.lower() in e.title.lower() for w in words)]


# A seed is (title, day, start, end), with "task" after it for a task; start None makes it all day.
Seed = tuple[str, date, str | None, str | None] | tuple[str, date, None, None, str]


@dataclass
class Step:
    message: str
    # Takes the calendar after the message and the reply; returns the problems found.
    check: Callable[[list[Event], str], list[str]]


@dataclass
class Flow:
    name: str
    steps: list[Step]
    seed: list[Seed] = field(default_factory=list)


def expect(problems: list[str], ok: bool, message: str) -> None:
    if not ok:
        problems.append(message)


def one_timed(events, words, days, start, end, problems) -> None:
    found = titled(events, *words)
    expect(problems, len(found) == 1, f"expected one {words[0]} event, found {len(found)}")
    if len(found) == 1:
        starts, ends = local(found[0])
        expect(problems, starts.date() in days, f"{words[0]} is on {starts:%A %Y-%m-%d}")
        expect(
            problems,
            f"{starts:%H:%M}" == start,
            f"{words[0]} starts at {starts:%H:%M}, not {start}",
        )
        if end:
            expect(problems, f"{ends:%H:%M}" == end, f"{words[0]} ends at {ends:%H:%M}, not {end}")


def one_task(events, words, days, done, problems) -> None:
    found = titled(events, *words)
    expect(problems, len(found) == 1, f"expected one {words[0]} task, found {len(found)}")
    if len(found) == 1:
        task = found[0]
        expect(problems, task.kind == "task", f"{words[0]} is an event, not a task")
        expect(problems, local(task)[0].date() in days, f"{words[0]} is on {local(task)[0]:%A}")
        expect(problems, task.done == done, f"{words[0]} done is {task.done}, not {done}")


def in_language(reply: str, arabic: bool, problems) -> None:
    share = len(ARABIC.findall(reply)) / max(1, len(re.findall(r"\w", reply)))
    if arabic:
        expect(problems, share > 0.5, "the reply is not in Arabic")
    else:
        expect(problems, share < 0.3, "the reply is not in English")


def count(events, n, problems) -> None:
    expect(problems, len(events) == n, f"expected {n} events, found {len(events)}")


def none_titled(events, words, problems) -> None:
    expect(problems, not titled(events, *words), f"{words[0]} is still there")


def day_is_clear(events, day, keep, problems) -> None:
    left = [e.title for e in events if local(e)[0].date() == day]
    expect(problems, not left, f"left on {day:%A}: {', '.join(left)}")
    expect(problems, len(titled(events, *keep)) == 1, f"{keep[0]} on another day should stay")


def arabic_titles(events, problems) -> None:
    english = [e.title for e in events if not ARABIC.search(e.title)]
    expect(problems, not english, f"titles not in Arabic: {', '.join(english)}")


def check(*parts):
    """One step's check from small checks, each called with (events, reply, problems)."""

    def run(events, reply):
        problems = []
        for part in parts:
            part(events, reply, problems)
        return problems

    return run


MONDAY, TUESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY = (weekday_dates(d) for d in (0, 1, 3, 4, 5, 6))
NEXT_THURSDAY, NEXT_SATURDAY, NEXT_SUNDAY = next_day(3), next_day(5), next_day(6)
TOMORROW = {TODAY + timedelta(days=1)}
ENGLISH = lambda e, r, p: in_language(r, False, p)
IN_ARABIC = lambda e, r, p: in_language(r, True, p)

FLOWS = [
    Flow(
        "english",
        [
            Step(
                "Add a dentist appointment on Monday at 4pm, dinner with Sara on Friday at 8pm "
                "and football on Saturday at 5pm",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["dentist"], MONDAY, "16:00", "17:00", p),
                    lambda e, r, p: one_timed(e, ["dinner", "sara"], FRIDAY, "20:00", None, p),
                    lambda e, r, p: one_timed(e, ["football"], SATURDAY, "17:00", None, p),
                    ENGLISH,
                ),
            ),
            Step(
                "Actually, make football 6pm",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["football"], SATURDAY, "18:00", None, p),
                    ENGLISH,
                ),
            ),
            Step(
                "Move the dentist to Tuesday at 11am and push dinner to 9pm",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["dentist"], TUESDAY, "11:00", "12:00", p),
                    lambda e, r, p: one_timed(e, ["dinner", "sara"], FRIDAY, "21:00", None, p),
                    ENGLISH,
                ),
            ),
            Step(
                "Cancel the dentist and the dinner",
                check(
                    lambda e, r, p: count(e, 3, p),
                    lambda e, r, p: none_titled(e, ["dentist"], p),
                    lambda e, r, p: none_titled(e, ["dinner", "sara"], p),
                    ENGLISH,
                ),
            ),
            Step(
                "Clear my Saturday",
                check(
                    lambda e, r, p: day_is_clear(e, NEXT_SATURDAY, ["lunch with mom"], p),
                    ENGLISH,
                ),
            ),
        ],
        seed=[
            ("Groceries", NEXT_SATURDAY, "10:00", "11:00"),
            ("Lunch with mom", NEXT_SUNDAY, "14:00", "15:00"),
        ],
    ),
    Flow(
        "arabic",
        [
            Step(
                "ضيفلي درس سواقة يوم الاتنين الساعة ٦ المسا، وعشا مع خالد يوم الخميس الساعة ٩ بالليل، "
                "وسباحة يوم السبت الساعة ٤ العصر",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["سواق", "قياد"], MONDAY, "18:00", "19:00", p),
                    lambda e, r, p: one_timed(e, ["عشا"], THURSDAY, "21:00", None, p),
                    lambda e, r, p: one_timed(e, ["سباح"], SATURDAY, "16:00", None, p),
                    lambda e, r, p: arabic_titles(e, p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "لا استنى، خلي السباحة الساعة ٥",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["سباح"], SATURDAY, "17:00", None, p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "انقل درس السواقة ليوم التلات الساعة ٧ المسا، وأخر العشا للساعة ١٠",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["سواق", "قياد"], TUESDAY, "19:00", "20:00", p),
                    lambda e, r, p: one_timed(e, ["عشا"], THURSDAY, "22:00", None, p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "الغي درس السواقة والعشا",
                check(
                    lambda e, r, p: count(e, 3, p),
                    lambda e, r, p: none_titled(e, ["سواق", "قياد"], p),
                    lambda e, r, p: none_titled(e, ["عشا"], p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "فضّيلي يوم السبت خالص",
                check(
                    lambda e, r, p: day_is_clear(e, NEXT_SATURDAY, ["غدا مع ماما"], p),
                    IN_ARABIC,
                ),
            ),
        ],
        seed=[
            ("السوق", NEXT_SATURDAY, "10:00", "11:00"),
            ("غدا مع ماما", NEXT_SUNDAY, "14:00", "15:00"),
        ],
    ),
    Flow(
        "mixed",
        [
            Step(
                "Add a team standup on Monday at 9:30am, a yoga class on Thursday at 6pm "
                "and a book club on Saturday at 7pm",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["standup"], MONDAY, "09:30", "10:30", p),
                    lambda e, r, p: one_timed(e, ["yoga"], THURSDAY, "18:00", None, p),
                    lambda e, r, p: one_timed(e, ["book"], SATURDAY, "19:00", None, p),
                    ENGLISH,
                ),
            ),
            Step(
                "لا، خلي اليوجا الساعة ٧",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["yoga", "يوجا"], THURSDAY, "19:00", None, p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "Move the standup to Tuesday and the book club to 8pm",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["standup"], TUESDAY, "09:30", "10:30", p),
                    lambda e, r, p: one_timed(e, ["book"], SATURDAY, "20:00", None, p),
                    ENGLISH,
                ),
            ),
            Step(
                "الغي الstandup واليوجا",
                check(
                    lambda e, r, p: count(e, 3, p),
                    lambda e, r, p: none_titled(e, ["standup"], p),
                    lambda e, r, p: none_titled(e, ["yoga", "يوجا"], p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "Clear my Saturday",
                check(
                    lambda e, r, p: day_is_clear(e, NEXT_SATURDAY, ["brunch"], p),
                    ENGLISH,
                ),
            ),
        ],
        seed=[
            ("Car wash", NEXT_SATURDAY, "10:00", "11:00"),
            ("Brunch with Hala", NEXT_SUNDAY, "11:00", "12:00"),
        ],
    ),
    Flow(
        "tasks",
        [
            Step(
                "Pay the water bill on Thursday, and swimming Thursday 7 to 8pm",
                check(
                    lambda e, r, p: count(e, 2, p),
                    lambda e, r, p: one_task(e, ["water"], THURSDAY, False, p),
                    lambda e, r, p: one_timed(e, ["swim"], THURSDAY, "19:00", "20:00", p),
                    ENGLISH,
                ),
            ),
            Step(
                "لازم أكلم جدتي بكرة",
                check(
                    lambda e, r, p: count(e, 3, p),
                    lambda e, r, p: one_task(e, ["جدت", "grand"], TOMORROW, False, p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "I paid the water bill",
                check(
                    lambda e, r, p: count(e, 3, p),
                    lambda e, r, p: one_task(e, ["water"], THURSDAY, True, p),
                    ENGLISH,
                ),
            ),
        ],
    ),
    Flow(
        "combined",
        [
            Step(
                "Add gym on Monday at 7pm, move the groceries to Sunday at 10am, "
                "and cancel the car wash",
                check(
                    lambda e, r, p: count(e, 4, p),
                    lambda e, r, p: one_timed(e, ["gym"], MONDAY, "19:00", "20:00", p),
                    lambda e, r, p: one_timed(e, ["groceries"], SUNDAY, "10:00", "11:00", p),
                    lambda e, r, p: none_titled(e, ["car wash"], p),
                    ENGLISH,
                ),
            ),
            Step(
                "ضيف درس عربي يوم التلات الساعة ٥ المسا ومشي يوم الجمعة الساعة ٨ الصبح، "
                "وأخر الجيم للساعة ٨، والغي الغدا مع ماما",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_timed(e, ["عربي", "arabic"], TUESDAY, "17:00", None, p),
                    lambda e, r, p: one_timed(e, ["مشي", "walk"], FRIDAY, "08:00", None, p),
                    lambda e, r, p: one_timed(e, ["gym", "جيم"], MONDAY, "20:00", None, p),
                    lambda e, r, p: none_titled(e, ["lunch with mom"], p),
                    IN_ARABIC,
                ),
            ),
            Step(
                "I paid the electricity bill, add calling Omar as a task on Thursday, "
                "and drop the walk",
                check(
                    lambda e, r, p: count(e, 5, p),
                    lambda e, r, p: one_task(e, ["electricity"], THURSDAY, True, p),
                    lambda e, r, p: one_task(e, ["omar", "عمر"], THURSDAY, False, p),
                    lambda e, r, p: none_titled(e, ["مشي", "walk"], p),
                    ENGLISH,
                ),
            ),
        ],
        seed=[
            ("Groceries", NEXT_SATURDAY, "10:00", "11:00"),
            ("Car wash", NEXT_SUNDAY, "12:00", "13:00"),
            ("Lunch with mom", NEXT_SUNDAY, "14:00", "15:00"),
            ("Pay electricity bill", NEXT_THURSDAY, None, None, "task"),
        ],
    ),
]


def seed_event(calendar: MemoryCalendar, user_id, title, day, start, end, kind="event") -> None:
    if start is None:
        starts = at(day, "00:00")
        ends = at(day + timedelta(days=1), "00:00")
    else:
        starts, ends = at(day, start), at(day, end)
    event = Event(
        id=uuid4(),
        user_id=user_id,
        title=title,
        starts_at=starts,
        ends_at=ends,
        all_day=start is None,
        notes="",
        kind=kind,
        done=False,
    )
    calendar.events[event.id] = event


def load_model(name: str):
    provider, model = name.split(":", 1)
    # Free tiers answer "too many requests" often; waiting and trying again gets through.
    if provider == "groq":
        effort = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
        return ChatGroq(
            model=model,
            api_key=settings.groq_api_key,
            max_tokens=4096,
            max_retries=6,
            **effort,
        )
    if provider == "openrouter":
        if not settings.openrouter_api_key:
            raise SystemExit("Add OPENROUTER_API_KEY to backend/.env")
        return ChatOpenAI(
            model=model,
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            max_tokens=4096,
            max_retries=6,
        )
    raise SystemExit(f"Unknown provider {provider!r}: use groq: or openrouter:")


def answer_details(message: AIMessage) -> str:
    """Which model answered, why it stopped, and the tokens it wrote, thinking included."""
    meta = message.response_metadata
    usage = message.usage_metadata or {}
    thinking = usage.get("output_token_details", {}).get("reasoning", 0)
    return (
        f"[{meta.get('model_name', '?')}, finish: {meta.get('finish_reason', '?')}, "
        f"output tokens: {usage.get('output_tokens', '?')}, thinking: {thinking}, "
        f"text: {len(message.text)} chars]"
    )


async def run_flow(agent, flow: Flow) -> dict:
    calendar = MemoryCalendar()
    tools.event_repository = calendar
    user_id = uuid4()
    for seed in flow.seed:
        seed_event(calendar, user_id, *seed)
    context = SarjyContext(str(user_id), str(uuid4()), timezone=TIMEZONE)
    history, steps, memory, model_calls = [], [], "", 0
    for step in flow.steps:
        history.append(HumanMessage(step.message))
        started = time.perf_counter()
        try:
            result = await agent.ainvoke(
                {"messages": history, "summary": "", "memory": memory}, context=context
            )
        # Any model error ends this flow only, so the other flows still run.
        except Exception as error:  # noqa: BLE001
            steps.append(
                {
                    "step": step,
                    "reply": "",
                    "calls": [],
                    "problems": [f"error: {type(error).__name__}: {str(error)[:200]}"],
                    "seconds": time.perf_counter() - started,
                }
            )
            break
        seconds = time.perf_counter() - started
        memory = result.get("memory", memory)
        new = result["messages"][len(history) :]
        model_calls += sum(isinstance(m, AIMessage) for m in new)
        calls = []
        for message in new:
            if isinstance(message, AIMessage):
                calls.append(answer_details(message))
                calls += [f"{call['name']}({call['args']})" for call in message.tool_calls]
            elif isinstance(message, ToolMessage):
                calls.append(f"  -> {message.text[:300]}")
        reply = new[-1].text if new else ""
        events = sorted(calendar.events.values(), key=lambda e: e.starts_at)
        problems = step.check(events, reply)
        # Every change belongs in one call, and every day in these flows is in Your calendar.
        names = [call["name"] for m in new if isinstance(m, AIMessage) for call in m.tool_calls]
        if names.count("update_calendar") > 1:
            problems.append(f"{names.count('update_calendar')} separate update_calendar calls")
        if "list_events" in names:
            problems.append("called list_events for days in Your calendar")
        steps.append(
            {"step": step, "reply": reply, "calls": calls, "problems": problems, "seconds": seconds}
        )
        # As in typed chat: what was said, and the tool calls and answers behind the reply.
        history += [
            to_step(m) for m in new if isinstance(m, ToolMessage) or getattr(m, "tool_calls", None)
        ]
        history.append(AIMessage(reply))
    events = sorted(calendar.events.values(), key=lambda e: e.starts_at)
    return {
        "flow": flow,
        "steps": steps,
        "model_calls": model_calls,
        "calendar": [tools.describe(e, TIMEZONE).split(" | ", 1)[1] for e in events],
    }


def report(results: list[dict], model: str) -> str:
    all_steps = [s for r in results for s in r["steps"]]
    total = sum(len(r["flow"].steps) for r in results)
    passed = sum(not s["problems"] for s in all_steps)
    calls = sum(r["model_calls"] for r in results)
    seconds = sum(s["seconds"] for s in all_steps) / max(1, len(all_steps))
    lines = [
        f"# Calendar flows, {datetime.now(ZONE):%Y-%m-%d %H:%M} ({TIMEZONE}, today {TODAY:%A})",
        "",
        f"Model: {model}",
        "",
        f"{passed} of {total} messages passed, {calls} model calls, {seconds:.1f} s a message.",
        "",
        "| Flow | Message | Result | Seconds |",
        "|---|---|---|---|",
    ]
    for r in results:
        for s in r["steps"]:
            result = "pass" if not s["problems"] else "FAIL: " + "; ".join(s["problems"])
            lines.append(
                f"| {r['flow'].name} | {s['step'].message} | {result} | {s['seconds']:.1f} |"
            )
    for r in results:
        lines += ["", f"## {r['flow'].name}"]
        for s in r["steps"]:
            lines += ["", f"- **User:** {s['step'].message}", f"- **Sarjy:** {s['reply']}"]
            if s["problems"]:
                lines.append(f"- **Problems:** {'; '.join(s['problems'])}")
            lines += ["", "```", *(s["calls"] or ["no tool calls"]), "```"]
        lines += ["", "Calendar after:"]
        lines += [f"- {item}" for item in r["calendar"]] or ["- empty"]
    return "\n".join(lines) + "\n"


async def main() -> None:
    # The Windows console cannot print Arabic otherwise.
    sys.stdout.reconfigure(encoding="utf-8")
    tools.SessionFactory = nullcontext
    middleware.SessionFactory = nullcontext
    tools.profile_repository.update_memory = no_memory_write
    parser = argparse.ArgumentParser()
    parser.add_argument("words", nargs="*")
    parser.add_argument("--model")
    args = parser.parse_args()
    agent = build_graph(load_model(args.model), fallbacks=()) if args.model else graph
    model = args.model or f"openrouter:{settings.openrouter_chat_model} (app, with fallbacks)"
    flows = [f for f in FLOWS if not args.words or any(w.lower() in f.name for w in args.words)]
    results = []
    for flow in flows:
        result = await run_flow(agent, flow)
        for s in result["steps"]:
            print(
                f"{'pass' if not s['problems'] else 'FAIL'}  {flow.name}: {s['step'].message}"
                f"  {'; '.join(s['problems'])}"
            )
        results.append(result)
    slug = re.sub(r"[^a-z0-9.]+", "-", (args.model or "app").lower())
    out = (
        Path(__file__).parent / "results" / f"calendar-{slug}-{datetime.now(ZONE):%Y-%m-%d-%H%M}.md"
    )
    out.parent.mkdir(exist_ok=True)
    out.write_text(report(results, model), encoding="utf-8")
    print(f"\nReport: {out}")


if __name__ == "__main__":
    asyncio.run(main())
