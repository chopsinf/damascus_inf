# SPDX-License-Identifier: GPL-2.0-or-later
"""When a new day and a new week begin. On the console that was at 9:00 UTC, every day and for the week on Tuesday; here it is at 12:00 noon in Central Europe, in winter as in summer (the user, 28 Dec 2026).
It is one moment for everybody, not everybody's own noon. The game picks the vendors' stock itself, by the clock our server tells it: so the clock is moved instead (game()), and in it a day begins at 9:00 as ever. For everything of ours the same clock counts."""
import calendar, os, time
NOON, OLD, DAY, WEEK, TUESDAY = 12 * 3600, 9 * 3600, 86400, 604800, 5 * 86400      # 1 January 1970 was a Thursday
def sunday(year, month):
    """The last Sunday of a month with 31 days, 1:00 UTC: then the clocks are changed all over the EU."""
    t = calendar.timegm((year, month, 31, 1, 0, 0)); return t - (time.gmtime(t).tm_wday + 1) % 7 * DAY
def shift(t):
    """How many seconds after 9:00 UTC the day begins: two hours in winter, one in summer. Worked out here, as Windows brings Python no table of time zones."""
    y = time.gmtime(t).tm_year; return NOON - (7200 if sunday(y, 3) <= t < sunday(y, 10) else 3600) - OLD
AHEAD = float(os.environ.get("D1_AHEAD") or 0)      # tests only: the server's clock so many seconds ahead, to look at a day that has not come yet
def game(now=None): now = time.time() + AHEAD if now is None else now; return now - shift(now)
def day(now=None): return int((game(now) - OLD) // DAY)
def week(now=None): return int((game(now) - TUESDAY - OLD) // WEEK) + 1      # + 1: the cards of the days before this file bear the same number
OPEN = 2973      # the week of 22 to 29 December 2026: played in every day, with the whole Crucible page open
def sent(now=None):
    """The clock as the game is told it: the right day of the week and the right hour, but always in a week in which the Crucible page is known to be open. With the real date the game shut every list on it at the reset of
    29 December 2026 (seen at once after noon; a day or two hours earlier it was open). The vendors repeat that week's stock until the rule behind it is found."""
    return game(now) - WEEK * max(0, week(now) - OPEN)
def after(now=None, daily=False):
    """The next new day, or the next Tuesday, in real time."""
    n, first = (DAY, OLD) if daily else (WEEK, TUESDAY + OLD); g = game(now); t = g - (g - first) % n + n; return next(x for x in (t + 3600, t + 7200) if x - shift(x) == t)
