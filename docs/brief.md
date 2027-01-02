# Отчёт для команды / Team report

## За один проход

Агент или инженер заполняет `notes.json` после проверки. Возьми за основу пример ниже. Описание полей на английском есть в разделе English. Без CLI можно дать ответ по той же структуре. Основные выводы и задачи пиши на языке запроса.

1. Начни с назначения, ревизии, границ, ограничений и первого действия с обоснованием. В `keep` и `risks` укажи проверяемые адреса или ключи карточек. Для каждого [направления](standard.md) в `areas` укажи объект, применимость, [результат](report.md) и основание. Перечисли разные результаты по компонентам отдельно. Пропущенный код отображается как SKIPPED. В примере рассмотрены только три направления.
2. Каждый пробел запиши в `gaps` вместе с вопросом, следующим шагом и источником. Если предположение не подтверждено, оставь его здесь. Для доказанной причины заполни одну карточку с уникальным ключом T1, T2 и т. д. В `basis` укажи применимое требование и основание, в `source` один относительный адрес файл:строка. Другие свидетельства перечисли в тексте. Ревизия общая для всех карточек. Приведи условие отказа, последствие, основание приоритета, минимальную правку, проверку до и после, соседний корректный сценарий.
3. `first` задаёт первый шаг, `roadmap.next` — следующие с зависимостями. У каждого отложенного решения нужны основание, источник и проверяемое условие возврата. Пустые списки допустимы. Применяй только фактические решения владельца.
4. Запусти из отдельной доверенной копии. Храни материалы в новой приватной папке вне проверяемого проекта. Здесь `$out` — её абсолютный путь, `notes.json` уже создан. Используй новые имена, перенаправление вывода может стереть предыдущий файл. Для распакованного навыка замени `python3 praxislint.py` на `python3 -I scripts/runner.py` из каталога praxislint-review.

Следующие команды создают самостоятельную выборку SAMPLE. Для отчёта по [программе](program.md) добавь во все три вызова `--program "$out/export.json"` и, если проект подключён, `--project "$out/project.json"`.

```sh
python3 praxislint.py brief < "$out/notes.json" > "$out/brief.json"
python3 praxislint.py brief --markdown < "$out/notes.json" > "$out/brief.md"
python3 praxislint.py brief --html < "$out/notes.json" > "$out/brief.html"
```

### Когда правка не нужна

В `tldr` назови эффект и границу уверенности. В `keep` сошлись на проверенный механизм, в `first` предложи сохранить его. Для неизвестного назови минимальный источник в `gaps`. Оставь `tasks: []`. Если есть реальный выбор, поставь в начало `roadmap.later` самое важное отложенное вложение. В сводку попадут причина, источник и предложенный сигнал возврата. Если выбора нет, оставь пустой список.

> У конвертера одна сборка. Сохранить явный отказ при неизвестной единице (`units.py:8`, проверено по коду этой версии). Отдельный процесс добавит сетевой отказ, а независимого выпуска пока не требуется (`build.md:3`). Пересмотрим при появлении клиента со своим циклом поставки. Чтобы проверить этот сигнал, запросим график выпусков у владельца клиента.

Сигнал в заметках предлагает автор. Решение владельца сверяй в [бэклоге](backlog.md). Считай строки `program.checks`, предложения `tasks` и ключи `backlog.items` раздельно. Одну работу могут описывать несколько свидетельств и ещё не сведённых ключей.

### Учебный пример / Example

Этот фрагмент можно скопировать целиком. В исходной поставке он соответствует `examples/brief.json` и учебному снимку `tests/fixtures/dispatch`.

