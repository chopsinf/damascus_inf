# SPDX-License-Identifier: GPL-2.0-or-later
"""What an address, a code or a folder of a person looks like, whoever's it is. Used by checkzip.py (zips that leave this PC), report.py (a tester's report) and reports.py (what comes in)."""
import re
SOMEONE = rb'(?!someone\b)'
SHAPES = [('an address in a home network', re.compile(rb'(?<![\d.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])')), ('a mail address', re.compile(rb'\b[\w.+-]+@(?:gmail|googlemail|outlook|hotmail|live|gmx|web|yahoo|icloud|proton|protonmail)\.\w+')),
          ('a folder of the user', re.compile(rb'(?:[Cc]:[/\\]+|/c/)[Uu]sers[/\\]+' + SOMEONE + rb'\w+')), ('an address of a tunnel', re.compile(rb'\b[\w-]+(?:\.[\w-]+)*\.(?:ply\.gg|playit\.gg|joinmc\.link|ngrok\.io)\b')), ('a join code', re.compile(rb'\b[A-HJ-NP-Z2-9]{5}(?:-[A-HJ-NP-Z2-9]{5}){3}\b')),
          ('a key or token', re.compile(rb'gh[pousr]_\w{30,}|github_pat_\w{20,}|sk-[\w-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY|secret[_-]key\s*[=:]\s*["\']?[0-9a-fA-F]{16,}'))]
