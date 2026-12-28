"""Tests for the backtester (Backtester spec v1, rules R1-R12).

Run from the repo root:

    python -m unittest discover -s backtester/tests -v

Every expected number is written out by hand in the test comments.
"""

import csv
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BACKTESTER = os.path.abspath(os.path.join(HERE, "..", "main.py"))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PRICE_HEADER = ["date", "ticker", "open", "high", "low", "close", "volume"]
WEIGHT_HEADER = ["date", "ticker", "weight"]


def pr(date, ticker, open_, close, volume=1000):
    """One prices row; high/low are set around open and close."""
    return [date, ticker, open_, max(open_, close), min(open_, close), close, volume]


def write_csv(path, header, rows, bom=False, crlf=False):
    encoding = "utf-8-sig" if bom else "utf-8"
    ending = "\r\n" if crlf else "\n"
    with open(path, "w", newline="", encoding=encoding) as file:
        writer = csv.writer(file, lineterminator=ending)
        writer.writerow(header)
        writer.writerows(rows)


def run_case(prices, weights, cash="1000", cost="0", bom_crlf=False):
    """Run backtester/main.py on the given rows and return (header, [(date, equity)])."""
    with tempfile.TemporaryDirectory() as tmp:
        prices_path = os.path.join(tmp, "prices.csv")
        weights_path = os.path.join(tmp, "weights.csv")
        out_path = os.path.join(tmp, "equity.csv")
        write_csv(prices_path, PRICE_HEADER, prices, bom=bom_crlf, crlf=bom_crlf)
        write_csv(weights_path, WEIGHT_HEADER, weights, bom=bom_crlf, crlf=bom_crlf)
        subprocess.run(
            [sys.executable, BACKTESTER, "--prices", prices_path, "--weights",
             weights_path, "--cash", str(cash), "--cost", str(cost), "--out", out_path],
            check=True, capture_output=True, text=True, cwd=REPO_ROOT,
        )
        with open(out_path, newline="", encoding="utf-8-sig") as file:
            reader = csv.reader(file)
            header = next(reader)
            rows = [(row[0], float(row[1])) for row in reader if row]
        return header, rows