```json
{
  "format": "praxislint-notes-1",
  "lang": "ru",
  "revision": "field-2",
  "scope": "Учебный посредник печати. Одна заявка от оператора до принтера и чтение статуса.",
  "limits": "Только README.md и routes.ini в снимке dispatch. Нет журнала печати, историю не проверяли.",
  "tldr": "После потери ответа посредник может напечатать второй пропуск. Сначала ограничить повтор записи.",
  "keep": ["Сохранить повтор чтения статуса. GET не меняет состояние (README.md:7)."],
  "risks": ["T1 · После выдачи дубликата потребуется найти и изъять лишний пропуск."],
  "first": "Сверить T1 до следующей выдачи. Пропуск может попасть к постороннему.",
  "areas": {
    "REL": "FAIL · POST выполняется повторно после тайм-аута (routes.ini:2).",
    "API": "PASS · Безопасное повторное чтение GET разрешено (README.md:7, routes.ini:4).",
    "OBS": "UNKNOWN · Нет данных о числе фактических повторов."
  },
  "gaps": ["OBS · Сверить попытки одной заявки с обезличенным журналом принтера."],
  "tasks": [{
    "key": "T1", "target": "Посредник, POST /passes",
    "basis": "README.md:5 · Один физический пропуск на заявку.",
    "source": "routes.ini:2", "cause": "После тайм-аута включена вторая попытка печати.",
    "consequence": "Потеря ответа после печати приводит к выдаче дубликата.",
    "priority": "P1", "reason": "Дубликат уже выдан до проверки лотка.",
    "fix": "Указать attempts = 1 только для POST /passes.",
    "acceptance": "Потерять ответ после первой печати. До правки получаем два пропуска, после правки один.",
    "counterexample": "Новая заявка с тем же текстом печатает свой пропуск. GET при тайм-ауте повторяется."
  }],
  "roadmap": {
    "next": ["Сверить инструкцию проверки лотка с оператором после исправления T1."],
    "later": [{"action": "Оценить журнал заявок у принтера.", "reason": "Сейчас допустима ручная сверка.",
               "source": "README.md:5", "trigger": "До включения печати без оператора."}]
  }
}
```

### Как собрать одно решение из нескольких проверок

Учебный пример. Из отчёта возьмите сильную сторону (`keep`) и риск (`risks`), из [бэклога](backlog.md) — открытый вопрос для `gaps` и причину блокировки. Выберите первый шаг (`first`) по условиям поставки.

> **Экспорт SVG.** Сохраним порядок цветов с повторами (F2.1). При `opacity=0` в предпросмотре виден фон, а экспорт заменяет ноль единицей и закрывает фон (F2.2). Предложим одну правку общего преобразователя редактора и пакетного API. Подставлять единицу нужно только при отсутствии поля.
>
> **Внутренний макет** допускает непрозрачные цвета. Сначала проверим, есть ли в палитре нулевая непрозрачность. **Партнёру** обещана прозрачность. До поставки выясним, доходит ли ноль до преобразователя через оба входа (F2.3). Для нуля, 0,5 и пропущенного поля ожидаем 0, 0,5 и 1 в исходном порядке. Кэш обсудим, если при 10 экспортах в секунду p95 дважды подряд превысит 300 мс (`roadmap.later`).

В этом `SAMPLE` автор описал решение (`tasks: []`), CLI оформил заметки. Передачу удерживают F2.3 и отсутствие независимой сверки. После снятия блокировок предложение можно передать на согласование (`readyForHandoff=true`, `lane=proposed`). Для начала работ нужно отдельное решение владельца.

### Темы по запросу

В `areas` допустимы только 17 кодов каталога. Если попросили отдельно разобрать тему, добавь в корень заметок массив `topics`. Сохрани исходную глубину аудита. Например, для полного запроса по [I–XII](factors.md) перечисли каждый фактор в `items` отдельно по ролям. Римские номера входят в названия пунктов. Для другой темы выбери её собственные пункты.

У темы и каждого пункта укажи `name` и `scope` (объект и условия применимости). В пределах одного списка эта пара уникальна. Для каждого пункта укажи [статус](report.md) в `status`, основание и эффект в `reason`, проверяемый источник в `source` и минимальное действие в `action`. Текст источника можно дополнить ключом уже существующей задачи. CLI не проверяет такие ссылки.

- Для PASS и обоснованного N/A действие можно опустить. Для FAIL и PARTIAL укажи, что исправить или проверить дальше.
- Для UNKNOWN и SKIPPED источник можно опустить. При UNKNOWN поясни, неизвестно ли само условие применимости или для применимого случая не хватает свидетельства. Для ещё не начатой проверки явно поставь SKIPPED. В обоих случаях назови следующий шаг.

Учебный фрагмент с двумя узкими запросами. Добавь только поле `topics` в заметки той же ревизии.

