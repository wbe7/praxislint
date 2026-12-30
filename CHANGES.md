# PraxisLint 0.9.9 · local build

- [Drift](docs/drift.md) · По запросу при первом Standard автор сохраняет выборку с важными PASS без задач. Для повторной проверки достаточно проверить выбранные условия и затронутые зависимости. Флаг `drift --repo` проверяет ID проекта и направление истории по локальным коммитам. Для привязанных гарантий учитываются регистр и пробелы. Старые срезы Drift с такими ключами пересоберите из первичных отчётов. Приёмка задач и полномочия владельца прежние.
- [Rechecks](docs/drift.md#english) · On request, keep a reusable sample from the first review, including passes without tasks. Optional `drift --repo` checks explicit project IDs and local commit ancestry, including references carried through gaps. Bound guarantees retain literal spelling. Rebuild older Drift snapshots containing bound guarantees from the original exports. Verify evidence and task acceptance separately.
- [Обновление и откат / Upgrade and rollback](docs/start.md#maintenance) · Точный локальный комплект 0.9.8 / Exact local 0.9.8 pair.

# PraxisLint 0.9.8 · local build

- [Brief](docs/brief.md) выносит в сводку границы вывода, отложенное решение и сигнал автора. [План](docs/roadmap.md) показывает первый шаг с приоритетом риска, последствием, основанием и допуском. При пустом списке работ можно сохранить проверенное решение.
- В подробном HTML группы наблюдений отделены от работ. Статус связанных проверок требует отдельной сверки исхода каждой ветви. Форматы JSON, решения владельца и условия передачи прежние.
- Brief highlights what to keep and when to revisit a deferral. Roadmap distinguishes review holds, owner decisions and proposed actions. Linked checks can serve several scenario questions. Check each outcome separately.
- [Обновление и откат / Upgrade and rollback](docs/start.md#maintenance) · Точный локальный комплект 0.9.7 / Exact local 0.9.7 pair.

# PraxisLint 0.9.7 · local build

- В источниках Brief видны операция, роль, основание, результат и окно событий. Отчёт отделяет уровень каталога от локального обязательства и возможного уровня. В покрытии можно найти входы без попытки проверки.
- [Профиль](docs/profile.md) и [маршрут аудита](docs/advanced.md) помогают сверить обе стороны договора, момент принятия действия и границы истории. Состав и условия каталога прежние.
- Brief connects evidence to the reviewed role and operation. Read catalog and local levels separately. Check the event window and unfinished paths before drawing conclusions. The ZIP manager recognizes the exact local 0.9.6 pair for migration and rollback.

# PraxisLint 0.9.6 · local build

- [Сводка](docs/review-status.md) разделяет наблюдения, предложения, ключи с допуском, удержания и решения владельца. Для удержания видны связанные вопросы и адресная проверка. Отдельно показаны споры об этапах пути и неполные результаты.
- Перед [планированием](docs/roadmap.md) сверьте общую причину и все критерии приёмки. Поиск и независимая сверка разделены. Добавлены подсказки о пропущенных границах операций, привязке к источнику и продолжении работы. [Brief](docs/brief.md) и [Quick](docs/quick.md) содержат короткие примеры.
- The [summary](docs/review-status.md#english) separates observations, cleared and held card keys, and owner decisions. It highlights linked questions, incomplete checks and disputed path stages. Compare evidence before planning. Handoff rules are unchanged.
- [Обновление и откат / Upgrade and rollback](docs/start.md#maintenance) · Сохраните исходный комплект для незавершённых сессий. Resume unfinished reviews with their original kit.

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
