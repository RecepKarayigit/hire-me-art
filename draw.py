"""Draws a short text on a GitHub contribution graph with backdated, empty commits.

    python draw.py plan      show where the text would go, change nothing
    python draw.py apply     rebuild this repository's drawing if it is due (local commits only)

It reads the live calendar with `gh`, picks the quietest stretch of the graph and puts
PER_DAY commits on every day that is a pixel. Only this repository is ever touched.
"""
import datetime as dt
import json
import os
import subprocess
import sys

LOGIN = "RecepKarayigit"
NAME = "Recep Karayigit"
EMAIL = "54959566+RecepKarayigit@users.noreply.github.com"  # always linked to the account
TEXT = "HIRE ME!"
PER_DAY = int(os.environ.get("PER_DAY") or 240)
MARK = "hire-me-art pixel"
REDRAW_AFTER_DAYS = 35  # GitHub pauses schedules in repositories idle for 60 days
WEEKS = 53
TOP = 1  # first row of the letters; row 0 is Sunday

FONT = {
    "H": ["X.X", "X.X", "XXX", "X.X", "X.X"],
    "I": ["X", "X", "X", "X", "X"],
    "R": ["XX.", "X.X", "XX.", "X.X", "X.X"],
    "E": ["XXX", "X..", "XX.", "X..", "XXX"],
    "M": ["X...X", "XX.XX", "X.X.X", "X...X", "X...X"],
    "!": ["X", "X", "X", ".", "X"],
    " ": [".", ".", ".", ".", "."],
}


def pixels(text=TEXT):
    """(width, {(column, row)}) of the text, rows as on the graph."""
    cells, x = set(), 0
    for ch in text:
        glyph = FONT[ch]
        for r, line in enumerate(glyph):
            cells |= {(x + c, TOP + r) for c, v in enumerate(line) if v == "X"}
        x += len(glyph[0]) + 1
    return x - 1, cells


def grid_start(today):
    """The Sunday in the graph's first column."""
    sunday = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    return sunday - dt.timedelta(weeks=WEEKS - 1)


def day(start, col, row):
    return start + dt.timedelta(days=7 * col + row)


def choose(real, today):
    """First column of the text: least real activity under and around it, then nearest the middle."""
    width, _ = pixels()
    start = grid_start(today)
    middle = (WEEKS - width) / 2

    def cost(s):
        busy = sum(real.get(day(start, c, r), 0) > 0
                   for c in range(s - 1, s + width + 1) for r in range(7))
        return busy, abs(s - middle)

    # column 0 would be gone within a week; the last column is the unfinished current week
    return min(range(2, WEEKS - width - 1), key=cost)


def text_days(first_col, today):
    start = grid_start(today)
    return sorted(day(start, first_col + c, r) for c, r in pixels()[1])


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", **kw).stdout


def calendar():
    query = ('query($l:String!){user(login:$l){contributionsCollection{contributionCalendar'
             '{weeks{contributionDays{date contributionCount}}}}}}')
    data = json.loads(run("gh", "api", "graphql", "-f", "query=" + query, "-f", "l=" + LOGIN))
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {dt.date.fromisoformat(d["date"]): d["contributionCount"]
            for w in weeks for d in w["contributionDays"]}


def drawn():
    """What is drawn now: {day: commits}, and when it was drawn."""
    counts, when = {}, None
    log = run("git", "log", "--fixed-strings", "--grep=" + MARK, "--date=short", "--format=%ad %cs")
    for line in log.splitlines():
        d, c = map(dt.date.fromisoformat, line.split())
        counts[d] = counts.get(d, 0) + 1
        when = max(when or c, c)
    return counts, when


def base_commit():
    """The newest commit below the drawing. Edits made on top of it are moved under it first."""
    marks = run("git", "log", "--fixed-strings", "--grep=" + MARK, "--format=%H").split()
    if not marks:
        return run("git", "rev-parse", "HEAD").strip()
    if run("git", "rev-parse", "HEAD").strip() != marks[0]:
        run("git", "rebase", "--onto", marks[-1] + "~1", marks[0])
        return run("git", "rev-parse", "HEAD").strip()
    return run("git", "rev-parse", marks[-1] + "~1").strip()


def commit(days, per_day):
    branch = run("git", "branch", "--show-current").strip()
    base, now = base_commit(), int(dt.datetime.now(dt.timezone.utc).timestamp())
    out, parent = [], base
    for d in days:
        noon = int(dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc).timestamp())
        for i in range(per_day):
            msg = f"{MARK} {d}"
            out.append(f"commit refs/heads/{branch}\nmark :{len(out) + 1}\n"
                       f"author {NAME} <{EMAIL}> {noon + i} +0000\n"
                       f"committer {NAME} <{EMAIL}> {now} +0000\n"
                       f"data {len(msg)}\n{msg}\nfrom {parent}\n\n")
            parent = f":{len(out)}"
    subprocess.run(["git", "fast-import", "--quiet", "--force"], input="".join(out).encode(), check=True)


def main(action):
    today = dt.datetime.now(dt.timezone.utc).date()
    old, when = drawn()
    real = {d: n - old.get(d, 0) for d, n in calendar().items()}
    first = choose(real, today)
    days = text_days(first, today)
    cut = bool(old) and min(old) < day(grid_start(today), 1, 0)
    due = os.environ.get("FORCE") == "true" or not old or cut or (today - when).days >= REDRAW_AFTER_DAYS or set(old.values()) != {PER_DAY}
    print(f"{TEXT}: {days[0]} .. {days[-1]}, {len(days)} days x {PER_DAY} = {len(days) * PER_DAY} commits,"
          f" {'due' if due else 'not due'}")
    if action == "apply" and due:
        commit(days, PER_DAY)
        print("drawn")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "plan")