class BacktesterTests(unittest.TestCase):
    def assert_rows(self, got, expected):
        """Dates must match exactly; equity within 1e-9 relative."""
        self.assertEqual([d for d, _ in got], [d for d, _ in expected])
        for (date, value), (_, want) in zip(got, expected):
            self.assertLessEqual(abs(value - want), 1e-9 * max(1.0, abs(want)),
                                 f"{date}: got {value}, want {want}")

    # --- basic accounting (BT-01 style) -------------------------------------

    def test_01_single_stock_weight_one_no_cost(self):
        prices = [pr("2021-01-04", "A", 100, 110), pr("2021-01-05", "A", 120, 130)]
        weights = [["2020-12-31", "A", 1]]
        header, rows = run_case(prices, weights)
        self.assertEqual(header, ["date", "equity"])
        # Day 1 open 100: 10 shares. Day 1 close 110 -> 1100. Day 2 close 130 -> 1300.
        self.assert_rows(rows, [("2021-01-04", 1100.0), ("2021-01-05", 1300.0)])

    def test_02_header_only_weights_flat_cash(self):
        prices = [pr("2021-01-04", "A", 100, 110), pr("2021-01-05", "A", 120, 130)]
        _, rows = run_case(prices, [], cash="1234.56", cost="0.001")
        # No weights rows: no rebalance date, no trade, equity = cash every day.
        self.assert_rows(rows, [("2021-01-04", 1234.56), ("2021-01-05", 1234.56)])

    def test_03_cost_on_buy_and_sell(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-05", "A", 100, 100)]
        weights = [["2020-12-31", "A", 0.5], ["2021-01-04", "A", 0]]
        _, rows = run_case(prices, weights, cash="1000", cost="0.001")
        # Day 1: buy 5 shares (500), cost 0.5 -> cash 499.5, equity 999.5.
        # Day 2: sell 5 shares (500), cost 0.5 -> cash 999.0, equity 999.0.
        self.assert_rows(rows, [("2021-01-04", 999.5), ("2021-01-05", 999.0)])

    # --- execution time: next open, no look-ahead (BT-04, BT-05) ------------

    def test_04_trade_at_next_open_not_signal_close(self):
        prices = [pr("2021-01-04", "A", 100, 150), pr("2021-01-05", "A", 155, 160)]
        weights = [["2021-01-04", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # Weights dated day 1 execute at day 2 open 155: 1000/155 shares.
        # Day 1 equity stays at cash 1000 (no look-ahead); day 2: 1000/155*160.
        self.assert_rows(rows, [("2021-01-04", 1000.0),
                                ("2021-01-05", 1000.0 / 155.0 * 160.0)])

    def test_05_buy_at_first_open_captures_first_day(self):
        prices = [pr("2021-01-04", "A", 100, 150), pr("2021-01-05", "A", 155, 160)]
        weights = [["2020-12-31", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # Weights before the first price date execute at the first open 100:
        # 10 shares -> day 1 close 150: 1500; day 2 close 160: 1600.
        self.assert_rows(rows, [("2021-01-04", 1500.0), ("2021-01-05", 1600.0)])

    def test_06_weights_on_or_after_last_date_never_execute(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-05", "A", 100, 120)]
        weights = [["2021-01-05", "A", 1], ["2021-01-06", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # R8: weights dated on the last price date or later have no next open.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1000.0)])

    # --- full target replacement and drift (BT-07, BT-08) -------------------

    def test_07_absent_holding_is_sold(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 50, 50),
                  pr("2021-01-05", "A", 100, 110), pr("2021-01-05", "B", 50, 50)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5],
                   ["2021-01-04", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # Day 1: 5 A + 10 B, cash 0, equity 1000.
        # Day 2 open: V=1000 -> A 10 shares (buy 5), B absent -> sell 10. cash 0.
        # Day 2 close: 10*110 = 1100. (Keeping B would give 1050.)
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1100.0)])

    def test_08_no_trade_between_rebalances(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 50, 50),
                  pr("2021-01-05", "A", 100, 200), pr("2021-01-05", "B", 50, 25),
                  pr("2021-01-06", "A", 200, 200), pr("2021-01-06", "B", 25, 25)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # 5 A and 10 B held through day 3 (no new weights date).
        # Day 1: 500+500=1000. Day 2: 5*200 + 10*25 = 1250.
        # Day 3: prices unchanged from day 2 close -> 1250.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1250.0),
                                ("2021-01-06", 1250.0)])

    def test_09_target_size_uses_drifted_value_at_open(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 100, 100),
                  pr("2021-01-05", "A", 200, 180), pr("2021-01-05", "B", 100, 120)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5],
                   ["2021-01-04", "A", 0.5], ["2021-01-04", "B", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # Day 1: 5 A + 5 B, cash 0, equity 1000.
        # Day 2 open: V = 5*200 + 5*100 = 1500 (drifted). Targets: A 0.5*1500/200 = 3.75,
        # B 0.5*1500/100 = 7.5. Close: 3.75*180 + 7.5*120 = 675 + 900 = 1575.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1575.0)])

    # --- missing rows: R7 and R10 (BT-06, BT-09) ----------------------------

    def test_10_ticker_missing_on_exec_date_left_out_of_v_and_marked_last_close(self):
        prices = [
            pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 100, 100),
            pr("2021-01-05", "A", 200, 150),                       # B has no row today
            pr("2021-01-06", "A", 150, 150), pr("2021-01-06", "B", 100, 100),
        ]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5],
                   ["2021-01-04", "A", 0.5], ["2021-01-04", "B", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # Day 1: 5 A + 5 B, cash 0, equity 1000.
        # Day 2 open: V = 0 + 5*200 = 1000 (B left out, R4+R7). A target 0.5*1000/200 = 2.5
        # shares -> sell 2.5, cash 500. B has no row: not traded, keeps 5 shares.
        # Day 2 close: 500 + 2.5*150 + 5*100 = 1375.
        # Day 3: no weights, no trades; B row is back, marked at its close 100: 1375.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1375.0),
                                ("2021-01-06", 1375.0)])

    def test_11_missing_row_marked_at_last_known_close(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 100, 100),
                  pr("2021-01-05", "A", 100, 120)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # R10: day 2 B has no row -> marked at its last close 100.
        # 5*120 + 5*100 = 1100.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1100.0)])

    # --- weights dates (R9, clarified cases) --------------------------------

    def test_12_weights_on_non_trading_date_executes_next_open(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-06", "A", 120, 130)]
        weights = [["2021-01-05", "A", 1]]  # 2021-01-05 is not a trading date in prices
        _, rows = run_case(prices, weights, cost="0")
        # Executes at the next trading open after 5 Jan: 6 Jan open 120.
        self.assert_rows(rows, [("2021-01-04", 1000.0),
                                ("2021-01-06", 1000.0 / 120.0 * 130.0)])

    def test_13_weights_before_first_price_date_execute_first_open(self):
        prices = [pr("2021-01-04", "A", 50, 60)]
        weights = [["2020-01-01", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # First open 50: 20 shares, close 60 -> 1200.
        self.assert_rows(rows, [("2021-01-04", 1200.0)])

    def test_14_only_latest_weights_date_before_same_open_executes(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-05", "A", 100, 110)]
        weights = [["2020-12-31", "A", 0.25], ["2021-01-01", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # Both dates fall before the first open; the later one (A=1) wins.
        # If A=0.25 had run, day 2 would be 750 + 2.5*110 = 1025 instead of 1100.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1100.0)])

    # --- cash, weights and share sizing (BT-10, BT-11, R6, R12) -------------

    def test_15_residual_cash_is_kept(self):
        prices = [pr("2021-01-04", "A", 100, 110)]
        weights = [["2020-12-31", "A", 0.25]]
        _, rows = run_case(prices, weights, cost="0")
        # 2.5 shares (250) + 750 cash; close 110 -> 750 + 275 = 1025.
        self.assert_rows(rows, [("2021-01-04", 1025.0)])

    def test_16_fractional_shares_allowed(self):
        prices = [pr("2021-01-04", "A", 300, 330)]
        weights = [["2020-12-31", "A", 1]]
        _, rows = run_case(prices, weights, cost="0")
        # 1000/300 shares; close 330 -> 1100.
        self.assert_rows(rows, [("2021-01-04", 1100.0)])

    def test_17_target_ticker_without_price_row_is_not_traded(self):
        prices = [pr("2021-01-04", "A", 100, 110)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "ZZZ", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # V = 1000. A gets 5 shares (500); ZZZ has no row (R7) so 500 stays in cash.
        # Close 110 -> 500 + 550 = 1050.
        self.assert_rows(rows, [("2021-01-04", 1050.0)])

    def test_18_cash_dips_only_by_costs(self):
        prices = [pr("2021-01-04", "A", 100, 100)]
        weights = [["2020-12-31", "A", 1]]
        _, rows = run_case(prices, weights, cash="1000", cost="0.001")
        # 10 shares, trade 1000, cost 1.0 -> cash -1.0 (R12: no rescale), equity 999.0.
        self.assert_rows(rows, [("2021-01-04", 999.0)])

    def test_19_zero_weight_row_does_not_buy(self):
        prices = [pr("2021-01-04", "A", 100, 110)]
        weights = [["2020-12-31", "A", 0]]
        _, rows = run_case(prices, weights, cost="0.01")
        self.assert_rows(rows, [("2021-01-04", 1000.0)])

    def test_20_target_equal_to_holding_trades_nothing(self):
        prices = [pr("2021-01-04", "A", 100, 100), pr("2021-01-04", "B", 50, 50),
                  pr("2021-01-05", "A", 100, 100), pr("2021-01-05", "B", 50, 50)]
        weights = [["2020-12-31", "A", 0.5], ["2020-12-31", "B", 0.5],
                   ["2021-01-04", "A", 0.5], ["2021-01-04", "B", 0.5]]
        _, rows = run_case(prices, weights, cost="0")
        # Day 2 open: V = 1000, targets 5 A and 10 B = current holdings -> R6:
        # no trade, no cost. Equity stays 1000 on both days.
        self.assert_rows(rows, [("2021-01-04", 1000.0), ("2021-01-05", 1000.0)])

    # --- input format (R11: order, BOM, CRLF) -------------------------------

    def test_21_bom_crlf_and_unsorted_rows(self):
        prices = [pr("2021-01-05", "A", 120, 130), pr("2021-01-04", "A", 100, 110)]
        weights = [["2020-12-31", "A", 1]]
        _, rows = run_case(prices, weights, cost="0", bom_crlf=True)
        # Same answer as test_01: BOM, Windows line endings and row order ignored.
        self.assert_rows(rows, [("2021-01-04", 1100.0), ("2021-01-05", 1300.0)])


if __name__ == "__main__":
    unittest.main()