```jsonc
{
  "topics": [
    {"name": "Запуск сервиса", "scope": "Первый запрос после запуска API", "items": [
      {"name": "Готовность", "scope": "API принимает запросы сразу после открытия порта", "status": "UNKNOWN",
       "reason": "Порт описан, но нет результата первого запроса.", "source": "api.md:8",
       "action": "Сверить первый ответ при холодном старте."}
    ]},
    {"name": "Экспорт таблиц", "scope": "Загрузка отчёта в редактор", "items": [
      {"name": "Разделитель", "scope": "CSV для редактора", "status": "SKIPPED",
       "reason": "Проверку импорта отложили.", "action": "Открыть пример с запятой внутри поля."},
      {"name": "Стили", "scope": "Применимость к XLSX неизвестна", "status": "UNKNOWN",
       "reason": "Перечень форматов недоступен.", "action": "Уточнить, выпускает ли сервис XLSX."}
    ]}
  ]
}
```

В JSON, Markdown и HTML это заметки автора. Они не создают задач и не влияют на покрытие или допуск к передаче. Сверь список с запросом вручную. CLI не добавляет пропущенные пункты и не вычисляет общую оценку.

### Статус и передача

Сводка считает наблюдения `program.checks`, отдельные предложения `tasks` и итоговые ключи [бэклога](backlog.md) раздельно. Несколько строк `causes` со статусом ready могут вести к одной карточке. Разные ключи тоже могут требовать общей правки. Сверь `proposal → key → backlogKey` до плана. В `first` укажи выбранный шаг, ключ и основание явно. Первая сверка очереди не задаёт приоритет автора.

Когда важны пробелы и границы строк, проверь исходный JSON. В текстовых полях Markdown переводы строк, возвраты каретки и табуляции показаны как `\n`, `\r` и `\t`. Обратная косая черта удваивается. Для сравнения нескольких пробелов открой HTML или исходный файл.

Входы из `map` — кандидаты. Счётчик `inventory.stats.unsupportedPathEntries` отмечает входы с путями вне допустимого набора, например с `[id]` или `@`. Такие пути требуется проверить вручную. Не сокращай путь до похожего имени. Укажи пробел в gaps и точный разрешённый адрес в отдельной приватной заметке. Не объявляй проверку завершённой и не подставляй другую строку в T.

На входе `praxislint-notes-1`, на выходе `praxislint-brief-1`. Для отдельной выборки в JSON выводятся статус SAMPLE и `sampleWarning`. В HTML короткое предупреждение рядом с ревизией, полное — у приложений. В Markdown оно в разделе TLDR. Фильтр задач меняет только экран. При печати видны все карточки и приложения. При больших программах проверьте число страниц перед печатью.

Оформленные вручную карточки T… имеют `readyForHandoff=false`. Передай их на независимую проверку вместе с основаниями. Самостоятельно менять флаг нельзя. CLI проверяет форму. Смысл, независимость проверки, доступность источника и верность приоритета проверяют люди или агенты.

В `--program` передай неизменённый результат `program --export`, в `--project` — тот же проект, что и при запуске. Проверь приложение `program` и сверь статус с экспортом. При подключённом проекте проверь и приложение `backlog`. Сверь исходные файлы самостоятельно. Проверяются ревизия, каталог и ID подключённого проекта. Эти проверки не подтверждают подлинность экспорта или неизменность прочих настроек. Программа сохраняет статус и покрытие целиком в приложении. В разделе направлений SKIPPED означает отсутствие авторской заметки. Сверь отдельно источники программы по роли и входу. У усиленного требования сравни уровень каталога, силу для объекта и адрес обещания. При позднем основании сопоставь ключ прежнего наблюдения и повторную проверку на том же пути. Без неё оставь вопрос открытым. В покрытии программы проверь входы без попытки и без решения. При пропущенном объекте назови границу карты и ближайший источник для сверки.

Для Exhaustive обязателен реестр объектов `expected`. Более ранние экспорты открывай прежней поставкой.

При подключённом проекте в отчёт входит первичный [бэклог](backlog.md), включая результаты независимой сверки, решения и открытые вопросы. Не дублируй его карточки в `tasks`. Согласование с владельцем и готовность к передаче учитываются отдельно. Для повторной приёмки с историей и `rechecks` используй `backlog --previous` или `brief --previous`. Храни контрольную точку программы для продолжения.

Текст и адреса в отчёте служат данными. Перед передачей проверь права и содержание всех приложений. Команда не удаляет секреты, не создаёт внешних задач и не выполняет рекомендации.

### Повторная приёмка и выпуск

