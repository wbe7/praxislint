# От наблюдения к решению

English below · [Программа](program.md) · [Бэклог](backlog.md) · [Итоговый отчёт](brief.md)

## До выдачи заданий

После `map --registrations` проверьте Go-маршруты с `routeScope=relative-prefix-unverified`. Например, после `v1 := r.Group(prefix)` запись `v1.GET("/items", list)` показывает локальный суффикс. Сверьте префикс в месте подключения. Подсказка отслеживает присваивания и простые псевдонимы внутри файла. Она не вычисляет путь в рантайме и не различает все области видимости. Отсутствие подсказки не доказывает, что путь полный.

В Deep, Full и Exhaustive сначала выполните `program --preview` с теми же параметрами, что для старта. В `entryConflicts` сверьте `active` и `excluded` по ID и адресу. Два входа одной операции с одинаковыми меткой, компонентом и файлом могут быть неразличимы при повторной проверке. Для исключённого кандидата достаточно совпадения метки и файла, поскольку ему не назначена операция. Номер строки меняется между ревизиями.

Установите фактический обработчик, условие выбора и результат. Оставьте неразрешимый конфликт открытым. Разделяйте операции только по свидетельствам. Для другой карты начните отдельную проверку и заново сверьте преемственность. Не переименовывайте входы ради переноса допуска. В бэклоге `current` относится к текущей карте, `historical` к прошлой. Старый экспорт может содержать только отпечаток.

## После экспорта

| Результат | Действие |
|---|---|
| `items` с `readyForHandoff=true` | Проверьте решение владельца. К реализации приняты только карточки в `lane=accepted`. Учитывайте полномочия и текущую ревизию. |
| `items` с `readyForHandoff=false` | Сверьте `handoffBlockers`, `nextChecks` и ссылки на вопросы. Даже P0 и прежнее согласование не снимают блокировку. |
| `investigations` с `purpose=investigate` | Сохраните свидетельство о возможном последствии и проверьте связь. Например, независимая проверка подтвердила повтор записи, но другой разбор указывает на защиту от дублей. Проверьте обе ветви на одинаковом входе и контрольном случае. |
| `purpose=evidence` или обычный открытый вопрос | Соберите недостающий источник и проверьте гипотезу. Не выдавайте её за дефект. |

Удержанное наблюдение может сохранить `reviewedPriority`, если независимый проверяющий подтвердил саму проверку и приоритет. Это контекст для расследования. Сам вопрос не получает приоритета реализации.

В бэклоге и связанном brief откройте «Расследовать». Рядом с открытыми вопросами видны удержанные FAIL по рискам и дефектам, прошедшим независимую проверку. Для такой строки `itemKey` ведёт к карточке, `evidence` содержит номера её свидетельств. Сначала сопоставьте вход, на котором возникло последствие, с контрольным. Отдельно проверьте связь. Например, повторное чтение могло пропустить запись и при корректной длине пакета. Сверьте место чтения с местом смены файла. Если запись теряется без смены файла, общего объяснения пока нет.

Под «Другие вопросы» раскройте оставшиеся основания. В JSON `questionLinks` хранит для каждого вопроса его индекс `question` в `questions` с нуля, статус, ключ при наличии и все виды связи в `via`. В `reviewRefs` указаны точные группы из `handoffReviews`. Например, `check` означает совпадение правила, области и объекта, `mapped` — входа карты и правила. Несколько совпадений не доказывают общую причину. `firstQuestion` и `nextCheck` сохраняют исходную подсказку. Вопросы относятся только к указанным свидетельствам. Если прямой связи нет, проверьте блокировку карточки целиком.

Предложения из заметок могут повторять карточки бэклога. Счётчики источников показаны отдельно. Проверка передачи и решение владельца также независимы. Расследования не создают дополнительных задач. Передавать их на реализацию нельзя. Для снятия блокировки нужны новые проверенные свидетельства, повторная независимая сверка и пересборка бэклога. Правка текста отчёта допуска не даёт.

