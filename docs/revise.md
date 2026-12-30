# Уточнение требования или задачи

Работай с неизменённой сессией program. В ней сохраняются авторское наблюдение и первый вердикт. Обычный экспорт оставляет оспоренное замечание вопросом. Команда revise пересчитывает отдельный вариант отчёта по приложенным ответам. Она не меняет сессию, не связывается с исполнителями и не даёт разрешения на правки.

## Когда применять

Открой очередь после независимой проверки. Для позднего обязательства см. «Сверка охвата» ниже. Для редактирования возьми поручения edit. Проверь причину и последствие. Возможны два вида поручений.

| Возражение | Что можно вернуть |
|---|---|
| Только rule для локального требования project/ | Уточнённое основание basis |
| Только minimal | Более узкое исправление fix |
| Только testable | Проверяемая приёмка acceptance |
| minimal и testable | Оба поля вместе |

Последние три варианта допустимы для правил каталога и требований проекта, если первое решение подтверждает факт, требование и приоритет. Для прочих revisionNeeds в records стоит manual. При споре о факте, уровне, объекте или выборе правила каталога обратись к [первичным материалам](requests.md). Сохрани неизвестное до новой проверки. Не заменяй спорное правило каталога локальным контрактом.

Координатор задаёт полную ревизию, принятую карту и прежний файл проекта, если он был подключён. В примере файл проекта подключён. Запускай из доверенного каталога. Для навыка замени python3 praxislint.py на python3 -I scripts/runner.py.

```sh
python3 praxislint.py revise --revision "$REV" --expect-map map.json --project project.json < session.json > edits-needed.json
python3 praxislint.py revise --revision "$REV" --expect-map map.json --project project.json --edits edits.json < session.json > reviews-needed.json
python3 praxislint.py revise --revision "$REV" --expect-map map.json --project project.json --edits edits.json --reviews reviews.json --export < session.json > revised.json
python3 praxislint.py backlog --project project.json < revised.json > backlog.json
```

Без --export команда возвращает лист praxislint-revision-1. В jobs лежат оставшиеся назначения, в records сохраняются этапы и основания. В profile назначения передаются только доступные stage, constraints, evidence и asOf. Учитывай их при оценке приоритета и цены исправления. Передавай исполнителю одно назначение и разрешённые материалы снимка. Не передавай весь лист. Примеры ниже содержат условные ID. Перенеси key из claim, а token из соответствующего задания.

## Редактор

Возьми из edit ключ claim.key, token и список replace, если он есть. Всегда укажи свой editor. Сохрани факт, источник, эффект, приоритет, объект и границы. При недостатке данных вместо исправления верни только key, token, editor и конкретный вопрос nextCheck.

**С полем replace.** Прочитай возражение objection. Верни все перечисленные в replace поля, каждое с изменённым текстом. Используй слова или числа. Смена пробелов или невидимого форматирования не считается правкой. Не копируй остальные поля карточки. Для fix опиши наименьшее изменение, устраняющее причину. Сохрани соседнее штатное поведение. Для acceptance укажи вход, наблюдаемый результат и контрольный случай. При необходимости укажи число обращений или изменений состояния. Не меняй обещание.

```json
[
  {"key":"F2.1","token":"из edit","editor":"editor-1","fix":"При разборе строки оставлять поле между соседними разделителями"},
  {"key":"F2.2","token":"из другого edit","editor":"editor-1","acceptance":"При пороге 10 значение 10 получает метку high, 9 получает low"}
]
```

**Без поля replace.** Уточни только basis. Сопоставь наблюдаемый эффект с контрактом потребителя. Найди независимое обещание в спецификации, пользовательской документации, вызывающем коде или тесте. Проверь, что оно действует для того же входа, объекта и условия. Запрещено выводить обещание из желаемой правки, самого нарушения или мнения о хорошем дизайне. Если применимость не установлена, запиши конкретный вопрос. Факт, эффект, приоритет, границы, действие и приёмку менять нельзя.

```json
[
  {"key":"F3.1","token":"из edit","editor":"editor-1","basis":{"promise":"Экспорт сохраняет позицию каждого поля, включая пустое","at":"docs/export.md:12"}},
  {"key":"F3.2","token":"из второго edit","editor":"editor-1","nextCheck":"Какую гарантию даёт партнёр при повторе после тайм-аута?"}
]
```

