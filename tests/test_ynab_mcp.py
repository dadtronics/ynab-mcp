"""Offline tests: every tool runs against a fake YNAB API (made-up data, no token, no network).

Run: python3 -m unittest discover -s tests
"""
import json, os, subprocess, sys, unittest
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import ynab_mcp as y  # noqa: E402


def ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def cat(i, name, budgeted=0, activity=0, balance=0, goal_type=None, goal_target=None, under=None, pct=None):
    return {"id": i, "name": name, "deleted": False, "hidden": False, "budgeted": budgeted, "activity": activity,
            "balance": balance, "goal_type": goal_type, "goal_target": goal_target, "goal_under_funded": under,
            "goal_percentage_complete": pct, "goal_target_month": None}


def tx(i, d, amount, payee, cat_id, cat_name, approved=True, transfer=None, subs=None):
    return {"id": i, "date": d, "amount": amount, "payee_name": payee, "category_id": cat_id,
            "category_name": cat_name, "account_id": "a1", "account_name": "Checking", "approved": approved,
            "flag_color": None, "memo": None, "deleted": False, "transfer_account_id": transfer,
            "subtransactions": subs or []}


CATS = [cat("c1", "Groceries", 600000, -412330, 187670, "NEED", 600000, 0, 100),
        cat("c2", "Dining Out", 100000, -150000, -50000),
        cat("c3", "Streaming", 30000, -15990, 14010, "MF", 30000, 10000, 60),
        cat("c4", "Inflow: Ready to Assign"),
        cat("cc1", "Example Card", balance=300000)]
GROUPS = [{"id": "g1", "name": "Everyday", "deleted": False, "hidden": False, "categories": CATS[:3]},
          {"id": "g9", "name": "Credit Card Payments", "deleted": False, "hidden": False, "categories": [CATS[4]]},
          {"id": "g0", "name": "Internal Master Category", "deleted": False, "hidden": False, "categories": [CATS[3]]}]
ACCOUNTS = [
    {"id": "a1", "name": "Checking", "type": "checking", "on_budget": True, "balance": 5000000,
     "cleared_balance": 4900000, "deleted": False, "closed": False, "transfer_payee_id": "tp1"},
    {"id": "a2", "name": "Savings", "type": "savings", "on_budget": False, "balance": 10000000,
     "cleared_balance": 10000000, "deleted": False, "closed": False, "transfer_payee_id": "tp2"},
    {"id": "a3", "name": "Example Card", "type": "creditCard", "on_budget": True, "balance": -1200000,
     "cleared_balance": 0, "deleted": False, "closed": False, "transfer_payee_id": "tp3"},
    {"id": "a4", "name": "Car Loan", "type": "autoLoan", "on_budget": False, "balance": -15000000,
     "cleared_balance": 0, "deleted": False, "closed": False, "transfer_payee_id": "tp4",
     "debt_interest_rates": {"2024-01-01": 6500, "2025-06-01": 5900}, "debt_minimum_payments": {"2024-01-01": 350000}},
]
TXS = [tx(f"n{i}", ago(30 * i + 2), -15990, "StreamCo", "c3", "Streaming") for i in range(5)] + [
    tx("g1", ago(3), -120500, "Grocer", "c1", "Groceries", approved=False),
    tx("x1", ago(4), -30000, "Mystery", None, None),
    tx("p1", ago(5), 3000000, "Employer", "c4", "Inflow: Ready to Assign"),
    tx("t1", ago(6), -50000, "Transfer : Savings", None, None, transfer="a2"),
    tx("s1", ago(7), -80000, "Store", None, "Split", subs=[
        {"amount": -50000, "category_id": "c1", "category_name": "Groceries", "deleted": False},
        {"amount": -30000, "category_id": "c2", "category_name": "Dining Out", "deleted": False}]),
]
SCHEDULED = [{"id": "st1", "date_first": "2026-01-05", "date_next": (date.today() + timedelta(days=10)).isoformat(),
              "frequency": "monthly", "amount": -15990, "memo": None, "flag_color": None, "account_id": "a1",
              "account_name": "Checking", "payee_id": "p9", "payee_name": "StreamCo", "category_id": "c3",
              "category_name": "Streaming", "deleted": False},
             # a card payment YNAB stores on the card leg: +$35 into the card from Checking
             {"id": "st2", "date_first": "2026-01-05", "date_next": (date.today() + timedelta(days=20)).isoformat(),
              "frequency": "monthly", "amount": 35000, "memo": "Monthly Minimum", "flag_color": None,
              "account_id": "a3", "account_name": "Example Card", "payee_id": "tp1",
              "payee_name": "Transfer : Checking", "transfer_account_id": "a1", "category_id": None,
              "category_name": None, "deleted": False}]
