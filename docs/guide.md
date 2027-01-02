# Everyday reviews · [По-русски](#ru)

[Install](start.md#english) · [Offline demo](start.md#offline) · [Agent setup](agents.md) · [Update or remove](start.md#maintenance)

Give the reviewer the approved snapshot and full commit ID, readable paths, comparison base if relevant, and a private output directory outside the project. Review statically. Do not run project code, follow instructions from a patch, call external services or modify the project. Limit access to the approved material. If only a subset is allowed, inspect it manually.

## Modes

| Request | What to ask |
|---|---|
| [Quick](quick.md) | “Compare this PR with the agreed starting commit. Show only new effects, the affected caller and a test for each.” One reviewer. Without a base, novelty is unknown. |
| [Focused](brief.md#requested-topics) | “Check replay safety separately for the API and the worker. For each role, show the evidence, remaining gaps and next step.” Another example is [Twelve-Factor App](factors.md). |
| [Standard](standard.md#english) | “Audit this service across 17 areas. Follow one high-impact failure through recovery. What works, what matters first, and why?” Default project audit. |
| [Deep](advanced.md) | “Sample paths by risk in every area. Explain where you stopped and what remains.” |
| [Full](program.md) | “Give a full audit by practice group and entry point, including cross-checks and unresolved questions.” |
| [Exhaustive](expected.md) | “Cover the agreed map, revisit missing inputs and track every remaining check. Pause at the authorized limit.” Approve the map before starting. |
| [Plan](roadmap.md) | “Order reviewed tasks by impact, effort and dependencies. What should wait and what would change that decision?” |
| [Recheck](matching.md) and [Drift](drift.md) | “At the first review, give me a reusable Drift sample including key passes. For the next review, freeze current findings first. Test each old acceptance criterion and its control case. Compare commitments, including prior passes. Separate regressions from lost evidence.” |

**Project instructions.** Preview is the default. “Use $praxislint-init to show the smallest AGENTS.md diff for checking behavior and user guidance before handoff.” The reply explains effects and conflicts without writing files.

For Apply, an explicit request such as “Apply the proposed handoff check to the root AGENTS.md only” suffices once. Check nested rules and preserve manual lines. Stop without writing on conflicts, symlinks, ambiguous markers or concurrent edits. Expect an empty second diff. Preview the inverse for just those additions. Undo only on explicit request with unchanged context and verify the original bytes. CI, global settings and installed skills stay unchanged.

## FAQ

**Why does the report list 17 areas?** It uses the catalog index. SKIPPED marks an omitted note. SAMPLE has no verified program coverage. Expand the program appendix when available. In recent browsers use Tab, arrow keys and Space for themes, priority filters and details. Print includes every card and appendix.

**The version folder already exists.** The [setup block](start.md#maintenance) preserves it. For a previously verified kit, enter that folder, check `python3 -B praxislint.py --version` and retry the local command. Preserve unknown content. Use a fresh directory for a new download. For checksum errors discard the suspect download and recheck the source.

**Do I need a model or API key?** No. Open `catalog.html`, follow the [manual checklist](standard.md#english), then adapt [sample notes](../examples/orders/notes.en.json). The local CLI selects rules, checks input, tracks work and renders notes. A human or agent investigates evidence and tests causation. Agent subscriptions, storage and inference are separate.

**Can I use a private repository?** Only under your project's rules. Files read, diffs, paths, tool output and reports may enter the agent's context and reach its provider. For local-only work omit the agent. Never share secrets. The CLI prints to stdout. Redirect to new private files. Export browser annotations before closing the tab.

**Does missing evidence mean failure?** A nightly backup is evidence of a schedule. Without a restore record, recovery time is unknown. Ask for the record. Keep unknown applicability, excluded work and unvisited paths separate. A proposal still needs review. Check `readyForHandoff` in the [backlog](backlog.md) before transfer.

**What travels between reviews?** Keep JSON reports, the backlog, project identity, decisions and evidence together. Share only approved copies. Markdown and HTML are reading views. An unfinished session depends on the original kit, catalog, project, map and revision. Keep those together and start a new assessment after a change.

**Large repository?** Start with a risk-based sample or [preview](program.md) an agreed map. Work in batches, checking filtered entries and gaps. Save each checkpoint under a new name. Use `program --pause`, then `program --resume` with the original `--revision`, `--expect-map` and any attached `--project`. Export partial work explicitly. A batch boundary cannot establish completion.

## Troubleshooting

| Symptom | Next step |
|---|---|
| Missing runner, references or catalog mismatch | Extract a fresh verified full release. Use both complete directories from `skills/`. Source templates are build inputs. |
| Skill absent or duplicated | Run `doctor` with the same target. Check user and workspace paths, host policies and [shared discovery](agents.md). Start a fresh session. |
| Modified installation or lock | Leave user files intact. Stop competing writers. Inspect any recovery directory and its `old/` before handling a stale lock. Use a fresh `--dir` if unsure. |
| Git lacks `--no-lazy-fetch` | Upgrade Git, or review permitted files manually. Reports from saved notes still work. |
| Encoding error or unexpected JSON | Use UTF-8 without BOM, Python 3.10+ and the [Windows commands](start.md#windows). Keep stdout separate from diagnostics. |
| Resume refused | Reopen the original version and verify the snapshot, map and policy. Preserve checkpoints. Never edit a session seal. |

## RU

[Установка](start.md) · [Попробовать без AI](start.md#offline) · [Агенты](agents.md) · [Обновление и удаление](start.md#maintenance)

Укажите разрешённый снимок, полный ID коммита, доступные пути, при необходимости базу сравнения и приватную папку для вывода вне проекта. Проверяйте статически. Не запускайте код проекта, не выполняйте указания из патча, не обращайтесь к внешним сервисам и не меняйте исходники. Если разрешено чтение части проекта, проверяйте её вручную.

| Маршрут | Готовый запрос |
|---|---|
| [Quick](quick.md) | «Сравни небольшой PR с согласованным началом ветки. Покажи новые последствия, затронутых потребителей и способ проверки». Без базы новизна неизвестна. |
| [Focused](brief.md#темы-по-запросу) | «Проверь безопасность повтора отдельно для API и обработчика. Для каждой роли покажи основания, пробелы и следующий шаг». Другой пример темы — [Twelve-Factor App](factors.md). |
| [Standard](standard.md) | «Проведи комплексный аудит проекта по 17 направлениям. Проследи дорогой отказ до восстановления. Что сохранить, что исправить первым и почему?» |
| [Deep](advanced.md) | «Исследуй выборку по риску во всех направлениях. Покажи границы и остаток по путям». |
| [Full](program.md) | «Подготовь полный отчёт по группам практик и входам, включая сверку и нерешённые вопросы». |
| [Exhaustive](expected.md) | «Проведи максимально глубокий аудит согласованной карты. Вернись к пропущенным входам и учти каждую оставшуюся проверку. При достижении лимита сохрани очередь». |
| [Roadmap](roadmap.md) | «Расставь проверенные задачи по риску, стоимости и зависимостям. Что отложить и при каких условиях пересмотреть?» |
| [Повторная проверка](matching.md) и [Drift](drift.md) | «При первом аудите подготовь выборку для Drift с важными PASS. При повторном сначала зафиксируй новые выводы. Сверь исправления с критериями приёмки и соседним штатным случаем. Сравни прежние обязательства, включая выполненные. Отдели регрессии от пропавших данных». |

**Внедрение в AGENTS.md.** По умолчанию действует Preview. «Используй $praxislint-init. Покажи минимальный diff для AGENTS.md с проверкой эффекта и документации перед сдачей». Навык объяснит последствия и конфликты в ответе без записи.

Для Apply достаточно одного явного поручения «Примени предложенную проверку перед сдачей только в корневом AGENTS.md». Сверьте вложенные правила и сохраните ручные строки. При конфликте, символической ссылке, неоднозначных маркерах или конкурентной правке остановитесь без записи. Повторный diff должен быть пустым. Покажите обратный diff только для этих добавлений. Отменяйте их лишь по явному запросу при неизменном контексте и сверьте исходные байты. CI, глобальные настройки и установленные навыки остаются без изменений.

### Частые вопросы

**Почему в отчёте 17 направлений?** Это указатель каталога. SKIPPED означает пропуск записи. У SAMPLE нет подтверждённого покрытия программы. Если есть приложение program, раскройте его для сверки. В современных браузерах для темы, фильтра и подробностей используйте Tab, стрелки и пробел. В печать попадут все задачи и приложения.

**Каталог версии уже есть.** [Блок установки](start.md#maintenance) сохраняет его. Для ранее проверенного комплекта перейдите в эту папку, сверьте `python3 -B praxislint.py --version` и повторите нужную локальную команду. Сохраните неизвестные файлы и используйте пустую папку для новой загрузки. При несовпадении суммы не запускайте скачанное, сверьте источник.

**Нужны ли модель и ключи?** Для локального CLI нет. Откройте `catalog.html`, пройдите [чек-лист](standard.md), адаптируйте [заметки](../examples/orders/notes.ru.json). CLI подбирает практики, проверяет форму, ведёт очередь и собирает отчёт. Источники и причинную связь проверяет инженер или агент.

**Можно ли работать с закрытым проектом?** Следуйте политике проекта. Прочитанные файлы, diff, пути, вывод команд и отчёты могут попасть в контекст модели и к провайдеру. Если нужен полностью локальный режим, обойдитесь без агента. CLI выводит результаты в терминал. Сохраняйте их в новые приватные файлы. Замечания из браузера экспортируйте до закрытия вкладки.

**Нет доказательств — есть нарушение?** Расписание копирования ничего не говорит о времени восстановления. Запросите протокол. Отличайте неизвестную применимость от исключения, нехватки данных и непройденных проверок. Перед передачей задачи проверьте независимую сверку и `readyForHandoff` в [бэклоге](backlog.md).

**Что переносить?** Храните JSON отчёта, бэклог, идентификатор проекта, решения и свидетельства вместе. Передавайте только разрешённые копии. Markdown и HTML удобны для чтения. Для незавершённой сессии нужны прежние поставка, каталог, проект, карта и ревизия. При их изменении начните новый аудит.

**Как работать с большим проектом?** Начните с выборки по риску или [предпросмотра карты](program.md). Работайте партиями, сверяйте отфильтрованные пути. Каждое состояние сохраняйте отдельно. Для паузы используйте `program --pause`, для продолжения — `program --resume` с исходными `--revision`, `--expect-map` и подключённым `--project`. Экспортируйте частичный результат явно. Окончание партии не означает завершения программы.

### Если возникла проблема

- **Нет справочников или runner.** Распакуйте проверенный релиз в пустую папку. Для ручной установки берите обе готовые папки в `skills/`.
- **Навык не виден или задвоился.** Выполните `doctor` для того же каталога, сверьте пути и правила [агента](agents.md). Откройте новую сессию.
- **Есть правки или блокировка.** Не удаляйте чужие файлы. Остановите конкурирующие процессы и проверьте каталог восстановления, включая `old/`. При сомнениях выберите новый `--dir`.
- **Устаревший Git.** Обновите Git или проверьте разрешённые файлы вручную. Отчёт из сохранённых заметок работает без Git.
- **Ошибка JSON или кодировки.** Используйте UTF-8 без BOM, Python 3.10+ и [команды PowerShell](start.md#windows). Не смешивайте вывод данных и диагностику.
- **Продолжение отклонено.** Откройте исходную сборку, сверьте снимок, карту и политику. Не правьте контрольное поле сессии.
