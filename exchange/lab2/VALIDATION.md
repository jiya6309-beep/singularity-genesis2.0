# Validation log

Validator: Nirav (@maybenirav) | Date: 2026-12-24 | Commit: `73a8f9d` (main after PR #6; `my_book.py` is unchanged by this PR)
Language and version: Python 3.12 (standard library only); Run command: inside `exchange/lab2`, `python my_book.py` and `python run_tests.py` (Windows PowerShell)

Write your prediction BEFORE you run each case.

| Case | My prediction | What the program printed | Pass/Fail |
|------|---------------|--------------------------|-----------|
| Ten events (main folder) | 14 lines, same as `expected.txt`. A, B, C, D rest. E buys 3 from B, then 3 from C, at 101. X C removes C's last 2. F market-buys 4 from A at 102 and expires 2. G rests at 99. H sells 6 to D, then 1 to G, at 99. X D is rejected (D is empty). G B 99 1 stays open. | 14 lines, all equal to `expected.txt`: `REST A 102 4` … `OPEN G B 99 1` | Pass |
| tests/empty | One market buy on an empty book: nothing to fill, so `EXPIRE J 3` only | `EXPIRE J 3` | Pass |
| tests/no_cross | Best bid 102 is below best ask 103, so no trade: both rest and stay open (`REST A 103 5`, `REST B 102 2`, `OPEN A S 103 5`, `OPEN B B 102 2`) | `REST A 103 5`, `REST B 102 2`, `OPEN A S 103 5`, `OPEN B B 102 2` | Pass |
| tests/fifo | At the same price 100, Z is before A. C buys 2 from Z (Z has 1 left). D buys 1 from Z, then 1 from A. Z and A are both finished. | `REST Z 100 3`, `REST A 100 1`, `FILL C Z 100 2`, `FILL D Z 100 1`, `FILL D A 100 1` | Pass |
| tests/levels | C sells 1 to the best buyer B at B's price 100 (the waiting order sets the price), then C rests 2 at 99. A stays open at 98. | `REST A 98 3`, `REST B 100 1`, `FILL C B 100 1`, `REST C 99 2`, `OPEN A B 98 3`, `OPEN C S 99 2` | Pass |
| tests/cancel | K rests 4 at 95, then cancels 4. Second X K is rejected (nothing left). X Q is rejected (unknown). K is used again as a sell: rejected (ID reused). | `REST K 95 4`, `CANCEL K 4`, `REJECT K`, `REJECT Q`, `REJECT K` | Pass |
| tests/sweep | C market-buys 4: 1 from A at 100, 2 from B at 103, 1 left expires. | `REST A 100 1`, `REST B 103 2`, `FILL C A 100 1`, `FILL C B 103 2`, `EXPIRE C 1` | Pass |
| tests/my_test (written by us) | Only a sell rests at 100. A market sell finds no buyer: it expires 3; A stays open. | `REST A 100 5`, `EXPIRE B 3`, `OPEN A S 100 5` | Pass |

Problems found, the fix commit, and the rerun:
None in `my_book.py`: `python run_tests.py` prints 8 PASS, and every case prints exactly the lines in its `expected.txt`.
Note: `run_tests.py` must be started from inside `exchange/lab2`, as the README says. Started from the repo root it stops with `FileNotFoundError: './expected.txt'` (relative folder path). No change made in this PR.

Not checked yet:
- Malformed rows, zero or negative quantities, non-integer prices (assumed well formed, per DESIGN.md).
- More than one stock.
- Messages over TCP (Week 2).

Signed: Nirav (@maybenirav)