В `coverageSummary` отдельно показаны пробелы MUST/SHOULD без PASS или FAIL, пути с попыткой и пути с решением хотя бы по одному правилу. При наличии матрицы Exhaustive видны пропущенные проверки объектов (`unstarted`), неизвестная применимость (`unknownApplicability`) и неполные ответы (`inconclusive`). Применимость неизвестна и у части неначатых проверок. Эти числа пересекаются. Один ответ на пути не доказывает полного покрытия операции.

Число пар «объект и правило» без PASS или FAIL (`gaps`) может отличаться от числа наблюдений в `checks`. Если одно наблюдение PASS, а второе PARTIAL, пара может не попасть в gaps. Смотрите итог ячейки в `expected`, её `refs` и следующий шаг неполной проверки. Споры о проверках и применимости (`conflicts`) и споры об этапах пути (`depthCoverage.paths`) учитываются отдельно. При споре сравните обе позиции. Повтор не стирает прошлое свидетельство.

## Локальный комплект

Проверьте SHA-256 по `SHA256SUMS` и распакуйте `praxislint.zip` отдельно. Из каталога `praxislint` выполните `python3 -B praxislint.py check`. Для пробы без замены установленных навыков используйте новый каталог вне путей поиска агента и повторяйте тот же `--dir` с каждой командой.

```sh
python3 -B praxislint.py install --dir ../trial-skills
python3 -B praxislint.py doctor --dir ../trial-skills
python3 -B praxislint.py uninstall --dir ../trial-skills
```

Оставьте исходный комплект для незавершённых сеансов. 0.9.5 читает карты 0.9.4. Для новых карт с `routeScope` используйте 0.9.5 или новее, старый валидатор отклонит дополнительное поле. Не редактируйте инвентарь или его контрольную сумму вручную.

## English

Start with `program --preview`. A Go route marked `relative-prefix-unverified` is a group-local hint. Verify the mount in source. Compare each `entryConflicts` group against the active and excluded registrations. Moving a line cannot establish identity. Keep ambiguity open, review a separate map for genuinely distinct operations and recheck continuity without inheriting approval.

Read `coverageSummary` separately for required gaps, path progress and Exhaustive object checks. Unknown applicability overlaps with unstarted checks. One attempted check does not complete a path. A PASS and a PARTIAL on the same object and rule can leave the pair outside `gaps`. Read the cell outcome, its `refs` and the partial observation’s next check. Compare both accounts of disputed path stages under `depthCoverage.paths`. They are separate from check and applicability `conflicts`. Retrying preserves earlier evidence.

Open **Investigate** in the backlog or linked brief. Blocked, independently reviewed risks and defects appear alongside open questions. Read the consequence, hold and first check. Follow the card link for all remaining checks. `itemKey` identifies the card, `evidence` points to its evidence rows and `firstQuestion` indexes the related question when present. Indices start at zero. A possible link is a review lead. Distinct cards stay separate. Note proposals can overlap with backlog cards, so source counts are separate.

Test the reported effect against a control first. Then compare the two sources on the same input. Could the effect occur without the disputed condition? Expand **Other questions** to inspect the remaining holds. In JSON each `questionLinks` entry points to one `questions` row by its zero-based `question` index, with status, optional key and all matching reasons in `via`. Follow `reviewRefs` to the exact matches in `handoffReviews`. A shared rule and target (`check`) or mapped input and rule (`mapped`) do not establish a common cause. The original first suggestion remains available.

In the backlog, use both `readyForHandoff` and the current owner decision. Only accepted and cleared tasks can proceed within the authorized scope. Follow `nextChecks` on blocked cards. Investigations retain reported effects without releasing a fix. Check the relationship for `investigate`, gather evidence for `evidence` and unresolved questions. Recheck independently and rebuild the backlog.

For a local trial, verify the ZIP against SHA256SUMS, extract separately and run the commands above from the kit directory. Keep the original kit for work in progress. Version 0.9.5 reads 0.9.4 maps. New maps with `routeScope` require 0.9.5 or later.
