<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-dark.svg">
    <img alt="PraxisLint" src="logo.svg" width="292" height="64">
  </picture>
</h1>

**A linter for engineering practices, not just code.**  ·  [Русская версия](README.ru.md)

[![Release](https://img.shields.io/github/v/release/wbe7/praxislint)](https://github.com/wbe7/praxislint/releases)
[![Python](https://img.shields.io/badge/Python-3.10%E2%80%933.14-285778)](docs/agents.md)
[![License](https://img.shields.io/badge/license-Apache--2.0-505969)](LICENSE)
[![Compatibility](https://github.com/wbe7/praxislint/actions/workflows/compatibility.yml/badge.svg?branch=main)](https://github.com/wbe7/praxislint/actions/workflows/compatibility.yml)

**PraxisLint makes world-class engineering practices accessible to every software team.**

Understand your project. Discover what matters. Improve what needs attention. Preserve what works.

From a small utility to a distributed production system, PraxisLint adapts engineering recommendations to your architecture, risks, resources and maturity.

A store accepts one order. Its warehouse reserves stock twice. Would your review catch the gap between a database commit and a queue acknowledgement?

With PraxisLint, you or your AI agent can trace the order across components, check how retries work and verify the fix on the next revision.

**[Read the sample audit](examples/orders/report.en.md)** · [Published releases](https://github.com/wbe7/praxislint/releases) · [Install guide](docs/start.md#english)

**[v0.9.11](https://github.com/wbe7/praxislint/releases/tag/v0.9.11)** · [What changed](CHANGES.md) · [Keep a baseline and recheck key guarantees](docs/drift.md#english)

## Get started

**[Run Quick from the downloaded ZIP](docs/quick.md#quick-review-in-english)** without a global install. Extract the verified `praxislint.zip` outside your project.

**New to PraxisLint on Codex?** Use Node.js with npx, Git and Python 3.10–3.14. If either skill exists in `~/.agents/skills`, [use its original installer](docs/skills.md#maintenance).

macOS / Linux · [Windows PowerShell](docs/skills.md#windows)

```sh
(
  for name in praxislint-review praxislint-init .praxislint-installed .praxislint-lock; do
    dest="$HOME/.agents/skills/$name"
    if [ -e "$dest" ] || [ -L "$dest" ]; then echo "Stop — $dest" >&2; exit 1; fi
  done
  npx skills@1.13.1 add wbe7/praxislint -g -a codex --skill praxislint-review praxislint-init
)
```

[Install one skill or pin a version](docs/skills.md) · [Full CLI, offline setup and rollback](docs/start.md#english)

Open a new Codex session in your project. Choose an authorized commit and ask for a read-only review.

> Use $praxislint-review for a Standard audit of this commit. Trace the main operation. What should we keep, what could fail and what should we fix first? Cite the evidence and gaps. Write the report in English.

[Windows PowerShell](docs/start.md#windows) · [Other agents](docs/agents.md) · [Try it without AI](docs/start.md#offline) · [Update or uninstall](docs/start.md#maintenance)

| Choose | When you want to… |
|---|---|
| [Quick](docs/quick.md) | Review a PR against its agreed base and trace new effects. |
| [Focused](docs/brief.md#requested-topics) | Review one requested topic by role, with evidence and open questions. |
| [Standard](docs/standard.md#english) | Audit significant operations across 17 engineering areas. |
| [Exhaustive](docs/expected.md) | Work through the agreed map, revisit gaps and track the remaining checks. [Optional extra passes](docs/program.md#continuation). |

## From evidence to a working fix

**Assessment → Improvement → Preservation**<br>
Audit → Prioritize → Fix → Verify → Re-audit

[![HTML report for a synthetic order service](docs/images/report-en.png)](examples/orders/report.en.md)

Open `examples/orders/report.en.html` from the kit. Filter proposals by priority, inspect sources and print the complete report offline.

In [Parcel Desk](examples/orders/), retrying the HTTP request is safe. Replaying the queue message reserves another two units. See the [acceptance check](examples/orders/report.en.md#t1--p1), [twelve factors](examples/orders/factors.md) and [second revision](examples/orders/next.txt). The fix holds, but a release check has disappeared. [Drift](examples/orders/drift.json) captures both changes.

<details>
<summary>Browse 181 practices in the offline catalog</summary>

Open <code>catalog.html</code> locally. Choose a scenario and inspect how the evidence changes the suggested checks. Export annotations privately before closing the tab.

![Interactive catalog with the data cleanup scenario](docs/images/catalog.png)

</details>

## Where it works

| Environment | Scope |
|---|---|
| Python 3.10–3.14 | Standard library. Git with `--no-lazy-fetch` for local committed snapshots. |
| Ubuntu · macOS · Windows | [Selected CI combinations and limits](docs/agents.md#platforms). |
| Codex · Claude Code | Skill discovery verified with PraxisLint 0.9.5 in Codex and 0.9.1 in Claude Code. |
| OpenClaw · Cursor · Gemini CLI | Documented paths and local kit checks. [Agent setup](docs/agents.md). |

The CLI runs locally without an API key. Your agent may send context to its provider. Confirm permissions before opening private code. The catalog, rule cards and some advanced protocols are in Russian.

AI reviewers can miss practices, misinterpret context or disagree. A finished checklist cannot guarantee all defects were found. Engineers verify evidence, refine tasks and decide what to accept.

[Everyday workflows & FAQ](docs/guide.md) · [All modes](docs/guide.md#modes) · [Changes](CHANGES.md) · [Sources](docs/sources.md) · [Contributing](CONTRIBUTING.md) · [Apache-2.0](LICENSE)

*Engineering quality is not a state. It's a continuous practice.*
