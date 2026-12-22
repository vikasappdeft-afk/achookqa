"""Explore flows in a real browser, riskiest first, and keep evidence for every finding.

A flow is a list of steps a person would take:

    {"name": "checkout with saved card", "role": "customer", "steps": [
        {"goto": "/cart"},
        {"click": "text=Checkout"},
        {"fill": "#coupon", "value": "SAVE10"},
        {"expect_text": "Order confirmed"}
    ]}

Usage:
    python -m achookqa.explore --base-url https://staging.example.com --flows flows.json --memory memory.json

Role credentials come from environment variables QA_<ROLE>_EMAIL and QA_<ROLE>_PASSWORD.
Requires Playwright: pip install playwright && playwright install chromium
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path

from .memory import Memory


@dataclass
class Finding:
    flow: str
    role: str
    failed_step: int
    step: dict
    error: str
    screenshot: str | None
    expected: str


def run_flow(page, flow: dict, base_url: str, evidence: Path) -> Finding | None:
    """Run one flow on a Playwright-like page. Returns a Finding if it broke, else None."""
    for i, step in enumerate(flow["steps"]):
        try:
            if "goto" in step:
                page.goto(base_url.rstrip("/") + step["goto"])
            elif "click" in step:
                page.click(step["click"])
            elif "fill" in step:
                page.fill(step["fill"], step["value"])
            elif "expect_text" in step:
                if step["expect_text"] not in page.content():
                    raise AssertionError(f"expected to see {step['expect_text']!r}")
            else:
                raise ValueError(f"unknown step {step}")
        except Exception as exc:
            shot = evidence / f"{slug(flow['name'])}-step{i + 1}.png"
            try:
                page.screenshot(path=str(shot), full_page=True)
            except Exception:
                shot = None
            return Finding(flow["name"], flow.get("role", "guest"), i + 1, step, str(exc).splitlines()[0],
                           str(shot) if shot else None, step.get("expect_text", "the step to succeed"))
    return None


def sign_in(page, base_url: str, role: str, login: dict) -> None:
    email = os.environ.get(f"QA_{role.upper().replace('-', '_')}_EMAIL")
    password = os.environ.get(f"QA_{role.upper().replace('-', '_')}_PASSWORD")
    if not (email and password):
        raise RuntimeError(f"no test account for role {role!r}")
    page.goto(base_url.rstrip("/") + login.get("path", "/login"))
    page.fill(login.get("email", "input[type=email]"), email)
    page.fill(login.get("password", "input[type=password]"), password)
    page.click(login.get("submit", "button[type=submit]"))


def explore(base_url: str, flows: list[dict], memory: Memory, evidence: Path, login: dict,
            new_page) -> list[Finding]:
    evidence.mkdir(parents=True, exist_ok=True)
    by_name = {f["name"]: f for f in flows}
    findings = []
    for name, score in memory.plan(list(by_name)):
        flow = by_name[name]
        page = new_page()
        if flow.get("role", "guest") != "guest":
            sign_in(page, base_url, flow["role"], login)
        finding = run_flow(page, flow, base_url, evidence)
        memory.record(name, ok=finding is None, bug=finding and f"{name}: {finding.error}")
        if finding:
            findings.append(finding)
    return findings


def report(findings: list[Finding], memory: Memory) -> str:
    lines = [f"# QA report for {memory.app} ({date.today().isoformat()})", ""]
    if not findings:
        lines.append("Every flow held.")
    for f in findings:
        lines += [f"## {f.flow} ({f.role})",
                  f"- Broke at step {f.failed_step}: `{json.dumps(f.step)}`",
                  f"- Expected: {f.expected}",
                  f"- Saw: {f.error}",
                  f"- Screenshot: {f.screenshot or 'not captured'}", ""]
    return "\n".join(lines)


def slug(text: str) -> str:
    return "-".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def main() -> None:
    ap = argparse.ArgumentParser(description="Explore an app riskiest-first and remember what broke.")
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--flows", type=Path, required=True)
    ap.add_argument("--memory", type=Path, default=Path("memory.json"))
    ap.add_argument("--evidence", type=Path, default=Path("evidence"))
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright  # imported here so tests need no browser

    spec = json.loads(args.flows.read_text())
    memory = Memory.load(args.memory, app=spec.get("app", "app"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        findings = explore(args.base_url, spec["flows"], memory, args.evidence, spec.get("login", {}),
                           new_page=lambda: browser.new_context().new_page())
        browser.close()
    memory.save(args.memory)
    (args.evidence / "report.md").write_text(report(findings, memory))
    print(json.dumps([asdict(f) for f in findings], indent=2))


if __name__ == "__main__":
    main()
