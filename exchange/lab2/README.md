# Order book
Owner: Jiya Chaudhary | Validator: Nirav Bagada
Language and version: Python 3.14.7
Run from this folder: `python my_book.py`
Input: orders.txt, one row per event (L, M or X), in arrival order
Output: REST, FILL, EXPIRE, CANCEL, REJECT lines, then OPEN for every order left
Tests: `python run_tests.py` runs all 8 cases and should print 8 PASS
Limits: one stock, whole-rupee prices, positive whole-share quantities, well-formed rows only
Design: see DESIGN.md | Checks: see VALIDATION.md