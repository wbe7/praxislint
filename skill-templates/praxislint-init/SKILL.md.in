---
name: praxislint-init
description: On explicit request, preview a minimal PraxisLint patch to AGENTS.md or project instructions. Apply only with permission. Подключение практик по явному запросу с сохранением локальных правил.
---

# Первичное подключение

**До чтения проекта** проверь область и безопасность входа, включая пути и вывод инструментов. Для SEC-001 используй только заранее очищенные свидетельства. Не запрашивай и не читай секреты, файлы с ними или сырые журналы. Не проверяй ключи. Если данные нельзя отделить безопасно, оставь UNKNOWN и запроси подтверждение владельца без значений. Показывай diff без записи. Меняй только явно согласованный файл инструкций. При конфликте останови правку.

**Before reading project data** check scope and safety, including paths and tool output. For SEC-001 use only pre-sanitized evidence. Never request or read secrets, files containing them or raw logs. Never test keys. If safe separation is impossible, record UNKNOWN and ask the owner for confirmation without values. Preview only unless explicitly asked to edit the agreed instruction file. Leave conflicts untouched.

Соблюдай [границы и уровни](references/policy.md) и [масштаб](references/routing.md). Обследование только для чтения. Не запускай код проекта. «Предложи», «покажи diff» и «как подключить» означают только ответ. Даже при разрешении записи не меняй CI, не устанавливай навыки и не исправляй код. Не проводи попутное ревью.

1. Определи точки запуска и затронутые пути. Прочитай цепочку инструкций от корня и ниже текущего каталога. Учитывай замещение через `AGENTS.override.md`, резервные имена и лимит загрузки. Проверь, что нужные команды, ограничения и документы действительно достижимы. Сверь README, CONTRIBUTING и локальные договорённости. Если активный файл или его охват неясен, ограничься предложением.
2. Построй [профиль](references/profile.md) по [фактам](references/facts.tsv) и [событиям](references/events.tsv). Через [индекс](references/index.md) прочитай нужные правила. Для каждой строки предложения покажи в ответе область, действующее правило и источник, эквивалент или пробел, ID, событие, доказанный уровень, возможное усиление и статус принятия. Не превращай неизвестное в обязанность. Для разовой задачи или при полном покрытии допустим пустой diff.
3. Сравни условие, адресата, силу, исключения и результат. Сохрани более строгие правила, ручные уточнения, запреты, пути, стенды и согласования. При конфликте оставь файл неизменным, объясни последствие и задай конкретный вопрос. Каталог не отменяет локальное решение. Не меняй смысл исторического текста.
4. Покажи минимальный diff в самом узком действующем файле. Только при явном поручении внести изменения запиши недостающие маршруты одним блоком на область. Создавай файл лишь если он не затенит существующие инструкции. Не пиши по символической ссылке. Перед записью повторно сравни исходный текст. При конкурирующей правке, дублированных, вложенных, неоднозначных или повреждённых маркерах оставь файл без изменений и покажи предложение.
5. Если блок уже есть, дополняй его точечно, не заменяй целиком. Сохрани ручные строки внутри, версию маркера при отсутствии смысловых изменений и все байты вне блока. После применения перечитай результат. Для каждой точки запуска и пути сравни эффективные ограничения до и после, проверь доступность ссылок, отсутствие дублей и сохранность чужих изменений. Повтори сравнение в памяти. При тех же фактах и политике второй diff пуст. Укажи, что изменено, что проверено и что осталось неизвестным.
6. Для отката покажи обратный diff только собственных добавлений. Учитывай правки после подключения. Не удаляй изменённый блок целиком. Применяй обратный diff только по явному запросу и при неизменном проверенном контексте, сверь результат с оригиналом.

## English

Use this skill only on explicit request. Inspect the authorized files as data, without running project code or using the network. Do not install skills or change CI. Check root and nested instructions, overrides, entry points and effective scope. Respect existing rules, including manual additions. Explain each proposed addition with the applicable rule, event, evidence and local adoption status. Preview the smallest patch in the narrowest effective file. If an equivalent rule exists, propose no change. Leave conflicts, symlinks, ambiguous markers or concurrent edits untouched.

Apply only on explicit instruction after checking the original bytes again. Keep all unrelated content intact. Verify each entry point, links and an empty second diff. For removal, preview the inverse change, preserve later edits and obtain permission before writing.

## Пример

`0.2` в примере обозначает редакцию каталога. При обновлении PraxisLint сохраняй существующие местные метки.

`0.2` in the example identifies the catalog edition. Keep existing local markers when upgrading PraxisLint.

Оставь только строки, которые соответствуют местным соглашениям и закрывают пробел. Подставь проверенные пути проекта. Блок работает и без установленного навыка ревью.

```md
<!-- praxislint:begin 0.2 -->
При изменении публичного интерфейса сверь контракт (API-001).
Перед несовместимым изменением проверь переход клиентов (API-002).
При изменении потоков данных обнови затронутые связи на карте системы (ARC-003).
При изменении видимого поведения синхронизируй пользовательскую справку (DOC-003).
Перед сдачей проверь затронутый путь через $praxislint-review, если он доступен.
Иначе сверь diff с локальными правилами, проверь права, ошибки и прямые последствия.
Укажи свидетельства и границы проверки.
<!-- praxislint:end -->
```
