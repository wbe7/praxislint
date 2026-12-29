# Compatibility · Совместимость

[Setup / Установка](start.md) · [Platforms](#platforms) · [English](../README.md) · [Русский](../README.ru.md)

Run `python3 praxislint.py install --agent NAME` from the extracted full kit. Repeat the same flag with `doctor`, `update` and `uninstall`. These presets only select a directory. They never change host settings or send a prompt.

Из полной поставки выполните `python3 praxislint.py install --agent NAME`. Повторите тот же параметр для `doctor`, `update` и `uninstall`. Выбор агента задаёт только каталог. Настройки и разрешения среды остаются без изменений.

| Host · official guide | NAME | User directory | Verification for 0.9.1 / Проверка |
|---|---|---|---|
| [Codex](https://developers.openai.com/codex/skills/) | `codex` | `~/.agents/skills` | Both skills listed and enabled / оба обнаружены, CLI 0.180.0-alpha.5.1 |
| [Claude Code](https://code.claude.com/docs/en/skills) | `claude` | `~/.claude/skills` | Both commands listed / обе команды обнаружены, 2.1.148 |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `openclaw` | `~/.openclaw/skills` | Files and local runner / файлы и локальный запуск |
| [Cursor](https://cursor.com/docs/context/skills) | `cursor` | `~/.cursor/skills` | Files and local runner / файлы и локальный запуск |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `gemini` | `~/.gemini/skills` | Files and local runner / файлы и локальный запуск |

**Shared paths.** Several hosts also scan `~/.agents/skills`. Check for existing skills before installing duplicates. For a shared workstation or restricted project, prefer `--dir` outside scanned folders and explicit access to the trusted kit. Never put private reports in skill directories.

**Общие пути.** Несколько сред могут читать `~/.agents/skills`. Проверьте список до установки второй копии. Для ограниченного проекта выберите `--dir` вне каталогов автоматического поиска и явный путь к навыку. Храните приватные отчёты отдельно.

- **Codex** — Start a new session and select `$praxislint-review`. Invoke `$praxislint-init` explicitly for an instruction preview. В новой сессии выберите навык ревью. Для предварительного просмотра инструкций явно вызовите init.
- **Claude Code** — Use `/praxislint-review` in a new local session. Ask `/praxislint-init` for a diff only. A custom config root needs the matching `--dir`. Введите команду в новой локальной сессии. Файл политики Codex не управляет Claude Code. Подтверждайте изменение инструкций отдельно.
- **OpenClaw** — Check [skill discovery](https://docs.openclaw.ai/cli/skills) with `openclaw skills list` and `openclaw skills info praxislint-review`. A custom state root, workspace overrides, allowlist or sandbox can affect visibility. Confirm Python and the kit are available inside the actual tool sandbox. При нестандартном каталоге состояния задайте `--dir` до папки навыков. Проверьте ограничения агента и доступ к файлам из его среды. Не расширяйте полномочия ради установки.
- **Cursor / Gemini CLI** — Inspect the local skills menu or run `/skills list` in Gemini CLI. Local installation does not establish remote access. Проверьте меню навыков Cursor или список Gemini CLI. Удалённая среда может не видеть локальные файлы.
- **Other agents** — Give the reviewer the path to the complete `praxislint-review/SKILL.md`. Run `python3 -I scripts/runner.py explain ARC-001` from that folder. Для универсального агента достаточно чтения файлов и локального терминала. Если терминала нет, следуйте [чек-листу](standard.md) вручную.

Discovery checks used temporary profiles and no model calls. Discovery in OpenClaw, Cursor and Gemini CLI remains unverified. No host is guaranteed to choose a skill automatically.

Списки проверяли в изолированных профилях без обращений к моделям. Обнаружение в OpenClaw, Cursor и Gemini CLI не проверялось. Автоматический выбор навыка не гарантирован.

For 0.9.4, Codex CLI 0.180.0-alpha.5.1 listed both skills as enabled in a disposable home after [Skills CLI](skills.md) installation. No model was invoked. В отдельном профиле Codex подтвердил обнаружение обоих навыков после установки через [Skills CLI](skills.md). Вызов модели не проверяли.

CI checks the installed files and CLI without starting an agent. Таблица выше описывает исходную проверку 0.9.1. CI проверяет файлы и CLI без запуска агента.

## Platforms

[Compatibility runs](https://github.com/wbe7/praxislint/actions/workflows/compatibility.yml) · [CI definition](../.github/workflows/compatibility.yml)

| Runner | Python | Scope / Объём |
|---|---|---|
| Ubuntu | 3.14 | Full deterministic suite, browser selector and distribution / все тесты, браузерный отбор и поставка |
| Ubuntu | 3.10, 3.11 | Distribution and installer / поставка и установщик |
| macOS 15 Intel | 3.13 | Distribution and installer / поставка и установщик |
| Windows | 3.12 | Distribution and installer / поставка и установщик |

This table defines the matrix. A green job verifies only that combination and scope. The distribution check covers clean extraction, catalog and references, both skills, temporary Unicode paths, migration from 0.9.0 through 0.9.3, rollback to 0.9.2 and 0.9.3, user changes, repeat install, doctor, reports, Drift and removal. Other combinations in 3.10–3.14 are expected to work but are untested unless explicitly reported. Python below 3.10 is unsupported. Git snapshot commands require `git --no-lazy-fetch --version` to succeed. On 3.10 review TOML manually. Native Windows shell examples and full Git workflows have less coverage than the CLI. Use a complete separate WSL environment if necessary.

Матрица задаёт программу. Зелёная строка подтверждает указанные сочетание и объём. Проверка поставки включает распаковку, справочники, оба навыка, пути с Unicode, переход с 0.9.0–0.9.3, откат на 0.9.2 и 0.9.3, сохранение правок, повторную установку, doctor, отчёты, Drift и удаление. Остальные сочетания 3.10–3.14 ожидаемо совместимы, но без отдельного результата не проверены. Python ниже 3.10 не поддерживается. Для снимков нужен Git с `--no-lazy-fetch`. На 3.10 сверяйте TOML вручную. Для Windows проверка оболочки и полного набора Git-сценариев ограничена. При необходимости используйте отдельную установку в WSL.