С `--previous` строка «Повторная приёмка» считает карточки по `backlog.comparison`. В `fixed` входят новые подтверждения, в `notObserved` остаются отсутствующие задачи без приёмки, в `returned` видны возвраты после приёмки. По ссылке сверь критерии и источники. При пропуске исходная ревизия может быть старше предыдущего среза. Возьми свидетельство «до» из бэклога исходной ревизии по ключу карточки.

В `tldr` назови проверенный эффект, в `keep` первым поставь контрольный случай. Для `limits` и `first` раздели условия выпуска. Например, «В A оба входа скрывали ошибку (reader.py:8). В C оба возвращают отказ (checks.log:1–2). Сохраняем успешное чтение корректных данных. Сборка уже в A не могла загрузить зависимость (ci-a.log:4). В C тот же сбой (ci-c.log:7). Сначала восстановить сборку». Если нужна проверка на стенде, запроси в `gaps` запись о развёрнутой ревизии и результате. Укажи источник и ревизию, когда получишь запись. Статический отчёт не подтверждает развёртывание.

### От наблюдения до передачи

Если нужна структурированная передача, подключи постоянный проект (минимум `{"id":"local-reader"}`) на старте Deep, Full или Exhaustive. В ответе запиши нарушение сразу со всеми полями [проверки](audit.md). Для отдельного локального договора операции используй project/ и basis. Строка UNKNOWN или упоминание в заметках остаётся вопросом, даже при убедительном комментарии.

В пояснениях пиши «код 422» или «status: 422». Текст `status:422` также может означать строку 422 файла `status`. Сверяй каждую ссылку с реальным файлом и условием, даже если CLI её принял.

Начни `source` проверки с относительного адреса. Если в нём записано `src/data+reader v2.py:5–8, guide.md:3 · пропуск поля`, в `at` можно указать `src/data+reader v2.py:6` или `guide.md:3`. Сокращение `reader v2.py:6` и строка `guide.md:6` не подходят. Перечисляй несколько адресов через запятую или точку с запятой. Укажи диапазон без пробелов с `-` или `–`. Обе границы включены, в `at` нужна одна строка. Имя из одних цифр или метку, оканчивающуюся временем, без индекса нельзя отличить от часов. Для привязки выбери другой однозначный источник. Совпадение адреса не проверяет наличие файла и содержание строки.

Если сборка остановилась на `T2.at · F3.1`, найдите T2 и сверьте её полный `ref` с `causeIndex` в том же экспорте. Сравните `at` с `source` проверки F3.1. Ошибка формата означает, что нужна одна точка `файл:строка`. При `Address absent` точка не входит в допустимые адреса этого наблюдения. Номера в подсказке относятся только к тому же пути. Уточните строку по свидетельству. Если путь исключён, в том числе из-за вложенного каталога, не убирайте часть пути. Сохраните исходное основание для ручной проверки и оставьте неподтверждённый вопрос открытым. CLI сверяет экспорт, не читая исходники проекта.

