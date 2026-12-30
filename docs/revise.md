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

Сначала запроси состав по исходному ключу из `program --export`. В `checks` видны участники, в `blockers` — что мешает сверке. При конфликте проверь `program --conflicts` и разделяй гарантии через `--bind` только по первичным свидетельствам.

```sh
python3 praxislint.py revise --coverage F4.1 --revision "$REV" --expect-map map.json --project project.json < session.json > scope.json
```

1. Найди новую проверку с `obligation` и независимым `confirmed`. Если её нет и вывод по этому основанию ещё не вынесен, запроси адресную проверку. В примере F4.1 — старый ключ. Флаг можно повторить для разных ключей. Учти лимит программы. Выполни обычный follow-up по focus и затем [независимую проверку](audit.md) через program. Сохрани последний остановленный снимок как session.json.

```sh
python3 praxislint.py program --revisit-obligation F4.1 --revision "$REV" --expect-map map.json --project project.json < stopped.json > next.json
```

2. Сверь оба ключа в `program --export`. Для сценария, разделённых гарантий или нескольких проверок перейди к разделу «Весь набор» ниже. Для одной однозначной замены без этих связей запиши в edits.json старый key, новый replacement, ID автора новой проверки и seal последней сессии. Выполни команду `revise --edits` из начала руководства. В старой записи нет нового допуска, даже если тексты совпадают.

```json
[{"key":"F4.1","replacement":"F12.1","editor":"writer","token":"seal из session.json"}]
```

3. Отдай только назначение `coverage` и разрешённые источники отдельному рецензенту. Исключи обоих авторов, составителя пары и предыдущего проверяющего. Рецензент сверяет original, claim и полные входные условия conditions с первоисточниками. Проверь каждый путь, условие, источник обязательства, последствие, исправление и критерий приёмки. Попытайся найти потерянный случай. Для полного охвата в reviews.json нужны основание, пояснение охвата и контрпример. Возьми token из задания, key из original.

```json
[{"key":"F4.1","token":"из coverage","reviewer":"peer","independent":true,"decision":"confirmed","source":"terms.md:8 и decode.py:14","coverage":"Длина сверяется до выдачи кадра на единственном входе, включая обрыв тела","counterexample":"Полный однобайтный кадр принимается"}]
```

4. При несогласии верни `disputed`, при недостатке данных — `unknown` и укажи причину в source. Без независимого ответа оставь задание открытым. Используй `revise --edits … --reviews … --export` и передай один полученный отчёт в Brief, backlog и планирование. Старая запись видна в `amendment.suspended` при подтверждении. Обычный экспорт сессии остаётся прежним. Не переноси старые ref и согласия на новое основание. Проверь остальные блокировки и решение владельца.

### Весь набор / Complete set

При пустом `blockers` возьми объект `edit` из scope.json. Сохрани его в массиве edits.json, заполнив только `editor` и ID участников по ключам в `authors` и `verifiers`. Если прежний вывод был приостановлен до сверки, для него нет проверяющего. Не добавляй его. Сохрани `replacements` целиком в исходном порядке. Получи задание `coverage` командой с `--edits`.

Новый независимый рецензент сверяет `original` со всеми `claims`, условиями, обязательством, источниками, гарантиями и каждым связанным сценарием. Проверь один и тот же объект, правило, пути, причину, последствие и исправление. Сохрани прежнюю приёмку хотя бы в одной проверке и проверь все дополнительные. Для каждой связи объясни охват. Для уточнения аспекта укажи, почему исходное условие сохранилось. При сомнении оставь весь набор открытым по шагу 4.

Для `confirmed` добавь к ответу шага 3 массив `links`. Общий вывод и контрпример должны относиться ко всему набору. Пример значения `links` для записи пакета при сбое хранилища.

```json
[
  {"key":"F5.1","originalAspect":"commit","aspect":"commit","relation":"same","decision":"confirmed","source":"sink.py:8","coverage":"Сбой записи возвращается вызывающему до подтверждения пакета"},
  {"key":"F6.1","originalAspect":"commit","aspect":"commit-retry","relation":"refines","refinement":"Повтор вызывает ту же запись с тем же условием ошибки","decision":"confirmed","source":"sink.py:8","coverage":"Повтор при заполненном хранилище тоже возвращает ошибку"}
]
```

Отсутствующий аспект обозначь `null`. По шагу 4 проверь итог. В сценариях `originalRefs` сохраняют старые ключи, `refs` ведут к новым проверкам. Если разные гарантии оставили несколько карточек, для одной работы нужна ещё [независимая сверка объединения](backlog.md) по `mergeToken`. Совпадения текста недостаточно.

**English.** Finish the queue and retries. Inspect the suspended key with `revise --coverage` above. Follow `blockers` and request `program --revisit-obligation` only for a missing finding. Complete follow-up and independent verification. Save the stopped session. For a single unchanged finding without scenario or guarantee links, the pair in step 2 remains valid. Otherwise put the returned `edit` in an array, filling the editor ID and every author and verifier ID. Keep the exact replacement list. Never invent a verifier for an unreviewed original.

Run with `--edits`. Give only the coverage job and authorized sources to a new reviewer independent of all authors, verifiers and the editor. Check the same rule, target, paths, conditions, obligation, evidence, cause, effect and fix. Verify every scenario, guarantee and acceptance case, including the original. Use original.key and the job token. Confirm the entire set with source, coverage and counterexample as in step 3. For plural `claims`, include one confirmed link per claim as above. Copy exact aspects (null if absent). Explain each refinement. Otherwise return disputed or unknown with a reason in source. IDs and independence are declarations. Replay with both arrays and `--export` for Brief, backlog and roadmap. Preserve the original session. Separate guarantees can still require an independent merge review. Check readyForHandoff and owner consent separately.
