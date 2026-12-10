# The independent reviews

Seven reviews of this code, each by a fresh instance of a second AI model that had seen none of the work and
was told to distrust it. Each wrote its findings and the scripts that reproduce them. They are copied here
from the development tree with local paths, the machine's name, a notification address and a few project
names replaced. Nothing else in them was changed, including the findings
that later turned out wrong. Commit names refer to the development history (see docs/AUDIT-0.3.md).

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