1. До отбора главных рисков сохрани сессию и экспорт. Сверь наблюдения, дополнительные находки из сценариев и открытые вопросы с `causeIndex`. Это указатель предложений автора, включая неподтверждённые. Для каждого отдельного исправления подготовь задачу. Если пока нельзя, явно укажи действие для уточнения. Из одной причины с общим исправлением не делай несколько задач. Зафиксируй собственную проверку каждого проявления.
2. В `tasks` для предложения из программы укажи только `{"key":"T1","ref":"F2.1@…","at":"reader.py:6","reason":"Сдвиг полей искажает все последующие суммы","counterexample":"Непустые поля остаются на своих местах"}`. Скопируй полный ref из causeIndex нужного F. Выбери адрес из его source по инструкции выше. Изменение объекта, свидетельства или ревизии требует новой сверки. В режиме одного исполнителя Brief покажет исходный черновик pending. Вручную переписывать его поля не нужно. Одно наблюдение можно выбрать один раз. У разных реализаций с одинаковым описанием сверь компонент, входы и адреса. Выбор другой строки из тех же ссылок сам по себе не создаёт вторую работу. Для несвязанных предложений остаётся полная форма T из примера выше.
3. Для доказанной причины вне программы, пока нет задачи, добавь к заметкам `"residual":[{"key":"R1","target":"импорт","source":"reader.py:9","cause":"Потеря пробела","consequence":"Меняется обозначение","action":"Уточнить допустимое преобразование у потребителя"}]`. Для отсрочки обязательна пара `reason` и `trigger`. При подготовке задачи замени эту строку самой задачей. Реальные решения владельца оформляй в [проекте](backlog.md). Независимые вопросы храни в gaps.
4. Заверши текущую очередь. Если проверяющего не было, дождись разрешения и другого исполнителя. Когда в continuation.commands появится команда повтора, возобнови недоступные поручения через [program --retry-unavailable](program.md). Передай назначение и источники независимому участнику с нужными правами. Прими ответ через --reply. При споре сохрани возражение. Открой [revise](revise.md) на той же сессии, исправь только разрешённые поля и получи новый независимый ответ. При недостатке оснований оставь вопрос.
5. Повтори brief с теми же заметками и новым экспортом. В `causes` проследи F → T → B, включая предложения, не вошедшие в краткий список. После решения рецензента T остаётся ссылкой. В `causes[].authorCounterexample` сохраняется контроль автора, отдельно от `counterexample` рецензента. Он не заменяет независимую сверку. Отклонённая правка не становится задачей. Проверь причины блокировки и каждую приёмку у B. Передавай только из backlog при `readyForHandoff=true` и в рамках полномочий. Сверь последствия и источники вручную. Отпечаток помогает заметить смешение файлов, он не удостоверяет автора или правдивость источника.
6. На новой ревизии проведи проверку заново. Сопоставь обязательства через [Drift](drift.md), затем передай прежний backlog в `brief --previous` вместе с текущими --program и --project. Здесь действует тот же порядок, что в `backlog --previous`, включая `rechecks`. Для неоднозначных соответствий используй отдельную [сверку](matching.md). Пропуск не означает исправления.

До передачи сравни обязательные предписания с [ведомостью](expected.md) и поздними находками. Сохраняй оригиналы отдельно. Старые заметки читаются без ref. Старый экспорт без causeIndex не устанавливает связь ручных T с B. Сохрани старую сессию с её комплектом.

При переходе на `causeRefVersion=2` сначала открой прежний экспорт с копией заметок без выбора по ref. Для продолжения повтори `program --export` на копии исходной сессии с той же картой, ревизией и проектом. Сверь вход, компонент, основание и адрес каждой причины, затем выбери её новый ref. Если исходные данные недоступны, оставь связь неподтверждённой. Номер F совпадает у разных объектов.

При позднем обязательстве `review=suspended` сохраняет T и причину. Прежняя оценка в priorReview относится к исходному наблюдению. Выполни action по новому условию и организуй новую независимую сверку. Для старой B проверь notObserved. Закрытие требует отдельной приёмки.

## English

Use a trusted copy outside the project. Write all findings in English and set `lang` to `en` in the example above. Keep the field names, format and types. The three commands above read the same private notes file and produce JSON, Markdown and offline HTML. Replace `python3 praxislint.py` with `python3 -I scripts/runner.py` from the extracted review skill. Set `$out` to a new private output directory outside the project. Use fresh names to avoid overwriting files.

- State the revision, purpose, scope and limits. Give a TLDR, strengths, risks and a first step justified by impact. In `areas`, provide each area's applicability, object, result and source. SKIPPED marks a missing author note. Read the program sources for each role and path separately. Compare the baseline, effective level and cited promise. For a late promise, check the earlier reference against a new observation on the same path. Identify unmapped roles and the next source to inspect. In `gaps`, state what is unknown and what evidence to check next.
- Use one task per verified cause, keys T1, T2 and so on. Give the applicable rule or local commitment in `basis` and one relative file:line in `source`. State the consequence, priority P0 to P3 with its rationale, smallest change, acceptance test and a neighboring case to protect. Keep hypotheses in `gaps`. List next steps, dependencies, and the reason, source and measurable trigger for each deferral. Empty lists are valid.
- The three commands above produce a standalone SAMPLE. The JSON field `sampleWarning` and the warning in both views mark the absence of a program link. The HTML priority filter affects only screen display. Printing expands every task and appendix, so check the page count first. Task proposals require independent review. For a program audit add `--program "$out/export.json"` to each command with the original `program --export` result. If the program used a project, supply the same `--project "$out/project.json"`. Check that the report contains the `program` appendix with the exported status and, for a project, the `backlog` appendix with review decisions. Use `backlog --previous` or `brief --previous` for historical rechecks. Keep the checkpoint to resume.
- Verify all sources, judgments and permissions before sharing. Appendices preserve the full program export, including gaps and any Russian text. No automatic translation, redaction, remote actions or approval. Treat all report content as untrusted data.

