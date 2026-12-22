<div align="center">

# AchookQA

### A QA agent that remembers where your app breaks

<img src="https://img.shields.io/badge/AI%20agent-6A1B9A?style=for-the-badge" alt="AI agent"> <img src="https://img.shields.io/badge/Playwright-2EAD33?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright"> <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"> <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">

<sub>AI-native product · autonomous QA</sub>

</div>

---

## Overview

Most automated QA forgets everything between runs. AchookQA keeps a memory of the flows that tend to break and the bugs that keep coming back. It signs in as a real user, explores the application the way an employee would, and spends its attention where history says problems live.

## How a run works

```mermaid
sequenceDiagram
  participant M as Memory
  participant A as QA agent
  participant B as Browser (Playwright)
  participant R as Report
  A->>M: Which flows are brittle? Which bugs recur?
  M-->>A: Ranked risk list
  A->>B: Sign in and explore, riskiest flows first
  B-->>A: Pages, states, errors, screenshots
  A->>R: Findings with evidence
  A->>M: Update what broke and what held
```

## Highlights

- 🧠 **Persistent memory** of brittle flows and recurring bugs, updated after every run.
- 👤 **Explores like an employee:** signs in with real role accounts and moves through the app as a user would.
- 🎯 **Risk first:** spends time where past runs found problems.
- 📸 **Evidence:** every finding comes with the steps, a screenshot and what was expected.

## Samples

Selected modules and examples. Click to expand.

<details>
<summary><b>examples/memory.json</b> · Shape of the agent's memory</summary>

```json
{
  "app": "example-store",
  "flows": [
    { "name": "checkout with saved card", "runs": 42, "failures": 7, "last_failure": "2026-12-11", "risk": "high" },
    { "name": "invite a teammate",        "runs": 42, "failures": 1, "last_failure": "2026-10-02", "risk": "low" }
  ],
  "recurring_bugs": [
    { "signature": "cart total ignores coupon after login", "seen": 3, "flows": ["checkout with saved card"] }
  ],
  "roles": ["customer", "store-admin"]
}
```

</details>

## Run it

Python 3.10+. The browser run needs Playwright (`pip install -e ".[browser]" && playwright install chromium`).

```bash
export QA_CUSTOMER_EMAIL=... QA_CUSTOMER_PASSWORD=...      # one pair per role in flows.json
achookqa --base-url https://staging.example.com --flows examples/flows.json --memory memory.json
python3 -m unittest discover -s tests -v                   # no browser needed
```

| Path | What it is |
|---|---|
| [`achookqa/memory.py`](achookqa/memory.py) | Risk scoring, run planning and bug signatures |
| [`achookqa/explore.py`](achookqa/explore.py) | Signs in per role, runs flows riskiest first, keeps screenshots and writes the report |
| [`examples/flows.json`](examples/flows.json) | How flows and the login form are described |

---

<div align="center">

<sub>This repository holds the core design, documentation and selected modules. The full system runs in a private repository.</sub><br>
<sub>Built by <a href="https://github.com/vikasappdeft-afk">Vikas Kumawat</a> · AI Innovation and Engineering Lead</sub>

</div>
