"""The reset is at noon in Central Europe, winter and summer, every week of ten years: resetstest.py"""
import sys, os, time, calendar; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')); import resets as r
at = lambda *a: calendar.timegm((*a, 0)); bad = []
def want(what, x, y): x == y or bad.append(f'{what}: {x}, not {y}')
want('clocks changed', [(time.gmtime(r.sunday(y, 3))[:4], time.gmtime(r.sunday(y, 10))[:4]) for y in (2026, 2027)], [((2026, 3, 29, 1), (2026, 10, 25, 1)), ((2027, 3, 28, 1), (2027, 10, 31, 1))])
want('winter, the user\'s Tuesday', r.after(at(2026, 12, 28, 16, 0)), at(2026, 12, 29, 11, 0)); want('summer', r.after(at(2027, 7, 1, 0, 0)), at(2027, 7, 6, 10, 0)); want('this weekend\'s cards', r.week(at(2026, 12, 28, 16, 0)), 2973)
want('over the change in spring', r.after(at(2027, 3, 24, 0, 0)), at(2027, 3, 30, 10, 0)); want('in autumn', r.after(at(2027, 10, 27, 0, 0)), at(2027, 11, 2, 11, 0)); want('every day', r.after(at(2026, 12, 28, 10, 59), True), at(2026, 12, 28, 11, 0)); want('the day after', r.after(at(2026, 12, 28, 11, 0), True), at(2026, 12, 29, 11, 0))
t = at(2026, 12, 28, 16, 0)
for _ in range(530):
    n = r.after(t); u = time.gmtime(n); want('a Tuesday', u.tm_wday, 1); want('new at that second', (r.week(n) - r.week(n - 1), r.day(n) - r.day(n - 1)), (1, 1)); want('the game\'s clock', time.gmtime(r.game(n))[3:6], (9, 0, 0)); t = n
d = r.day(t0 := at(2027, 1, 1, 0, 0)); [want('days never go back', r.day(t0 + h * 1800) >= r.day(t0 + h * 1800 - 1800), True) for h in range(1, 17520)]
r.AHEAD = 7 * r.DAY; want('the test clock, a week ahead', r.week() - r.week(time.time()), 1); r.AHEAD = 0.0      # D1_AHEAD
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.environ['D1_CLOCK'] = '1'; import bap, tempfile; x = 1798542000      # the reset of 29 Dec 2026: before it, after it and in the weeks to come the game gets the true date, and with it the flag every list of the Crucible page goes by
for t in (x - 1, x + 1, x + 7 * r.DAY + 300, x + 14 * r.DAY + 300):
    r.AHEAD = t - time.time()
    for m in (503, 205): p = bap.world(m, [*bap.FLAGS, *range(9000, 9100)]); want(f'the date in {m}', bap.date(p), time.strftime('%a %Y-%m-%d %H:%M', time.gmtime(r.game(t)))); want(f'Control\'s flag in {m}', f'1{5810 ^ 0x8000:016b}111' in ''.join(f'{b:08b}' for b in p), True)
r.AHEAD = 0.0
print('resets test: pass' if not bad else '\n'.join(bad[:9]) + '\nresets test: FAIL')
