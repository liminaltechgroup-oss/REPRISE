# The independent reviews

Seven reviews of this code, each by a fresh instance of a second AI model that had seen none of the work and
was told to distrust it. Each wrote its findings and the scripts that reproduce them. They are copied here
from the development tree with local paths, the machine's name, a notification address and a few project
names replaced. Nothing else in them was changed, including the findings that later turned out wrong, with
two exceptions, both in the reproduction scripts, which were written for the development tree's layout
(docs/AUDIT-0.3.md, Z1 and Z13):

- each one that finds the repository from its own location now goes one folder further up;
- the 14 that keep temporary files did so in a `review/` folder at the top of the development tree; they
  now use `docs/reviews/passN/scratch/` (ignored by git), create it first, and stop if they cannot.

Commit names refer to the development history (see docs/AUDIT-0.3.md). The reviews also name a few files
that are not in this repository: a build plan, and development helper scripts under scripts/dev/ (dispatch,
pickup, step, fix and similar).

Some scripts cannot be run as they stand here:

- `pass3/probes/a1_count_rule_vs_bcf444e.py` compares with commit bcf444e of the development history, which
  this repository does not have.
- `pass6/probes/x_prefetch_order_in_real_history.py` needs a history.db file as its argument (for example
  `demo/state/history.db` after a demo run).
- `probes/p1_window_breach.py` reproduces a defect that is fixed: on the current code it finds no failing
  case and stops with an IndexError. Other scripts of fixed findings may likewise report nothing.

| Folder | Review | Read |
|---|---|---|
| `.` (REVIEW.md) | first | the whole repository |
| `pass2/` | second | the first round of fixes, and the whole |
| `pass3/` | third | the second round, and the whole |
| `pass4/` | fourth | the third round, and the whole; this document hardest |
| `pass5/` | fifth | the fourth round's fixes only |
| `pass6/` | sixth | the fifth round's fixes only |
| `pass7/` | seventh | the sixth round's fixes only |

Each folder's `probes/` holds that reviewer's reproduction scripts. Run them from the repository root, as
each review says. Some need Docker, or a demo station made with `bash scripts/dev/make_demo.sh`.
