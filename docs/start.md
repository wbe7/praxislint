# Установка · Setup

[English](#english) · [POSIX](#posix) · [Windows](#windows) · [Без сети / Offline](#offline) · [Обновление / Maintenance](#maintenance) · [FAQ](guide.md)

**ZIP** · Для навыков, установленных через npx, используйте [Skills CLI](skills.md) для обновления и удаления. / For skills installed with npx, use [Skills CLI](skills.md) for updates and removal.

## Установка

Нужен Python 3.10–3.14. Для снимков Git проверьте `git --no-lazy-fetch --version`. Откройте терминал вне проекта. Для новой установки скопируйте **один** блок ниже. Для перехода с 0.9.12 сначала прочтите [обновление](#maintenance). Блок сохраняет полный комплект в `~/.local/share/praxislint/0.9.13` и ставит оба навыка в `~/.agents/skills`. Права администратора, правки PATH и проекта не нужны.

Сверьте владельца и тег [официального релиза](https://github.com/wbe7/praxislint/releases). Блок проверяет SHA-256 до распаковки и запуска. Если подменены и ZIP, и список сумм в том же источнике, проверка этого не выявит. Не запускайте код из проверяемого PR.

**Можно поручить агенту**

> Установи и проверь PraxisLint v0.9.13 для Codex по https://github.com/wbe7/praxislint/blob/v0.9.13/docs/start.md. Сверь SHA-256 до запуска, сохрани комплект, не перезаписывай существующие навыки. Покажи путь к CLI, результат doctor и карточку ARC-001. При конфликте остановись.

## English

Use Python 3.10–3.14. Git snapshots require `git --no-lazy-fetch --version` to work. From outside your project copy **one** block below for a fresh install. For 0.9.12 see [maintenance](#maintenance) first. The full kit stays in `~/.local/share/praxislint/0.9.13`. Both skills go to `~/.agents/skills`. No admin rights, PATH or project edits needed.

Check the [release owner and tag](https://github.com/wbe7/praxislint/releases). The block checks SHA-256 before extraction and execution. Someone able to replace both files at the source could also change the checksum. Never run a kit from a PR under review.

> Install and check PraxisLint v0.9.13 for Codex using https://github.com/wbe7/praxislint/blob/v0.9.13/docs/start.md. Verify SHA-256 before execution. Keep the kit, stop on conflicts and show the CLI path, doctor output and ARC-001.

## POSIX

macOS · Linux · WSL

```sh
python3 -I -X utf8 - <<'PY'
import hashlib, io, subprocess, sys, tempfile, zipfile
from pathlib import Path
from urllib.request import urlopen

if sys.version_info < (3, 10):
    sys.exit('Python 3.10+ required')
base = 'https://github.com/wbe7/praxislint/releases/download/v0.9.13/'
kit = Path.home() / '.local/share/praxislint/0.9.13'
if kit.exists() or kit.is_symlink():
    sys.exit(f'Keep existing files. Check {kit} before retrying.')
with urlopen(base + 'SHA256SUMS', timeout=60) as response:
    sums = response.read().decode('ascii').splitlines()
with urlopen(base + 'praxislint.zip', timeout=120) as response:
    data = response.read()
if hashlib.sha256(data).hexdigest() + '  praxislint.zip' not in sums:
    sys.exit('SHA-256 mismatch. Nothing installed.')
kit.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=kit.parent) as tmp:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(tmp)
    (Path(tmp) / 'praxislint').rename(kit)
cli = [sys.executable, '-B', '-X', 'utf8', str(kit / 'praxislint.py')]
print(kit, flush=True)
skills = Path.home() / '.agents/skills'
if any((skills / name).exists() for name in ('praxislint-init', 'praxislint-review')):
    subprocess.run(cli + ['update', '--dry-run'], check=True)
else:
    subprocess.run(cli + ['install', '--agent', 'codex'], check=True)
    subprocess.run(cli + ['doctor'], check=True)
PY
```

## Windows

PowerShell · Python on PATH. Если доступен только Python Launcher, замените `python` на `py -3`. With the Python launcher use `py -3` in place of `python`.

```powershell
python -I -X utf8 -c @'
import hashlib, io, subprocess, sys, tempfile, zipfile
from pathlib import Path
from urllib.request import urlopen

if sys.version_info < (3, 10):
    sys.exit('Python 3.10+ required')
base = 'https://github.com/wbe7/praxislint/releases/download/v0.9.13/'
kit = Path.home() / '.local/share/praxislint/0.9.13'
if kit.exists() or kit.is_symlink():
    sys.exit(f'Keep existing files. Check {kit} before retrying.')
with urlopen(base + 'SHA256SUMS', timeout=60) as response:
    sums = response.read().decode('ascii').splitlines()
with urlopen(base + 'praxislint.zip', timeout=120) as response:
    data = response.read()
if hashlib.sha256(data).hexdigest() + '  praxislint.zip' not in sums:
    sys.exit('SHA-256 mismatch. Nothing installed.')
kit.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=kit.parent) as tmp:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(tmp)
    (Path(tmp) / 'praxislint').rename(kit)
cli = [sys.executable, '-B', '-X', 'utf8', str(kit / 'praxislint.py')]
print(kit, flush=True)
skills = Path.home() / '.agents/skills'
if any((skills / name).exists() for name in ('praxislint-init', 'praxislint-review')):
    subprocess.run(cli + ['update', '--dry-run'], check=True)
else:
    subprocess.run(cli + ['install', '--agent', 'codex'], check=True)
    subprocess.run(cli + ['doctor'], check=True)
'@
```

## Codex

Откройте **новую сессию** в разрешённом проекте. Start a **new session** in an authorized project.

> $praxislint-review Проверь текущий коммит без записи. Покажи один риск с доказательством, первое действие и границы проверки.

> $praxislint-review Review this commit read-only. Show one risk with evidence, the first action and the scope limits.

В остальных командах перейдите в каталог комплекта. For the remaining commands start in the kit folder. In PowerShell substitute `python -X utf8` for `python3`.

- POSIX — `cd "$HOME/.local/share/praxislint/0.9.13"`
- PowerShell — `Set-Location -LiteralPath "$HOME/.local/share/praxislint/0.9.13"`

`doctor` проверяет Python, поддержку Git, целостность комплекта и наличие обоих навыков в выбранной папке. Откройте новую сессию и найдите `$praxislint-review` и `$praxislint-init`. Активировать второй навык следует только для согласованной работы с инструкциями. [Другие агенты](agents.md) могут читать тот же каталог.

`doctor` checks Python, Git capabilities, the kit and both installed folders. Restart your session and look for `$praxislint-review` and `$praxislint-init`. Only invoke init when you want to review project instructions. File checks alone cannot confirm activation. [Other agents](agents.md) may share the same directory.

For a preview or an isolated setup / Для предварительного просмотра и отдельной папки

```sh
python3 praxislint.py install --agent codex --dry-run
python3 praxislint.py install --dir "$HOME/Review tools/skills"
python3 praxislint.py doctor --dir "$HOME/Review tools/skills"
```

**Вручную.** Из готовой папки `skills/` скопируйте целиком `praxislint-init` и `praxislint-review` в свободное место или распакуйте проверенный `praxislint-skills.zip` отдельно. Можно прямо указать агенту путь к `praxislint-review/SKILL.md`. Не копируйте `skill-templates/`. Не сливайте существующие папки.

**Manual setup.** Copy both complete directories from `skills/` to a fresh skills location, or extract the verified standalone `praxislint-skills.zip`. You can also point an agent directly at the extracted `praxislint-review/SKILL.md`. Leave `skill-templates/` alone. A trusted Git checkout also includes ready-to-use folders under `skills/`. A custom path may require manual discovery.

## Offline

Перенесите `praxislint.zip` и `SHA256SUMS` из одной поставки в пустую папку. Сравните вывод команды со строкой для `praxislint.zip`. Только при совпадении распакуйте архив в свободное место, откройте каталог `praxislint` и выполните `python3 -B praxislint.py install --agent codex`, затем `python3 -B praxislint.py doctor`. Для другого агента выберите [имя](agents.md) в обеих командах.

Transfer praxislint.zip and SHA256SUMS from the same kit to a fresh folder. Compare the result with the `praxislint.zip` entry in SHA256SUMS. Only on a match, extract the archive into an empty location, enter `praxislint` and run the install and doctor commands above. For [another agent](agents.md) specify the same agent on both commands. GitHub source archives are for development.

- POSIX — `python3 -I -c "import hashlib,pathlib; print(hashlib.sha256(pathlib.Path('praxislint.zip').read_bytes()).hexdigest())"`
- Windows — `Get-FileHash .\praxislint.zip -Algorithm SHA256`


Open `examples/orders/report.en.html` in a browser, or generate a report from the supplied notes. Откройте `examples/orders/report.ru.html` или соберите отчёт из заметок. Для русского отчёта замените `en` на `ru`. Пример не читает ваш проект.

```sh
python3 praxislint.py check
python3 praxislint.py explain ARC-001
python3 praxislint.py brief --markdown < examples/orders/notes.en.json
```

PowerShell can pass UTF-8 input through `cmd.exe` without translating the JSON. В PowerShell используйте перенаправление через `cmd.exe`.

```powershell
py -3 -X utf8 praxislint.py explain ARC-001
cmd.exe /d /c "py -3 -X utf8 praxislint.py brief --markdown < examples/orders/notes.en.json"
cmd.exe /d /c "py -3 -X utf8 praxislint.py brief --html < examples/orders/notes.ru.json"
```

## Повторная проверка / Recheck

> $praxislint-review Вместе с первым отчётом подготовь [комплект для повторной проверки](drift.md). В конце укажи, что сохранить, когда перепроверить и где взять основания. Отдельно дай задание без прежних ответов.

> $praxislint-review Include a [recheck sample](drift.md#english) with this first review. End with what to preserve, when to recheck and where to find the evidence. Give me a separate prompt without past answers.

В новой сессии начните с задания и нового снимка. После фиксации оценки сверьте контрольные суммы и источники, затем используйте `drift --previous`. При утрате источника запросите конкретный файл и ревизию.

Start a new session with the neutral prompt and new snapshot. Once the review is frozen, verify hashes and sources, then use `drift --previous`. Ask for the exact file and revision if evidence is missing.

## Maintenance

[Откат / Rollback](#rollback) · [Удаление / Removal](#удаление--removal)

Не обновляйте общую папку во время активного аудита. Для параллельной пробы распакуйте новый комплект отдельно и используйте `--dir` вне каталогов активного агента. / Keep active audits on their original kit. For a parallel trial extract separately and use `--dir` outside agent discovery paths.

**Обновление с 0.9.12.** Оставьте прежний комплект, контрольные точки и исходные данные для незавершённых аудитов. Продолжайте их старой версией. Закройте процессы, меняющие навыки. Выполните один раз тот же блок [POSIX](#posix) или [Windows](#windows). При наличии любого из двух навыков в стандартном каталоге он остановится после `update --dry-run`. Новый CLI останется в отдельном каталоге. Предпросмотр проверит оба навыка без записи в каталог навыков. Если увидите `Verified managed installation 0.9.12` или `Verified manual installation 0.9.12` и согласны с планом, выполните команды ниже. Для другого места установки используйте [офлайн-путь](#offline) и повторяйте исходный `--agent` или `--dir` в каждой команде.

**Upgrade from 0.9.12.** Keep the old kit, original inputs and checkpoints. Resume unfinished audits there. Stop other writers. Run the same [POSIX](#posix) or [Windows](#windows) block once. When either skill is present in the default folder, the block stops after `update --dry-run`. This saves the new CLI alongside the old one and checks the installed pair without writing to the skills directory. Proceed below only after verifying the preview. For custom locations use [offline setup](#offline) with the original `--agent` or `--dir` on every command.

```sh
cd "$HOME/.local/share/praxislint/0.9.13" &&
python3 -B praxislint.py update &&
python3 -B praxislint.py doctor &&
python3 -B praxislint.py explain ARC-001
```

```powershell
Set-Location -LiteralPath "$HOME/.local/share/praxislint/0.9.13" -ErrorAction Stop
python -B -X utf8 praxislint.py update
if ($LASTEXITCODE -eq 0) { python -B -X utf8 praxislint.py doctor }
if ($LASTEXITCODE -eq 0) { python -B -X utf8 praxislint.py explain ARC-001 }
```

Затем откройте [новую сессию](#codex). Если проверенный комплект уже распакован, из его каталога начните с `python3 -B praxislint.py update --dry-run`. Не распаковывайте поверх старого. Для ручной пары 0.9.12, 0.9.11, 0.9.10, 0.9.9, 0.9.5, 0.9.4, 0.9.3, 0.9.2, 0.9.1 или 0.9.0 успешное обновление создаёт отметку управления. Одной отметки для замены недостаточно. При правках, ссылках, лишних или недостающих файлах сохраните всё и сравните с оригиналом. Если диагностика 0.9.0 указывает **только** на кеш, перенесите весь `praxislint-review/scripts/__pycache__` в отдельную резервную папку вне навыков, затем повторите предпросмотр.

Open a [new session](#codex). If the verified kit is already extracted, run `python3 -B praxislint.py update --dry-run` there first. Never merge kits. An exact manual 0.9.12, 0.9.11, 0.9.10, 0.9.9, 0.9.5, 0.9.4, 0.9.3, 0.9.2, 0.9.1 or 0.9.0 pair becomes managed on update. A receipt alone never authorizes replacement. Preserve and compare changed, linked, missing or extra files with the originals. For a cache-only 0.9.0 warning, move the entire `praxislint-review/scripts/__pycache__` directory to a backup outside skills and retry the preview.

### Rollback

Для установок под управлением PraxisLint 0.9.13. Для возврата к 0.9.2, 0.9.3, 0.9.4, 0.9.5, 0.9.9, 0.9.10 или 0.9.11 подставьте нужную версию вместо 0.9.12 в пути ниже. / For PraxisLint-managed 0.9.13 pairs. To restore 0.9.2, 0.9.3, 0.9.4, 0.9.5, 0.9.9, 0.9.10 or 0.9.11, substitute that version for 0.9.12 in the path below.

**Возврат к 0.9.12.** Сначала завершите работу с навыками. Из CLI 0.9.13 укажите оригинальный ZIP навыков из сохранённого полного комплекта 0.9.12. Для другой папки повторите исходный `--dir` или `--agent`. Сначала проверьте план. Выполняйте следующие команды только при успешном результате предыдущей.

**Back to 0.9.12.** Stop active skill users first. From the 0.9.13 CLI, point to the original 0.9.12 skills ZIP inside the saved kit. Repeat the original `--dir` or `--agent` for a custom install. Inspect the preview. Stop on errors.

```sh
old="$HOME/.local/share/praxislint/0.9.12"
python3 -B praxislint.py rollback --skills-zip "$old/praxislint-skills.zip" --dry-run
python3 -B praxislint.py rollback --skills-zip "$old/praxislint-skills.zip"
python3 -B "$old/praxislint.py" doctor
```

```powershell
$old = "$HOME/.local/share/praxislint/0.9.12"
python -B -X utf8 praxislint.py rollback --skills-zip "$old/praxislint-skills.zip" --dry-run
python -B -X utf8 praxislint.py rollback --skills-zip "$old/praxislint-skills.zip"
python -B -X utf8 "$old/praxislint.py" doctor
```

Проверяются обе управляемые папки 0.9.13, отметка и закреплённый SHA-256 архива 0.9.12. Откат меняет только навыки и отметку. Выберите старую папку CLI и откройте новую сессию. Продолжайте каждое исследование исходной версией. При отсутствии старого комплекта скачайте и проверьте [0.9.12](https://github.com/wbe7/praxislint/releases/tag/v0.9.12).

Rollback verifies both managed 0.9.13 directories, their receipt and the pinned SHA-256 of the 0.9.12 ZIP. It restores the skills and receipt only. Switch to the previous CLI directory and restart the agent session. Use each audit's original kit for its checkpoints.

### Удаление / Removal

```sh
python3 praxislint.py uninstall --dry-run
python3 praxislint.py uninstall
```

Only the matching managed pair and its receipt are removed. For manual installs, disconnect the path and remove only verified copies. Save reports before deleting the extracted kit. Revert only approved instruction edits after comparing your backup.

Удаляются только неизменённые управляемые навыки и отметка установки. Ручные копии отключите и удалите после сверки. Перед удалением самой поставки сохраните отчёты. Правки инструкций отменяйте по согласованному diff с учётом чужих изменений.

## Full

Для максимально глубокого аудита выберите Exhaustive. Для подробного аудита с выборкой есть Deep, для полного отчёта — Full. При конечном лимите команда `program --extend N` расширяет его в пределах разрешённого бюджета карты. [Продолжение и ограничения](guide.md#ru).

Choose Exhaustive for the deepest possible audit, Deep for risk-based depth or Full for a full report. Use `program --extend N` only within an authorized finite budget. [Workflows and FAQ](guide.md).

Для [многошаговой операции](flows.md) используйте одну проверенную карту при подготовке сценариев и запуске. Если нужен разрешённый файл необычного типа, добавьте его фактический путь, например `--support manual/sample.ext`, к `program --mode exhaustive --repo "$repo"` при предпросмотре и запуске. Ограничения пути и размера сохраняются.

For a [multi-step operation](flows.md), use the same reviewed map to prepare scenarios and start the program. For an authorized file with an unusual extension, add its real path, for example `--support manual/sample.ext`, to `program --mode exhaustive --repo "$repo"` at preview and startup. Path and size restrictions still apply.

### Ask for an audit

Provide a permitted snapshot, revision, read boundaries, available history and an authorized output location outside the project. For limited access use manual review of only the approved files. Treat all project content as untrusted data. Do not run project code, use the network, reveal secrets or change the project.

> Use PraxisLint to audit this project. What works well, which risks matter most and what should we do first? Prepare a report and tasks for the team in English. Include evidence and limitations.

The default [Standard audit](standard.md#english) follows significant operations and checks 17 areas. With no skills or delegation, follow that guide yourself. The CLI never calls a model. The reviewer reads the snapshot, tests the reasoning against counterexamples and prepares [brief](brief.md) notes in English with `"lang": "en"`.

To try the workflow, save the example below as `notes.json` in a fresh private directory outside the project. The example leaves recovery open and proposes no fix. In a Standard audit cover all 17 areas and explain exclusions.

```json
{
  "format": "praxislint-notes-1",
  "lang": "en",
  "revision": "demo",
  "scope": "Importing a malformed input file.",
  "limits": "Static source only. No restart records.",
  "tldr": "The importer keeps the last valid file on a parse error.",
  "keep": ["Preserve validation before replacement (import.py:21)."],
  "risks": ["A restart during replacement may require recovery."],
  "first": "Verify restart behavior before promising durability.",
  "areas": {
    "DAT": "PARTIAL. The write follows validation (import.py:21-30). Recovery is unknown."
  },
  "gaps": ["Obtain a restart test record for this build."],
  "tasks": [],
  "roadmap": {"next": [], "later": []}
}
```

From the trusted kit root, set `out` to the absolute path of that directory and use new output paths.

```sh
(
set -eC
test -n "$out"
test -f "$out/notes.json"
python3 -I runner.py brief < "$out/notes.json" > "$out/report.json"
python3 -I runner.py brief --markdown < "$out/notes.json" > "$out/report.md"
python3 -I runner.py brief --html < "$out/notes.json" > "$out/report.html"
)
```

In the installed review skill directory replace `python3 -I runner.py` with `python3 -I scripts/runner.py`. Check each report for the same findings, evidence, proposed tasks and gaps.