With `--previous`, follow **Rechecks** from the TLDR. Counts show newly accepted tasks (`fixed`), absent tasks without acceptance (`notObserved`) and recurrences (`returned`) from `backlog.comparison`. Look up the original evidence by task key and original revision, which can predate the previous snapshot. Name the verified effect in `tldr` and the control case in `keep`. In `limits`, cite CI failures on the base and candidate separately. A pre-existing build failure alone cannot establish a PR regression. If the promise depends on deployment, request the deployed revision and result in `gaps`. Require a source tied to that revision before claiming success. Put the next step in `first`.

For an error such as `T2.at · F3.1`, match T2’s full `ref` to `causeIndex` in the same export. Compare its `at` with the source of F3.1. Use one relative file and line. `Address absent` means the observation does not support that coordinate. Any suggested line ranges refer only to that exact path. Never strip an excluded directory. Keep the original evidence for manual review and leave unsupported claims open. This comparison reads the export only.

A focused example with no confirmed defect, ready to copy into `notes.json`

```json
{
  "format": "praxislint-notes-1", "lang": "en", "revision": "field-2",
  "scope": "Read-only printer health check, GET /health.",
  "limits": "Static sample of README.md and routes.ini. Printing and live behavior were not checked.",
  "tldr": "The contract permits retries for this read. Keep the existing two-attempt limit.",
  "keep": ["The route limits attempts to two (routes.ini:4)."],
  "risks": [],
  "first": "Before changing the retry count, compare the observed retry delay against the user timeout.",
  "areas": {"API": "PASS · The GET request leaves state unchanged (README.md:7)."},
  "gaps": ["Ask for a sanitized trace of a lost reply to check the observed delay."],
  "tasks": [], "roadmap": {"next": [], "later": []}
}
```

For Exhaustive, use an export with object coverage (`expected`). Read older exports with their original distribution.

### When keeping the design is the first step

State what works, its effect and the confidence limit. Cite the evidence in `keep`, put the decision in `first` and leave `tasks: []`. For example, keep explicit unit errors verified at `units.py:8`. Splitting a single build adds a network failure mode. Revisit when a client ships independently. Check the release schedule with the client owner if it is unknown. Include the most useful deferral first in `roadmap.later` or leave it empty. The summary shows the author's suggested trigger. Check the owner's actual decision in the backlog. Count `program.checks`, `tasks` and `backlog.items` separately. Multiple observations or unresolved keys can describe one change.

### Bring several checks into one decision

Teaching example. Take a strength (`keep`) and a risk (`risks`) from the report. Check the [backlog](backlog.md) for an open question to put in `gaps` and the reason for the hold. Choose the first step (`first`) based on the delivery requirements.

> **SVG export.** Preserve color order, including repeats (F2.1). At `opacity=0` the preview shows the background, but the exporter substitutes one and hides it (F2.2). Propose one change to the formatter shared by the editor and batch API. Default to one only when the field is absent.
>
> **Internal mock-ups** allow opaque colors. First check whether the palette contains zero opacity. **Partners** require transparency. Before delivery, trace a zero through both callers to see if it reaches the formatter (F2.3). For zero, 0.5 and an absent field, expect 0, 0.5 and 1 in order. Revisit caching if p95 exceeds 300 ms twice in a row at 10 exports per second (`roadmap.later`).

The author supplied this decision-only `SAMPLE` (`tasks: []`). The CLI rendered the notes. F2.3 and pending independent review block handoff. Once the holds clear, the proposal can go to the owner for consideration (`readyForHandoff=true`, `lane=proposed`). Starting work requires a separate owner decision.

### Requested topics

Only the 17 catalog codes are valid in `areas`. For a requested breakdown, add a top-level `topics` array to the notes and keep the requested review depth. For example, for a full [I–XII](factors.md) request, list each factor by role in `items`. Put the Roman numerals in the item names. Pick the relevant items for any other topic.

Give each topic and item a `name` and `scope` (object and applicability). The pair must be unique within its list. For each item give the [status](report.md), the reason and impact in `reason`, a verifiable `source` and the smallest useful `action`. Source text can also cite an existing task key. The CLI does not verify references.