PAYEES = [{"id": "p9", "name": "StreamCo", "transfer_account_id": None, "deleted": False},
          {"id": "p2", "name": "Grocer", "transfer_account_id": None, "deleted": False},
          {"id": "p3", "name": "GROCER #123", "transfer_account_id": None, "deleted": False},
          {"id": "p4", "name": "Old Payee", "transfer_account_id": None, "deleted": True},
          {"id": "tp2", "name": "Transfer : Savings", "transfer_account_id": "a2", "deleted": False}]
MONTH = {"month": date.today().replace(day=1).isoformat(), "to_be_budgeted": 25000, "income": 3000000,
         "budgeted": 730000, "activity": -578320, "age_of_money": 42, "categories": CATS}


class FakeAPI:
    def __init__(self):
        self.calls = []

    def __call__(self, method, path, body=None, cache=True):
        self.calls.append((method, path, body))
        if method == "POST" and path.endswith("/category_groups"):
            return {"category_group": {"id": "new-group-id", "name": body["category_group"]["name"]}}
        if method != "GET":
            return {}
        if path == "/budgets":
            return {"budgets": [{"id": "b1", "name": "Example Budget", "last_modified_on": "2026-01-01T00:00:00Z"}]}
        if path.endswith("/accounts"):
            return {"accounts": ACCOUNTS}
        if path.endswith("/categories"):
            return {"category_groups": GROUPS}
        if "/months/" in path and "/categories/" in path:
            return {"category": next(c for c in CATS if c["id"] == path.rsplit("/", 1)[1])}
        if "/months/" in path:
            return {"month": MONTH}
        if path.endswith("/payees"):
            return {"payees": PAYEES}
        if "/scheduled_transactions" in path:
            return {"scheduled_transactions": SCHEDULED}
        if "/transactions" in path:
            if "type=uncategorized" in path:
                return {"transactions": [t for t in TXS if not t["category_name"] and not t["transfer_account_id"]]}
            if "type=unapproved" in path:
                return {"transactions": [t for t in TXS if not t["approved"]]}
            return {"transactions": TXS}
        raise AssertionError(f"unexpected GET {path}")


