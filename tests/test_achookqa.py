import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from achookqa.memory import Memory, Flow, Bug, signature  # noqa: E402
from achookqa.explore import explore, run_flow, report  # noqa: E402

TODAY = date(2026, 12, 20)


class FakePage:
    """Stands in for a Playwright page: a dict of url -> page text, and selectors that may be missing."""

    def __init__(self, pages, broken=()):
        self.pages, self.broken, self.url, self.shots = pages, set(broken), "", []

    def goto(self, url):
        self.url = url

    def click(self, selector):
        if selector in self.broken:
            raise TimeoutError(f"Timeout waiting for {selector}")

    def fill(self, selector, value):
        self.click(selector)

    def content(self):
        return self.pages.get(self.url, "")

    def screenshot(self, path, full_page):
        Path(path).write_bytes(b"png")
        self.shots.append(path)


class MemoryTest(unittest.TestCase):
    def test_example_memory_loads(self):
        memory = Memory.load(ROOT / "examples" / "memory.json")
        self.assertEqual(memory.app, "example-store")
        self.assertEqual(len(memory.flows), 2)

    def test_plan_puts_brittle_recent_flows_first(self):
        memory = Memory(app="shop", flows=[
            Flow("checkout", runs=40, failures=8, last_failure="2026-12-15"),
            Flow("invite teammate", runs=40, failures=1, last_failure="2026-09-01"),
            Flow("search", runs=40, failures=0),
        ])
        order = [name for name, _ in memory.plan(["search", "invite teammate", "checkout"], TODAY)]
        self.assertEqual(order, ["checkout", "invite teammate", "search"])

    def test_untested_flows_get_a_look(self):
        memory = Memory(app="shop", flows=[Flow("search", runs=50, failures=0)])
        order = [name for name, _ in memory.plan(["search", "new export page"], TODAY)]
        self.assertEqual(order[0], "new export page")

    def test_recurring_bugs_raise_a_flows_priority(self):
        memory = Memory(app="shop", flows=[Flow("a", runs=10, failures=1), Flow("b", runs=10, failures=1)],
                        recurring_bugs=[Bug("cart total wrong", seen=3, flows=["b"])])
        self.assertEqual(memory.plan(["a", "b"], TODAY)[0][0], "b")

    def test_same_bug_with_different_numbers_is_recognised(self):
        self.assertEqual(signature("Order 1043 total is 59.99 not 53.99"),
                         signature("order 2211 total is 12.00 not 10.80"))
        memory = Memory(app="shop")
        memory.record("checkout", ok=False, today=TODAY, bug="Order 1043 total ignores coupon")
        memory.record("checkout", ok=False, today=TODAY, bug="Order 2211 total ignores coupon")
        self.assertEqual(len(memory.recurring_bugs), 1)
        self.assertEqual(memory.recurring_bugs[0].seen, 2)

    def test_record_updates_counts_and_risk(self):
        memory = Memory(app="shop")
        memory.record("login", ok=True, today=TODAY)
        memory.record("login", ok=False, today=TODAY, bug="500 on submit")
        flow = memory.flow("login")
        self.assertEqual((flow.runs, flow.failures, flow.last_failure), (2, 1, "2026-12-20"))
        self.assertEqual(flow.risk, "high")

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            memory = Memory(app="shop", roles=["customer"])
            memory.record("login", ok=False, today=TODAY, bug="500 on submit")
            memory.save(path)
            again = Memory.load(path)
            self.assertEqual(again.flow("login").failures, 1)
            self.assertEqual(again.recurring_bugs[0].signature, "500 on submit")


class ExploreTest(unittest.TestCase):
    FLOWS = [
        {"name": "checkout", "role": "guest", "steps": [
            {"goto": "/cart"}, {"click": "text=Checkout"}, {"expect_text": "Order confirmed"}]},
        {"name": "search", "role": "guest", "steps": [
            {"goto": "/"}, {"fill": "#q", "value": "mug"}, {"expect_text": "results"}]},
    ]

    def test_broken_flow_becomes_a_finding_with_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = FakePage({"https://shop.test/cart": "Your cart", "https://shop.test/": "12 results"})
            finding = run_flow(page, self.FLOWS[0], "https://shop.test", Path(tmp))
            self.assertEqual(finding.failed_step, 3)
            self.assertIn("Order confirmed", finding.error)
            self.assertTrue(Path(finding.screenshot).exists())

    def test_explore_runs_riskiest_first_and_learns(self):
        visited = []

        class Recording(FakePage):
            def goto(self, url):
                visited.append(url)
                super().goto(url)

        memory = Memory(app="shop", flows=[Flow("checkout", runs=5, failures=3, last_failure="2026-12-19"),
                                           Flow("search", runs=5, failures=0)])
        pages = {"https://shop.test/cart": "Order confirmed", "https://shop.test/": "no hits"}
        with tempfile.TemporaryDirectory() as tmp:
            findings = explore("https://shop.test", self.FLOWS, memory, Path(tmp), {},
                               new_page=lambda: Recording(pages))
        self.assertEqual(visited[0], "https://shop.test/cart")        # checkout explored first
        self.assertEqual([f.flow for f in findings], ["search"])
        self.assertEqual(memory.flow("search").failures, 1)
        self.assertIn("## search (guest)", report(findings, memory))


if __name__ == "__main__":
    unittest.main()