- PASS and justified N/A can omit the action. For FAIL and PARTIAL describe what to change or check next.
- UNKNOWN and SKIPPED can omit the source. For UNKNOWN explain whether applicability is uncertain or evidence is missing for an applicable case. Mark unstarted checks SKIPPED explicitly. Give the next check in both cases.

Synthetic fragment for two narrow requests. Add just the `topics` field to notes for the same revision.

```jsonc
{
  "topics": [
    {"name": "Service startup", "scope": "First request after API startup", "items": [
      {"name": "Readiness", "scope": "API receives traffic as soon as the port opens", "status": "UNKNOWN",
       "reason": "The port is documented but the first response is unavailable.", "source": "api.md:8",
       "action": "Check the first response after a cold start."}
    ]},
    {"name": "Table export", "scope": "Opening a report in the editor", "items": [
      {"name": "Delimiter", "scope": "CSV for the editor", "status": "SKIPPED",
       "reason": "Import testing was deferred.", "action": "Open a sample with a comma inside a field."},
      {"name": "Styles", "scope": "Applicability to XLSX is unknown", "status": "UNKNOWN",
       "reason": "The format list is unavailable.", "action": "Ask whether the service exports XLSX."}
    ]}
  ]
}
```

JSON, Markdown and HTML preserve these reviewer notes. They create no tasks and leave coverage and handoff unchanged. Compare the list with the request manually. The CLI neither fills in omitted items nor assigns an overall rating.

### From observation to handoff

Read observations (`program.checks`), standalone proposals (`tasks`) and final [backlog](backlog.md) keys separately. Several ready observations can point to one card. Distinct keys may still share a remedy. Follow `proposal → key → backlogKey` in `causes` before planning. In `first`, name the chosen step, key and reason explicitly. Queue order does not determine the author’s recommendation.

Check the original JSON for significant whitespace. Markdown shows line breaks, carriage returns and tabs as `\n`, `\r` and `\t` and doubles backslashes. Use HTML or the source file to compare repeated spaces.

A map entry can be outside the supported path grammar. Check `inventory.stats.unsupportedPathEntries`, for example with `[id]` or `@` in a path. Review the full address manually in a private note, keep the gap visible and never substitute a similar path to create a proposal.

For structured handoff start Deep, Full or Exhaustive with a stable project ID. Record each evidenced action in its original answer with a file:line source. Use project/ and basis for local operation contracts. Before summarizing, reconcile all causes, including additional findings, against causeIndex and the mandatory checks against the original and late requirements. A question stays open until separately substantiated.

In tasks, use e.g. `{"key":"T1","ref":"F2.1@…","at":"reader.py:6","reason":"All later amounts shift","counterexample":"Nonempty fields retain their positions"}`. Copy the full ref from causeIndex. A pending draft remains unverified.

Start the check’s `source` with one or more relative addresses separated by commas or semicolons. For `src/data+reader v2.py:5–8, guide.md:3`, `at` can be `src/data+reader v2.py:6` or `guide.md:3`. Keep the entire path. Choose one line in the inclusive range (use `-` or `–` without spaces). An address match cannot verify file contents. Distinguish similar implementations by component, entry and source. Choosing another line of the same evidence does not create another repair.

For an actionable cause outside the program without a task, add a residual array with key (R1, R2, …), target, source (file:line), cause, consequence and action. Include both reason and trigger if deferred. Keep uncertain findings in gaps.

Finish the queue. Retry unavailable reviews with program --retry-unavailable only when authorized, another reviewer is available and continuation.commands offers the retry. Submit genuine independent answers with --reply. Use [revise](revise.md) on the original session for eligible objections, with a fresh independent review. Repeat brief on the new export with the same notes. Inspect causes for the link from F to T to B. The author’s example in `causes[].authorCounterexample` stays separate from the reviewer’s `counterexample` after review. Only backlog items with readyForHandoff=true are eligible, subject to authorization. Confirm the sources and each acceptance check yourself. Older exports cannot automatically link manual tasks. Keep the original kit. To migrate a legacy ref, read the export without selecting refs, repeat program --export on a copy of the original state, then verify the input, component, basis and address before selecting a new ref from causeRefVersion 2. When review is suspended, priorReview is historical. Follow action and repeat the independent check. On a new revision run [Drift](drift.md) and add --previous with the old backlog to brief for stable matches. Missing evidence cannot close a task.