Если обещание занимает несколько строк, в basis.at укажи одну решающую строку. Диапазон и дополнительные подтверждения проверяющий приводит в source. Если ни одна строка не устанавливает гарантию без недоступного контекста, оставь вопрос.

Для карты с depthPlan проверяется существование строки в границах сохранённого снимка. При отсутствии границ CLI проверяет только форму пути и номера строки. Всегда открой источник и проверь смысл. При недоступном файле оставь вопрос. Поле profileSource относится к исходному профилю и не заменяет basis.at.

## Повторная проверка

Отдай задание review другому проверяющему без истории решений и без подсказок. Он независимо проверяет все пять критериев [сверки](audit.md) и пытается опровергнуть вывод. Сопоставляет требование и исходник, проверяет минимальность, приоритет и соседний штатный случай. При недостатке свидетельств возвращает unknown. Если установлена общая причина, проверяющий может независимо дать rootCause для confirmed или disputed. Ему не показывают прежнюю формулировку.

Координатор сопоставляет полученный ответ с первой оценкой. Если новая rootCause не указана, сохраняется прежняя. Если обе указаны и различаются даже написанием, команда отклонит ответ. Сохрани его отдельно, не подменяй текст решения и не передавай задачу. Для остальных поручений продолжай с массивом без спорного ответа. Уточни основание расхождения отдельно по первоисточникам. При двух разных решениях для одной правки сохрани оба до разрешения спора и оставь поручение открытым. Каждый параметр входа передавай один раз.

```json
[
  {"key":"F3.1","token":"из review","reviewer":"judge-2","independent":true,"decision":"confirmed","source":"docs/export.md:12 и csv.py:8 · пропуск меняет позицию поля","counterexample":"Непустая строка сохраняет порядок","quality":{"supported":true,"rule":true,"minimal":true,"testable":true,"priority":true}},
  {"key":"F5.1","token":"из другого review","reviewer":"judge-2","independent":true,"decision":"unknown","source":"Нет спецификации входного формата для старой версии"}
]
```

Здесь приведены два независимых примера ответов. Не добавляй ответ без соответствующего поручения. Для disputed нужны контрпример и пять оценок, хотя бы одна отрицательная. Для unknown нужны только поля второго примера. При отсутствии независимого проверяющего оставь назначение без ответа. Имена участников и independent декларируются координатором и проверяющим. При сравнении ID учитываются эквивалентные формы Unicode, регистр не учитывается. Разные ID не удостоверяют личность или независимость. Токены связывают ответ с конкретной сессией, заданием и версией правки. Они не являются электронной подписью.

## Результат и продолжение

Сохраняй исходную сессию и оба массива ответов в частном каталоге. Дописывай новые ответы по одному на ключ. Повторяй команду с полными массивами. Порядок в массиве не важен. Смена сессии, ревизии, политики, проекта или текста правки требует сверки заново. Не переноси ответы между версиями. При пересмотре после отрицательного решения сохрани предыдущий комплект и возражения. Версия 1 воспроизводит один раунд и не урегулирует расхождения судей автоматически.

При --export JSON содержит amendments, а у изменённых проверок сохраняется amendment с первоначальной версией изменённых полей и первым возражением. Для правки задачи originalAction хранит прежние значения, для основания сохраняется originalBasis. Бэклог сверяет отпечаток всего экспорта, включая состояние, покрытие и историю уточнений, чтобы выявить случайное смешение версий. Для HTML замени --export на --html. До независимого решения запись остаётся UNKNOWN. HTML аудита показывает срочность наблюдений. Первую задачу выбирай по бэклогу с учётом решений владельца. При подтверждении результата доработки заново проверяй [общие причины и блокировки](backlog.md). Статус confirmed относится к одному наблюдению. Проверяй readyForHandoff у итоговой задачи. Проверка формулировки не означает, что работа выполнена. Приёмка владельца и охват каталога проверяются отдельно. Затраты редактора и судьи учитывай отдельно от usage исходной программы.

## English quick reference

Replay the same session, revision, map and project using the commands above. Share only the assigned job and relevant read-only sources. For edit return an array of objects with claim.key as key, the job token and your editor ID. If replace is present, change exactly those fields together. Give the smallest sufficient fix and a reproducible acceptance check with a neighboring control when requested. Without replace, supply only a corrected local basis with promise and at (file:line). If uncertain, supply nextCheck instead of any changes.

