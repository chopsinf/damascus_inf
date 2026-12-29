# SPDX-License-Identifier: GPL-2.0-or-later
"""server/d1server.py on a computer where nobody plays: the same server, except that the host does not count as a player (D1_NO_GAME: server/near.py, lineup.py there(); otherwise every match would wait for one more), and what the party searches is what the friends in it search. Started by mac/host.py."""
import os, runpy, sys; os.environ["D1_NO_GAME"] = "1"
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')
sys.argv = [os.path.join(S, 'd1server.py'), *sys.argv[1:]]; runpy.run_path(sys.argv[0], run_name='__main__')
