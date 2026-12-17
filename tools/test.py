"""Checks the template's expressions and what the card shows, then (with a JDK
and an Android platform, as the release build has) the Java code."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import expr_port as ep  # noqa: E402
from render import MANIFEST, TEMPLATE, render  # noqa: E402

D = dt.datetime


def check(got, want, what):
    if got != want:
        raise SystemExit(f"FAIL {what}\n  got  {got}\n  want {want}")
    print("ok  ", what)


def walk(x):
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else []:
        yield from walk(v)
    if isinstance(x, str) and x.startswith("="):
        yield x


for text in walk(TEMPLATE):
    ep.Parser(text[1:]).parse()
assert len(json.dumps(TEMPLATE)) < 65536
print("ok   every expression parses")

NOW = D(2026, 12, 17, 13, 3)
PAY = ("calendar.home", "Payment", D(2026, 12, 19), D(2026, 12, 20), True, "")
TRIP = ("calendar.home", "Trip", D(2026, 12, 21), D(2026, 12, 24), True, "Lodge")
CALL = ("calendar.work", "Call", D(2026, 12, 17, 12, 30), D(2026, 12, 17, 13, 30), False, "")
HOME = [{"entity": "calendar.home"}]
BOTH = HOME + [{"entity": "calendar.work", "color": "#7b3fb5", "label": "Work"}]
show = lambda now_, rows_, **c: render(now_, rows_, c)[1]

check(show(NOW, [PAY, TRIP]), ["SAT", "19", "Payment", "All day", "MON", "21", "Trip", "Until Wed, Dec 23 · Lodge"],
      "no row for today when nothing is scheduled")
check(show(NOW, [CALL, PAY], calendars=BOTH)[:4], ["THU", "17", "Call", "Now until 1:30 PM"], "an event going on shows")
check(show(D(2026, 12, 17, 13, 30), [CALL, PAY], calendars=BOTH)[:4], ["THU", "17", "Call", "12:30 PM – 1:30 PM"],
      "an ended event stays for the rest of its day, with its times")
check(show(D(2026, 12, 17, 23, 59), [CALL, PAY], calendars=BOTH)[2], "Call", "until the last minute of the day")
check(show(D(2026, 12, 18, 0, 0), [CALL, PAY], calendars=BOTH)[0], "SAT", "and is gone at midnight")
check(show(D(2026, 12, 17, 13, 30), [CALL, PAY], calendars=BOTH, keep_past=False)[0], "SAT",
      "with Keep today's ended events off, it leaves the minute it ends")
faded = lambda now_, **c: render(now_, [CALL], {"calendars": BOTH, **c})[0]
check(("rgba(123,63,181,0.0875)" in faded(D(2026, 12, 17, 13, 30)), "rgba(123,63,181,0.25)" in faded(NOW)), (True, True),
      "an ended event's tint is faded, one going on is not")
check("color:rgba(28,27,31,0.45)" in faded(D(2026, 12, 17, 13, 30)), True, "and so is its title")
check("color:rgba(28,27,31,0.45)" in faded(NOW), False, "but not while it is going on")
check("rgba(123,63,181,0.3)" in faded(D(2026, 12, 17, 13, 30), row_style="solid"), True, "a solid row fades too")
check(show(D(2026, 12, 19, 23, 59), [PAY])[:3], ["SAT", "19", "Payment"], "an all day event stays through its day")
check(show(D(2026, 12, 20, 0, 0), [PAY]), ["Nothing coming up"], "and is gone at midnight")
check(show(D(2026, 12, 22, 8), [TRIP])[:4], ["TUE", "22", "Trip", "Until Wed, Dec 23 · Lodge"], "a trip under way counts as today")
check(show(D(2026, 12, 23, 8), [TRIP])[3], "All day · Lodge", "its last day reads All day")
check(show(NOW, [CALL, PAY], calendars=HOME)[2], "Payment", "only the picked calendars show")
check(show(NOW, [CALL, PAY])[2], "Payment", "with none picked, the kiosk's own calendars show")
check(show(NOW, [CALL, PAY], calendars=BOTH, show_calendar=True)[3], "Now until 1:30 PM · Work", "a calendar's name")
check(len(show(NOW, [PAY, PAY, PAY], events=2)), 6, "most events, with the date once a day")
at = lambda *a: ("calendar.home", "X", D(*a), D(*a) + dt.timedelta(hours=1), False, "")
check(show(NOW, [at(2026, 12, 18, 23, 30), at(2026, 12, 19, 0, 0)], days=2)[0::4], ["FRI"], "days ahead ends at midnight")
check(show(NOW, [at(2026, 12, 18, 10)], show_end=False)[3], "10:00 AM", "the end time can be left out")
check(show(NOW, [at(2026, 12, 18, 10)], layout="upnext"), ["TOMORROW", "X", "10:00 AM – 11:00 AM"], "up next")
check(show(NOW, [at(2026, 12, 18, 10)], layout="compact"), ["Tmrw", "X", "10:00 AM – 11:00 AM"], "compact")

html = lambda **c: render(NOW, [CALL, PAY], {"calendars": BOTH, "row_style": "solid", **c})[0]
check(("#7b3fb5" in html(), "#2f7f79" in html()), (True, True), "each calendar's own color, else the kiosk's")
check("#c62828" in html(rules=[{"text": "PAY", "color": "#c62828"}]), True, "a word's color, in any case")
check("#c62828" in html(rules=[{"text": "", "color": "#c62828"}]), False, "a rule without a word colors nothing")
check(("#7b3fb5" in html(color_by="day", calendars=HOME), "#0b7285" in html(color_by="day", calendars=HOME)), (False, True), "weekday colors")
check("font-weight:700;color:#ffffff" in html(weight="medium"), False, "weight")
check("font-weight:700;color:#ffffff" in html(weight="medium", rules=[{"text": "pay", "bold": True}]), True, "a word can be always bold")
check(render(NOW, [], {}, data=False)[1], ["Loading…"], "before the first read")
check(render(NOW, [PAY], {}, errors=["calendar.home"])[1][-1], "Can't read calendar.home", "a failed read is shown")
check(render(NOW, [], {}, calendars=[])[1], ["Add a calendar in this card's settings"], "no calendars at all")
check(render(NOW, [], {"calendars": [{"entity": "calendar.new"}]})[1][0][:8], "Loading…", "a calendar not read yet")
assert MANIFEST["minAndroidSdk"] >= 26, "java.time"

java_home = os.environ.get("JAVA_HOME")
if not java_home:
    print("SKIPPED the Java tests: JAVA_HOME is not set")
    sys.exit(0)
from android_sdk import android_platform  # noqa: E402
tool = lambda name: str(Path(java_home) / "bin" / name)
platform = str(android_platform(Path(os.environ["ANDROID_HOME"])))
with tempfile.TemporaryDirectory() as out:
    sources = [str(p) for d in ("sdk/src", "src", "tests") for p in sorted((ROOT / d).rglob("*.java"))]
    subprocess.run([tool("javac"), "-encoding", "UTF-8", "--release", "8", "-Xlint:-options", "-cp", platform, "-d", out, *sources], check=True)
    for zone in ("America/Chicago", "Asia/Tokyo"):
        subprocess.run([tool("java"), "-ea", f"-Duser.timezone={zone}", "-cp", os.pathsep.join([out, platform]),
                        "io.github.elderhvacman.calendarcard.CalendarCardTest"], check=True, timeout=60)