Send only the new review job and sources to an independent reviewer. Verify the impact, rule, priority, minimal change and testability. Return an array as in the review examples. Use disputed with a counterexample and all five flags if any fails. Use unknown when evidence is missing. The coordinator checks for conflicting reviews and root cause labels. Archive conflicts separately and leave those jobs open. Retain all answers privately. Replay with both arrays and check readyForHandoff after export. An approved edit alone does not resolve other objections.

## Сверка охвата при позднем обязательстве / Late obligation coverage

Исходный FAIL с `pendingObligations` мог получить вердикт ещё до регистрации обязательства. Этот вердикт остаётся в истории. Сохрани сессию и ответы отдельно. Закончи очередь и повторы недоступных заданий. Используй тот же снимок, карту и проект.

1. Найди новую проверку с `obligation` и независимым `confirmed`. Если её нет и вывод по этому основанию ещё не вынесен, запроси адресную проверку. В примере F4.1 — старый ключ. Флаг можно повторить для разных ключей. Учти лимит программы. Выполни обычный follow-up по focus и затем [независимую проверку](audit.md) через program. Сохрани последний остановленный снимок как session.json.

```sh
python3 praxislint.py program --revisit-obligation F4.1 --revision "$REV" --expect-map map.json --project project.json < stopped.json > next.json
```

2. Сверь оба ключа в `program --export`. Для одной однозначной замены запиши в edits.json старый key, новый replacement, ID автора новой проверки и seal последней сессии. Выполни команду `revise --edits` из начала руководства. В старой записи нет нового допуска, даже если тексты совпадают.

```json
[{"key":"F4.1","replacement":"F12.1","editor":"writer","token":"seal из session.json"}]
```

3. Отдай только назначение `coverage` и разрешённые источники отдельному рецензенту. Исключи обоих авторов, составителя пары и предыдущего проверяющего. Рецензент сверяет original, claim и полные входные условия conditions с первоисточниками. Проверь каждый путь, условие, источник обязательства, последствие, исправление и критерий приёмки. Попытайся найти потерянный случай. Для полного охвата в reviews.json нужны основание, пояснение охвата и контрпример. Возьми token из задания, key из original.

```json
[{"key":"F4.1","token":"из coverage","reviewer":"peer","independent":true,"decision":"confirmed","source":"terms.md:8 и decode.py:14","coverage":"Длина сверяется до выдачи кадра на единственном входе, включая обрыв тела","counterexample":"Полный однобайтный кадр принимается"}]
```

4. При несогласии верни `disputed`, при недостатке данных — `unknown` и укажи причину в source. Без независимого ответа оставь задание открытым. Используй `revise --edits … --reviews … --export` и передай один полученный отчёт в Brief, backlog и планирование. Старая запись видна в `amendment.suspended` при подтверждении. Обычный экспорт сессии остаётся прежним. Не переноси старые ref и согласия на новое основание. Проверь остальные блокировки и решение владельца.

Автоматически проверяется только узкий случай «один к одному». Нужно одно явное позднее обязательство на всех тех же путях объекта, то же правило, профиль, аспект, свидетельство и неизменная задача. Расхождения, частичный охват, разные эффекты, привязка к сценарию или группе гарантий требуют отдельного разбора. Оставь удержание целиком. Не подгоняй формулировки под сравнение.

**English.** Finish the queue and unavailable retries. Use the optional command above only for a missing bound check. Complete the normal follow-up and independent verify jobs. Preserve the latest stopped session. For a single unchanged failure with the same evidence, target, paths, conditions and effect, pair the old key with the newly confirmed replacement in edits.json. Use the new author's ID and session seal. Run revise with --edits. Give only the coverage job and authorized evidence to a separate reviewer who neither authored nor verified the findings nor proposed the pair. Compare original and claim under the full conditions. Check every effect and acceptance case against the obligation and look for a missed case. Use original.key and the job token. Confirm only full coverage with source, coverage rationale and counterexample as above. Otherwise use disputed or unknown with a reason in source. IDs and independence are declarations. Keep ambiguous, partial, scenario-linked or grouped cases on hold. Replay with both arrays and --export. Use that report for the backlog, Brief and roadmap. Check readyForHandoff and owner consent separately.
