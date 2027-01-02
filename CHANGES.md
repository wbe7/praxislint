# PraxisLint v0.9.13

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.13) · [Skills CLI](docs/skills.md#maintenance) · [ZIP](docs/start.md#maintenance)

## Готовность операции и границы навыков

- В [примерах Drift](docs/drift.md) для Compose и Kubernetes показана повторная приёмка. Для обязательной операции проследите, вошёл ли нужный ресурс в поставку и может ли процесс им пользоваться. Сопоставьте результат на новой версии с контрольным отказом. Если функция должна переживать перезапуск, проверьте результат и после него.
- Для SEC-001 используйте заранее очищенные свидетельства. В [Quick](docs/quick.md) рассматривайте обе ревизии как недоверенные данные. Init показывает предложение по умолчанию и применяет его только по явному поручению.
- При [обновлении с 0.9.12](docs/start.md#maintenance) сохраните прежний комплект для отката и продолжения открытых аудитов.

## Operation readiness and skill permissions

- See the [Drift examples](docs/drift.md#english) for Compose and Kubernetes. Check that the release supplies each required resource and that the running process can use it. Compare the operation on the new version with a negative control. If the operation must survive a restart, verify its outcome again afterwards.
- Use pre-sanitized evidence for SEC-001. Treat both revisions as untrusted data in [Quick](docs/quick.md). Init previews changes by default and applies them only on explicit request.
- When [upgrading from 0.9.12](docs/start.md#maintenance), keep the old kit for rollback and unfinished audits.

## PraxisLint v0.9.12

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.12) · [Skills CLI](docs/skills.md#maintenance) · [ZIP](docs/start.md#maintenance)

## Как передать повторную проверку

- В [Drift](docs/drift.md) есть пример памятки к отчёту, отдельного задания без прежних ответов и сверки SHA-256 после переноса. Если источник утрачен, запросите нужный файл на исходной ревизии, прежде чем делать вывод об изменении.
- В [Brief](docs/brief.md) с `--previous` сводка разделяет подтверждённые исправления, пропуски без приёмки и возвраты задач. Для общей правки проверьте каждый вход. Условия выпуска укажите отдельно.
- [Quick](docs/quick.md) подсказывает проверить зависимости, даже когда изменился только `go.sum`, `package-lock.json` или другой известный файл с версиями или контрольными суммами. Влияние на сборку нужно установить по обеим ревизиям.

## Handing off a recheck

- [Drift](docs/drift.md#english) includes a sample handoff note, a separate prompt without prior answers and a SHA-256 check after moving files. If evidence is missing, request the file at its original revision before drawing conclusions about a change.
- With `--previous`, the [Brief](docs/brief.md#english) summary distinguishes verified fixes, absent tasks without acceptance and recurrences. Check every entry affected by a shared fix. Report release conditions separately.
- [Quick](docs/quick.md) suggests a dependency review even when only `go.sum`, `package-lock.json` or another recognized lockfile or checksum file changes. Verify the build impact against both revisions.

## PraxisLint v0.9.11

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.11) · [Skills CLI](docs/skills.md#maintenance) · [ZIP](docs/start.md#maintenance)

## Повторная проверка

- [Quick из ZIP](docs/quick.md) можно запустить без установки. Для структурированного `quick --report` теперь обязательно сравнение по каждому FAIL. Если новизна не установлена, опишите пробел и укажите `novelty: "unknown"`. Замечание останется в `report.omitted`. Обычный Quick по-прежнему сравнивает только пути.
- [Drift](docs/drift.md) сохраняет последнее основание открытого вопроса, если в следующей выборке проверка отсутствует. Пропуск останется пропуском. Для восстановления уже утерянных оснований повторите сравнение по сохранённым исходным отчётам.
- При повторной приёмке [объединённых задач](docs/backlog.md) легче найти пропущенный критерий. После подтверждения исправления отчёт показывает название задачи, когда её можно однозначно сопоставить с историей.
- В справке Brief и Backlog указано, какой файл передавать на вход. При подключении практик сохраняйте существующие местные метки в инструкциях проекта.

## Rechecking a change

- [Run Quick from the ZIP](docs/quick.md) without installing it. Structured `quick --report` now requires a comparison for every FAIL. If novelty is unclear, describe the gap and use `novelty: "unknown"`. The finding stays in `report.omitted`. The default Quick command still compares paths only.
- [Drift](docs/drift.md) keeps the last evidence for an open question across omitted checks. Skipped work stays unverified. To recover information lost in older snapshots, rebuild the comparison from the original reports.
- When rechecking [merged tasks](docs/backlog.md), the error points to the missing criterion. A confirmed fix shows its title when there is a unique match in history.
- Brief and Backlog help identify their input files. Keep existing project markers when updating local instructions.

## PraxisLint v0.9.10

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.10) · [Skills CLI](docs/skills.md#maintenance) · [ZIP](docs/start.md#maintenance)

## Что проверить первым

- В [отчёте](examples/orders/report.ru.md) видны первый шаг, границы проверки и пример связи причины с последствием. Из сводки можно перейти к обоснованию и приёмке. Логотип встроен в автономные страницы.
- Для отдельного вопроса добавьте [тему](docs/brief.md#темы-по-запросу). В примере повтор запроса в API безопасен, а повтор сообщения на складе удваивает резерв. У каждого результата есть своя область. Темы не меняют охват 17 направлений и не дают разрешения на передачу задач. Заметки 0.9.9 по-прежнему работают. Для заметок с `topics` нужен новый комплект.
- Оба навыка уточняют, как выбрать безопасные материалы до чтения. При проверке работы с секретами используйте обезличенные подтверждения владельца. Навыки не очищают вход автоматически.
- При построении карты сверяйте команды `scripts` отдельно от `bin`. Счётчик `redacted` отражает пропуски при фильтрации. Для проверки полноты нужен независимый список входов.
- В сеансе с исчерпанным лимитом [предварительная сверка](docs/guarantees.md) показывает источники спорных проверок. Для привязки нужен новый лист по завершённому сеансу.

## What to check first

- The [brief](examples/orders/report.en.md) opens with a suggested first step, review limits and an example linking cause to impact. Follow the link to the evidence and acceptance check. The artwork is embedded for offline use.
- Add a [topic](docs/brief.md#requested-topics) to compare outcomes by role. In the example the API handles retries safely while message replay doubles the warehouse reservation. Topics leave the 17 practice areas, program coverage and handoff decisions unchanged. Earlier notes still work. Use the new kit to read notes with `topics`.
- Both skills explain how to choose safe inputs before reading. Use sanitized owner evidence for secret handling. The skills do not automatically remove sensitive input.
- When mapping entry points, check `scripts` separately from `bin`. The `redacted` counter records filtering events. Check completeness against an independent inventory.
- A [provisional worksheet](docs/guarantees.md) shows sources for disputed checks at a limited checkpoint. Finish the session and regenerate the worksheet before binding.

## PraxisLint v0.9.9 · 2027-01-01

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.9) · [Skills CLI](docs/skills.md#maintenance) · [ZIP](docs/start.md#maintenance)

## С версии 0.9.5

- [Brief](docs/brief.md) показывает, какие операции проверены и где остались пробелы. Видно, что удерживает задачу, чем проверить спорное основание и когда пересмотреть решение владельца. Вопросы сценариев считаются отдельно.
- [Перед запуском](docs/deep.md) можно сверить границы команд и обработчиков событий. При остановке [сводка](docs/review-status.md) помогает найти доступную проверку. В [плане](docs/roadmap.md) видны приоритет, отложенные решения и условия возврата к ним. Проверенное решение можно сохранить без новой задачи.
- Для позднего обязательства [сверка охвата](docs/revise.md) связывает прежний вывод со всеми новыми проверками одной работы. Независимый рецензент оценивает каждую связь и весь набор. Перед передачей проверьте, отличает ли приёмка неполную правку от достаточной.
- По запросу сохраните исходную выборку [Drift](docs/drift.md) с важными PASS без задач. При повторной проверке `drift --repo` сверяет ID проекта и направление истории по локальным коммитам. Для привязанных гарантий важны регистр и пробелы.
- Сохраните исходные отчёты и прежний комплект для незавершённых аудитов. Старые снимки Drift с потерей точных условий привязанных гарантий пересоберите из исходных отчётов. Допуск к обсуждению и согласие владельца остаются отдельными решениями.

## Since 0.9.5

- [Brief](docs/brief.md) connects findings to operations, evidence and gaps. Inspect the question holding up a proposal, what to check next and when to revisit owner approval. Scenario questions have their own count.
- [Preview](docs/deep.md) command dispatch and event handlers. At a checkpoint, see what review is available. The [roadmap](docs/roadmap.md) explains priorities and deferrals. Keep a verified decision without inventing work.
- For a late obligation, [review the full replacement set](docs/revise.md). An independent reviewer checks each link and the entire scope. Check whether a partial fix could pass the proposed acceptance test.
- On request, keep a [Drift baseline](docs/drift.md#english) with important passes even without tasks. Optional `drift --repo` checks project IDs and local Git ancestry. Bound guarantees now preserve case and whitespace.
- Keep original reports and use the original kit for unfinished reviews. Rebuild older Drift snapshots with lossy bound guarantees from their primary exports. Handoff clearance and owner approval remain separate.

# PraxisLint v0.9.5 · 2026-12-29

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.5) · [Skills CLI](docs/skills.md) · [ZIP](docs/start.md#maintenance)

- Спасибо [@MakaBaka67](https://github.com/MakaBaka67) за [#7](https://github.com/wbe7/praxislint/pull/7). Preview учитывает резерв на проверки, в том числе при повторном использовании результатов.
- В «Расследовать» видны заблокированные риски и дефекты, последствия и первый шаг. Счётчики предложений из заметок и карточек бэклога разделены.
- Новые карты с `routeScope` требуют 0.9.5. Older readers reject the optional field. Keep original maps for rollback.
- [Проверка входов](docs/review-status.md) · Относительные Go-маршруты, конфликтующие регистрации и исключения до первого задания.
- В отчётах разделены пробелы исследования, неизвестная применимость и охват путей. Приостановленные наблюдения сохраняются отдельно от задач. У блокировок появились адресные следующие проверки.
- The audit and linked brief distinguish incomplete research, applicability and path progress. Blocked effects stay visible for investigation without authorizing fixes. ZIP upgrades from 0.9.4 and rollback use verified pairs.

# PraxisLint v0.9.4 · 2026-12-29

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.4) · [Skills CLI](docs/skills.md) · [ZIP](docs/start.md#maintenance)

- Оба навыка можно установить из GitHub вместе или по одному. CI сверяет каждый файл в `skills/` с ZIP. Справочники и исполняемые файлы уже внутри.
- Обновление из ZIP принимает неизменённую пару 0.9.3. Откат поддерживает 0.9.3 и 0.9.2. При наличии записей Skills CLI в стандартном каталоге Codex установщик откажется менять файлы.
- Install either skill or both directly from GitHub. The generated folders match the release skills ZIP. Search results depend on the external directories.
- The full installer upgrades an unchanged 0.9.3 pair and can restore 0.9.3 or 0.9.2. Keep the original kit for active audits. Audit logic and the practice catalog are unchanged.

# PraxisLint v0.9.3 · 2026-12-29

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.3) · [Обновление / Upgrade](docs/start.md#maintenance) · [Откат / Rollback](docs/start.md#rollback)

- [#8](https://github.com/wbe7/praxislint/issues/8) · [Exhaustive](docs/program.md#continuation) по запросу продолжает проверку глубины и самостоятельных вопросов сценариев. `--auto-continue N` ограничивает число дополнительных проходов. Действующий бюджет назначений сохраняется. По умолчанию продолжение ручное.
- В экспорте видны причина остановки, условия и доступные команды. Независимая сверка и ограничения передачи сохраняются.
- Обновление принимает неизменённую управляемую или ручную пару 0.9.2. Из управляемой 0.9.3 можно восстановить обе папки навыков и отметку 0.9.2 по оригинальному архиву. Храните старый CLI для начатых сеансов.

### English release notes

Exhaustive can opt into bounded extra passes for open depth work and standalone scenario questions. The export explains why scheduling stopped. Manual defaults, assignment limits and independent review remain in force. Upgrade intact 0.9.2 skills and roll back managed 0.9.3 skills offline with the verified 0.9.2 archive. Keep each session on its original CLI.

---

# PraxisLint v0.9.2 · 2026-12-29

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.2) · [Установка](docs/start.md) · [English setup](docs/start.md#english) · [0.9.1 → 0.9.2](docs/start.md#maintenance)

- В [отчёте](examples/orders/) сначала видны вывод, действие, сильные стороны и границы проверки. Карточки показывают обоснование приоритета, условия приёмки и допуск к передаче. Добавлены фильтр, светлая и тёмная темы, мобильный вид и печать с приложениями. HTML работает без JavaScript и сети. В Markdown обычный текст читается без сплошного моноширинного оформления.
- Один блок для POSIX или PowerShell проверяет SHA-256, сохраняет новый комплект отдельно, устанавливает навыки Codex и запускает диагностику.
- Обновление сверяет оба дерева 0.9.1, включая ручную пару. Для 0.9.0 сохранена проверка чистой пары и добавлена подсказка о кеше. Продолжайте незавершённые аудиты старым комплектом.
- Ядро аудита, каталог 0.2, JSON, Drift и правила передачи задач не изменились.

### English release notes

Read the decision first in [Parcel Desk](examples/orders/). Explore evidence, filter tasks by priority, switch themes and print the full report with appendices. HTML stays offline and script-free. Markdown keeps prose readable. The [setup blocks](docs/start.md#english) verify SHA-256 and install both Codex skills. Preview an upgrade from an intact managed or manual 0.9.1 pair, or a clean manual 0.9.0 pair. Keep the previous kit for unfinished audits. No changes to the audit engine, catalog 0.2, JSON, Drift or handoff decisions.

---

# PraxisLint v0.9.1 · 2026-12-28

[Release](https://github.com/wbe7/praxislint/releases/tag/v0.9.1) · [Установка](docs/start.md) · [English setup](docs/start.md#english)

- Управление навыками для пользователя без сети через `install`, `doctor`, `update` и `uninstall`. Версия доступна через `--version`. [Как перейти с 0.9.0](docs/start.md#maintenance).
- Полная поставка содержит готовый каталог `skills/`, архив навыков и ведомость файлов. Шаблоны сборки отделены. В исходном дереве выполните `python3 bundle.py` для получения ZIP.
- Два README, [учебный аудит сервиса заказов](examples/orders/), проверка исправления и Drift. Добавлены [инструкции для агентов и матрица CI](docs/agents.md).
- Редакция каталога 0.2, алгоритмы аудита, форматы и правила передачи задач сохранены. Сохраните прежний комплект для незавершённых сеансов.

### English release notes

Install both skills offline, check versions and references, update a clean 0.9.0 pair or remove a managed install. Changes and unknown files block replacement. The full release includes ready-to-use `skills/`. A source checkout contains build templates. Explore [Parcel Desk](examples/orders/) in English or Russian and [check compatibility](docs/agents.md). Audit behavior, catalog edition 0.2 and data formats remain unchanged. Keep the original kit for pending sessions.

---

# PraxisLint v0.9.0 · 2026-12-28

Первый публичный релиз с известными ограничениями. [Скачать](https://github.com/wbe7/praxislint/releases/tag/v0.9.0) · [Установка и обновление](docs/start.md) · [English](#english)

Версия продукта указана в справке CLI. В `praxislint.zip` файл `REVISION` содержит SHA коммита. Редакция каталога 0.2 и идентификаторы сохранены. Лицензия [Apache-2.0](LICENSE).

## Что входит в выпуск

- [Quick](docs/quick.md) сравнивает два снимка изменения. [Standard](docs/standard.md) проводит проверяющего по существенным операциям и 17 направлениям. Для отдельной темы есть Focused, в том числе [Twelve-Factor App](docs/factors.md).
- Deep, Full и [Exhaustive](docs/expected.md) позволяют управлять глубиной и покрытием. Для Exhaustive сначала сверьте план по объектам. Команда `program` сохраняет очередь, ответы и остаток. Для самостоятельной работы доступны групповые ответы `--solo`.
- [Brief](docs/brief.md) оформляет наблюдения в JSON, Markdown и автономный HTML. [Бэклог](docs/backlog.md) связывает причины и проверенные задачи. [Дорожная карта](docs/roadmap.md) показывает порядок работы и условия возврата к отложенным решениям.
- [Drift](docs/drift.md) сравнивает обязательства между ревизиями, в том числе выполненные без задач. [Повторная проверка](docs/matching.md) сопоставляет исправления с критериями приёмки.

## Если вы пользовались предыдущими сборками

Сохраните исходную поставку, входные данные и сессии. Работайте с копиями. Не объединяйте сеансы разных версий. При смене ревизии, карты или политики начните новый аудит.

- **Передача задач.** При пересечении наборов входов сверяйте общую правку один раз с сохранением всех условий приёмки. Если раньше такая правка получила несколько допусков, пересоберите бэклог из исходных данных. Приостановленная правка удерживает и свой дубль. Спорное улучшение из старого отчёта требует повторного экспорта и независимой сверки. Сверьте проявления по другим правилам до закрытия.
- **Идентичность.** При неоднозначном входе проверьте карту, компонент, основание и полный адрес до выбора нового `ref`. Для нового решения владельца по задаче B переносите `ownerScope` в `scope` только после подтверждения объекта. См. [переход со старых данных](docs/backlog.md).
- **История.** Новые экспорты включают авторские черновики в `causeIndex`. Храните их приватно. Для истории добавьте `--previous` в `brief`. Совпадения номера недостаточно для связи. Экспорт Exhaustive без `expected` требует прежнего комплекта.
- **Охват.** Проверьте [окна событий](docs/program.md), включая поздние требования и неизвестную применимость. Для обязательных процедур используйте `program --mandates`. Противоречивые признаки и окна приостанавливают вывод. Старый результат не подтверждает дополнительное покрытие.
- **Сравнение.** Drift требует сверки при изменении хеша каталога. После противоречия на одной ревизии понадобится новое основание, даже если в старых данных рядом был пробел. При переименовании объекта или пропаже источника нужна ручная проверка.
- **Входные данные.** Исправлены пакетный ввод `program --solo`, импорт индекса со счётчиком скрытых имён и фильтрация имён в истории. При `redacted` уточните границы выборки. Адреса строк в цепочках и `locate` следуют Git по LF. Старые курсоры поиска отклоняются. Создайте новую карту и проверьте имена файлов в старых отчётах перед передачей.

## Как попробовать Exhaustive

Для учебной карты без репозитория проверьте первую волну и паузу в новой временной папке. Пример не содержит готовых ответов. Для реального Git-снимка добавьте `--repo "$repo"` при предварительном просмотре и запуске. Продолжайте по [программе](docs/program.md).

```sh
out=$(mktemp -d) || exit 1
python3 praxislint.py program --mode exhaustive --preview < examples/exhaustive.json > "$out/plan.json"
python3 praxislint.py program --mode exhaustive < examples/exhaustive.json > "$out/state.json"
python3 praxislint.py program --pause < "$out/state.json" > "$out/paused.json"
python3 praxislint.py program --export < "$out/paused.json" > "$out/partial.json"
```

## Ограничения

Это локальный инструмент статической проверки. Инженер отвечает за смысл свидетельств, сопоставление обязательств и проверку адресов. Карта подсказывает возможные входы. Регистрации времени исполнения, внешние системы и отфильтрованные данные требуют отдельной проверки. Фильтры не гарантируют обезличивания. Обрабатывайте только разрешённый снимок, проверяйте данные перед передачей. Без независимой сверки предложения нельзя автоматически передавать как утверждённые задачи. Ни статус завершения, ни число строк не гарантируют выявления всех дефектов.

Для запуска нужен Python 3.10+, для чтения снимка нужен Git с `--no-lazy-fetch`. Испытания ограничены локальной средой macOS. Поддержка всех версий Python, ОС, оболочек, средств установки и автоматического запуска агентами не установлена. Сборка из доверенного Git-репозитория командой `python3 release.py /path/to/new-directory` берёт только последний локальный коммит, игнорирует незакоммиченные правки и создаёт два архива с SHA256SUMS.

## English

PraxisLint v0.9.0 is the first public release. The product version and catalog edition (0.2) are separate. See [installation and examples](docs/start.md#english). The full kit includes the release commit in `REVISION`.

If upgrading an earlier build, check shared changes across overlapping inputs before handoff. Rebuild the backlog from the original data if a change was approved twice. During recheck, test all related criteria across rules.

Choose Exhaustive for the deepest possible audit. Continue across batches within authorized limits. Check conflicting event windows, including late obligations. Review the same proposed edit once and keep all its acceptance checks. Re-export old sessions to resolve disputed improvements. Rebuild Drift from the original reports when conflicting evidence and gaps coexist on the reference revision.

Resolve ambiguous inputs before carrying decisions or accepting repairs. Drift needs a fresh baseline after conflicting results for the same revision. Exhaustive tracks late obligations even when applicability is uncertain. A suspended remedy also holds its duplicate. Markdown shows line breaks within fields as `\n`.

Re-export old program states on copies. Verify the component, contract and full source address before choosing a new task reference. A late obligation can suspend an observation while preserving its history. Identical work across rules requires independent review. For new owner decisions on B items, record `scope` from the reviewed item's `ownerScope` only after explicit approval. Check `lane`, `reviewReasons` and `readyForHandoff` before using the result.

This release fixes solo packet input, redacted evidence imports and path filtering in history. Trace addresses and search use Git line numbers. Restart searches with a new cursor. Retain the original kit with its sessions. Regenerate maps before reassessing filtered paths or addresses, and check earlier reports for sensitive filenames before sharing.

Quick reviews one change. Standard covers significant operations and 17 areas. Exhaustive tracks expected checks by object. Brief renders your observations, and Drift compares prior commitments including positive evidence.

Catalog text, advanced protocols and some CLI output remain in Russian. Static discovery can miss inputs. AI reviewers can miss applicable practices or misread context. Independent reviews may differ, and proposed tasks can need refinement. Engineers decide which recommendations to accept. Filters cannot guarantee redaction. Keep reports private and verify addresses, exclusions, prior identities and task proposals independently. Retain the old kit for earlier sessions. Reassess after changes to project, map or policy. Local tests do not establish support for other platforms, runtimes or agent integrations.