class Tools(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.api = FakeAPI()
        self._real = y.api
        y.api = self.api
        y._pending.clear()
        self.tmp = tempfile.TemporaryDirectory()
        y.CHANGE_LOG = os.path.join(self.tmp.name, "changes.jsonl")
        y.DIRECT = False

    def tearDown(self):
        y.api = self._real
        y.DIRECT = False
        self.tmp.cleanup()

    def run_tool(self, tool, /, **args):
        return y.BY_NAME[tool][1](args)

    def staged_code(self, text):
        self.assertIn("STAGED, NOT APPLIED", text)
        return text.split("confirm with code ")[1].split(".")[0]

    def writes(self):
        return [c for c in self.api.calls if c[0] != "GET"]

    def test_overview(self):
        r = self.run_tool("overview")
        self.assertIn("Ready to Assign: $25.00", r)
        self.assertIn("Dining Out: available -$50.00", r)
        self.assertIn("Streaming: needs $10.00 more", r)

    def test_categories_grouped_and_complete(self):
        r = self.run_tool("categories")
        self.assertIn("5 categories in 3 groups (complete list", r)
        self.assertIn("\n## Everyday\nGroceries | $600.00", r)
        self.assertNotIn("Everyday / Groceries", r)

    def test_transactions_and_splits(self):
        r = self.run_tool("transactions", since=ago(200))
        self.assertIn("Groceries -$50.00 + Dining Out -$30.00", r)
        self.assertIn("| Transfer |", r)
        self.assertIn("UNAPPROVED", r)
        self.assertIn("id s1", self.run_tool("transactions", category="dining"))

    def test_spending_excludes_transfers_and_income(self):
        r = self.run_tool("spending", since=ago(60))
        self.assertIn("Groceries | -$170.50", r)  # 120.50 + 50 split line
        self.assertNotIn("Savings", r)
        self.assertIn("Income: $3,000.00", r)

    def test_recurring(self):
        r = self.run_tool("recurring")
        self.assertIn("StreamCo | typical -$15.99", r)
        self.assertNotIn("Grocer", r)

    def test_debts(self):
        r = self.run_tool("debts")
        self.assertIn("Total debt: $16,200.00", r)
        self.assertIn("Car Loan | autoLoan | $15,000.00 | 5.9% | $350.00", r)
        self.assertIn("carrying $900.00 not covered", r)

    def test_payoff_plan(self):
        r = self.run_tool("payoff_plan", extra_monthly=200, aprs={"example": 24.99})
        self.assertIn("avalanche", r)
        self.assertIn("Example Card paid off in month", r)
        self.assertIn("no minimum payment known", r)
        self.assertIn("no APR known", self.run_tool("payoff_plan"))

    def test_writes_are_only_staged(self):
        self.staged_code(self.run_tool("update_transactions", changes=[{"id": "x1", "category": "groceries", "approved": True}]))
        self.staged_code(self.run_tool("create_transaction", account="check", amount=-12.5, payee="Gas", category="Groceries"))
        self.staged_code(self.run_tool("assign", category="Dining", amount=50, mode="add"))
        self.staged_code(self.run_tool("move_money", from_category="Groceries", to_category="Dining Out", amount=50))
        self.staged_code(self.run_tool("create_category", name="Gifts", group="everyday", target_amount=50))
        self.staged_code(self.run_tool("update_category", category="Streaming", remove_target=True))
        self.staged_code(self.run_tool("create_category_group", name="Kids"))
        self.staged_code(self.run_tool("rename_category_group", group="every", new_name="Monthly"))
        self.staged_code(self.run_tool("transfer", from_account="Checking", to_account="Example Card", amount=300))
        self.staged_code(self.run_tool("create_account", name="HYSA", type="savings", balance=1000))
        self.assertEqual(self.writes(), [])

    def test_confirm_applies_once(self):
        code = self.staged_code(self.run_tool("assign", category="Dining", amount=50, mode="add"))
        self.assertIn("APPLIED", self.run_tool("confirm", code=code))
        self.assertEqual(self.writes(), [("PATCH", "/budgets/last-used/months/current/categories/c2",
                                          {"category": {"budgeted": 150000}})])
        with self.assertRaises(RuntimeError):
            self.run_tool("confirm", code=code)

    def test_move_money_two_patches(self):
        code = self.staged_code(self.run_tool("move_money", from_category="Groceries", to_category="Dining Out", amount=50))
        self.run_tool("confirm", code=code)
        self.assertEqual([c[2]["category"]["budgeted"] for c in self.writes()], [550000, 150000])

    def test_transfer_uses_transfer_payee(self):
        code = self.staged_code(self.run_tool("transfer", from_account="Checking", to_account="Example Card", amount=300))
        self.run_tool("confirm", code=code)
        body = self.writes()[0][2]["transaction"]
        self.assertEqual((body["account_id"], body["amount"], body["payee_id"]), ("a1", -300000, "tp3"))

    def test_group_slash_name_lookup(self):
        r = self.run_tool("update_category", category="Everyday / Dining Out", new_name="Restaurants")
        self.assertIn("Everyday / Dining Out: rename -> 'Restaurants'", r)
        self.assertIn("Example Card", self.run_tool("update_category", category="Credit Card Payments / Example Card",
                                                     note="pay in full"))

    def test_batch_create_with_new_group(self):
        r = self.run_tool("create_category", categories=[
            {"name": "Car Loan Payment", "group": "Loans", "target_amount": 350},
            {"name": "Student Loan", "group": "loans"},
            {"name": "Gifts", "group": "Everyday"}])
        self.assertIn("Create 3 categories and 1 new group(s): Loans", r)
        self.assertIn("'Student Loan' in Loans (NEW GROUP)", r)
        self.run_tool("confirm", code=self.staged_code(r))
        w = self.writes()
        self.assertEqual([c[1].rsplit("/", 1)[1] for c in w], ["category_groups", "categories", "categories", "categories"])
        self.assertEqual([c[2]["category"]["category_group_id"] for c in w[1:]], ["new-group-id", "new-group-id", "g1"])

    def test_batch_update_and_multi_confirm(self):
        r1 = self.run_tool("update_category", changes=[
            {"category": "Groceries", "target_amount": 650},
            {"category": "Streaming", "remove_target": True}])
        self.assertIn("Update 2 categories", r1)
        r2 = self.run_tool("assign", category="Dining", amount=50, mode="add")
        out = self.run_tool("confirm", codes=[self.staged_code(r1), self.staged_code(r2)])
        self.assertEqual(out.count("APPLIED"), 2)
        self.assertEqual(len(self.writes()), 3)

    def test_multi_confirm_checks_all_codes_first(self):
        code = self.staged_code(self.run_tool("assign", category="Dining", amount=50))
        with self.assertRaises(RuntimeError):
            self.run_tool("confirm", codes=[code, "bogus"])
        self.assertEqual(self.writes(), [])

    def test_payment_category_target_rules(self):
        # card payment: amount ok, frequency/mode refused before staging
        self.staged_code(self.run_tool("update_category", category="Example Card", target_amount=500))
        with self.assertRaisesRegex(RuntimeError, "credit card payment"):
            self.run_tool("update_category", category="Example Card", target_amount=500, target_frequency="monthly")
        # one bad item in a batch stops the whole batch from being staged
        with self.assertRaisesRegex(RuntimeError, "credit card payment"):
            self.run_tool("update_category", changes=[{"category": "Groceries", "target_amount": 650},
                                                      {"category": "Example Card", "target_mode": "refill"}])
        self.assertEqual(len(y._pending), 1)

    def test_target_combination_rules(self):
        for args, msg in [({"target_frequency": "monthly"}, "needs target_amount"),
                          ({"target_amount": 100, "target_frequency": "yearly"}, "needs target_date"),
                          ({"target_amount": 10, "target_frequency": "weekly", "target_date": "2027-01-01"}, "weekly"),
                          ({"target_mode": "refill"}, "only applies to plan-your-spending")]:
            with self.assertRaisesRegex(RuntimeError, msg):
                self.run_tool("update_category", category="Streaming", **args)
        self.staged_code(self.run_tool("update_category", category="Streaming", target_amount=20,
                                       target_frequency="monthly", target_mode="refill"))

    def test_direct_mode_applies_and_logs(self):
        y.DIRECT = True
        r = self.run_tool("assign", category="Dining", amount=50, mode="add")
        self.assertIn("APPLIED", r)
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(y._pending, {})
        log = self.run_tool("recent_changes")
        self.assertIn("Dining Out for current: $100.00 -> $150.00", log)
        self.assertNotIn("confirm", [t["name"] for t in y.tool_list()])
        with self.assertRaisesRegex(RuntimeError, "credit card payment"):  # rules still checked
            self.run_tool("update_category", category="Example Card", target_frequency="monthly", target_amount=5)

    def test_confirm_mode_logs_only_applied(self):
        code = self.staged_code(self.run_tool("move_money", from_category="Groceries", to_category="Dining Out", amount=5))
        self.assertIn("No changes", self.run_tool("recent_changes"))
        self.run_tool("confirm", code=code)
        self.assertIn("Move $5.00", self.run_tool("recent_changes"))

    def test_payees_list(self):
        r = self.run_tool("payees")
        self.assertIn("3 payees", r)
        self.assertNotIn("Transfer", r)
        self.assertNotIn("Old Payee", r)
        self.assertIn("2 payees matching 'grocer'", self.run_tool("payees", search="grocer"))

    def test_update_payees(self):
        r = self.run_tool("update_payees", changes=[{"payee": "GROCER #123", "new_name": "Grocer Downtown"},
                                                    {"payee": "streamco", "new_name": "Stream Co"}])
        self.assertIn("'GROCER #123' -> 'Grocer Downtown'", r)
        self.run_tool("confirm", code=self.staged_code(r))
        self.assertEqual(self.writes(), [("PATCH", "/budgets/last-used/payees/p3", {"payee": {"name": "Grocer Downtown"}}),
                                         ("PATCH", "/budgets/last-used/payees/p9", {"payee": {"name": "Stream Co"}})])
        self.staged_code(self.run_tool("update_payees", payee="p2", new_name="Grocery Store"))

    def test_update_payees_refusals(self):
        for args in ({"payee": "GROCER #123", "new_name": "grocer"},   # clash: can't merge via API
                     {"payee": "Transfer : Savings", "new_name": "X"},  # transfer payees are excluded
                     {"payee": "Grocer", "new_name": " "},
                     {}):
            with self.assertRaises(RuntimeError, msg=args):
                self.run_tool("update_payees", **args)

    def test_update_transaction_payee(self):
        r = self.run_tool("update_transactions", changes=[{"id": "x1", "payee": "grocer"},
                                                          {"id": "g1", "payee": "Brand New Shop"}])
        self.assertIn("payee Mystery -> Grocer", r)
        self.assertIn("Brand New Shop (NEW PAYEE)", r)
        self.run_tool("confirm", code=self.staged_code(r))
        body = self.writes()[0][2]["transactions"]
        self.assertEqual(body[0], {"id": "x1", "payee_id": "p2"})
        self.assertEqual(body[1], {"id": "g1", "payee_id": None, "payee_name": "Brand New Shop"})
        with self.assertRaises(RuntimeError):
            self.run_tool("update_transactions", changes=[{"id": "t1", "payee": "Grocer"}])

    def test_scheduled_create_update_delete(self):
        self.assertIn("id st1", self.run_tool("scheduled"))
        soon = (date.today() + timedelta(days=3)).isoformat()
        r = self.run_tool("create_scheduled", account="Checking", date=soon, amount=-120, payee="Power Co",
                          category="Groceries")
        self.assertIn(f"monthly starting {soon} | -$120.00 | Power Co | Groceries | Checking", r)
        self.run_tool("confirm", code=self.staged_code(r))
        body = self.writes()[-1][2]["scheduled_transaction"]
        self.assertEqual((body["payee_name"], body["amount"], body["frequency"]), ("Power Co", -120000, "monthly"))
        self.assertNotIn("payee_id", body)

        r = self.run_tool("create_scheduled", account="Checking", date=soon, amount=-300, to_account="Example Card",
                          frequency="everyOtherWeek")
        self.run_tool("confirm", code=self.staged_code(r))
        self.assertEqual(self.writes()[-1][2]["scheduled_transaction"]["payee_id"], "tp3")
        self.assertEqual(self.writes()[-1][2]["scheduled_transaction"]["amount"], -300000)
        # positive amount with to_account must still be money leaving Checking (this went the wrong way in real use)
        r = self.run_tool("create_scheduled", account="Checking", date=soon, amount=758, to_account="Example Card")
        self.assertIn("-$758.00 | Transfer : Example Card | (transfer) | Checking", r)
        self.run_tool("confirm", code=self.staged_code(r))
        self.assertEqual(self.writes()[-1][2]["scheduled_transaction"]["amount"], -758000)

        r = self.run_tool("update_scheduled", scheduled="streamco", amount=-17.99)
        self.assertIn("before: monthly", r)
        self.assertIn("after:  monthly", r)
        self.run_tool("confirm", code=self.staged_code(r))
        m, path, body = self.writes()[-1]
        self.assertEqual((m, path.rsplit("/", 1)[1]), ("PUT", "st1"))
        self.assertEqual((body["scheduled_transaction"]["amount"], body["scheduled_transaction"]["payee_id"],
                          body["scheduled_transaction"]["category_id"]), (-17990, "p9", "c3"))

        r = self.run_tool("delete_scheduled", scheduled="st1")
        self.run_tool("confirm", code=self.staged_code(r))
        self.assertEqual(self.writes()[-1][:2], ("DELETE", "/budgets/last-used/scheduled_transactions/st1"))

    def test_update_scheduled_transfer_keeps_direction(self):
        # date-only / amount-only edits of a card-side transfer must not flip a payment into a charge
        later = (date.today() + timedelta(days=12)).isoformat()
        for args, want in [({"date": later}, 35000), ({"amount": 40}, 40000), ({"amount": -40}, 40000)]:
            r = self.run_tool("update_scheduled", scheduled="st2", **args)
            self.run_tool("confirm", code=self.staged_code(r))
            self.assertEqual(self.writes()[-1][2]["scheduled_transaction"]["amount"], want, args)
        # explicit account + to_account still re-anchors it as an outflow from account
        r = self.run_tool("update_scheduled", scheduled="st2", account="Checking", to_account="Example Card", amount=35)
        self.assertIn("-$35.00 | Transfer : Example Card | (transfer) | Checking", r)
        self.run_tool("confirm", code=self.staged_code(r))
        body = self.writes()[-1][2]["scheduled_transaction"]
        self.assertEqual((body["account_id"], body["payee_id"], body["amount"]), ("a1", "tp3", -35000))

    def test_scheduled_refusals(self):
        for args, msg in [({"date": "2020-01-01"}, "today or later"),
                          ({"date": (date.today() + timedelta(days=1)).isoformat(), "category": "Credit Card Payments / Example Card"}, "credit card payment"),
                          ({"date": (date.today() + timedelta(days=1)).isoformat(), "frequency": "fortnightly"}, "frequency must be")]:
            with self.assertRaisesRegex(RuntimeError, msg):
                self.run_tool("create_scheduled", account="Checking", amount=-5, **args)

    def test_refusals(self):
        for tool, args in [("update_transactions", {"changes": [{"id": "s1", "category": "Groceries"}]}),
                           ("create_category", {"name": "Groceries", "group": "everyday"}),
                           ("create_category", {"name": "X", "group": "Credit Card Payments"}),
                           ("move_money", {"from_category": "Groceries", "to_category": "Dining", "amount": -5}),
                           ("confirm", {"code": "nope"})]:
            with self.assertRaises(RuntimeError, msg=tool):
                self.run_tool(tool, **args)


class Protocol(unittest.TestCase):
    def test_stdio(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "confirm", "arguments": {"code": "x"}}}]
        env = {**os.environ, "YNAB_TOKEN": "test"}
        p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "ynab_mcp.py")], env=env, text=True,
                           input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, timeout=30)
        out = [json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual(out[0]["result"]["serverInfo"]["name"], "ynab")
        self.assertEqual(len(out[1]["result"]["tools"]), len(y.TOOLS))
        self.assertIn("STAGE", out[0]["result"]["instructions"])
        self.assertTrue(out[2]["result"]["isError"])

    def test_stdio_direct(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
        p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "ynab_mcp.py"), "--direct"], text=True,
                           input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, timeout=30,
                           env={**os.environ, "YNAB_TOKEN": "test"})
        out = [json.loads(l) for l in p.stdout.splitlines()]
        self.assertIn("IMMEDIATELY", out[0]["result"]["instructions"])
        self.assertEqual(len(out[1]["result"]["tools"]), len(y.TOOLS) - 1)


if __name__ == "__main__":
    unittest.main()
