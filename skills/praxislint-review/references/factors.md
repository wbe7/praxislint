# Twelve-Factor App · I–XII

Для полного запроса разбери каждый фактор отдельно по применимым ролям. Сначала установи, что собирают, что развёртывают и где живёт состояние. Предложи сохранить обоснованное решение, исправить подтверждённое отклонение или проверить конкретный пробел. Сопоставление с каталогом частичное. Локальный контракт и точный источник достаточны для наблюдения без ID.

Для каждого фактора укажи объект и применимость, адрес свидетельства на ревизии или точную границу доступных данных, вывод с основанием, последствие и действие. Объясни неприменимость. Не переноси вывод на соседнюю роль. Не выставляй общий балл и не навязывай технологию. Закончи тем, что следует сохранить и с чего начать улучшения.

For a full request cover every factor by deployable role. Give the object, applicability, a verifiable source at the chosen revision or a precise evidence gap, a reasoned conclusion, impact and action. Explain exclusions. A specific request for evidence or preserving a good design can be enough. Do not force a catalog ID or an overall score. End with strengths and priorities.

В [Brief](brief.md) добавь запрошенный разбор в `topics`. Назови фактор в `items[].name`, роль и границы применимости укажи в `items[].scope`. В `areas` оставь коды каталога.

In [Brief](brief.md), use `topics` for the requested breakdown. Put the factor in `items[].name` and the role and applicability in `items[].scope`. Keep `areas` for catalog codes.

| № | Что установить | What to establish |
|---|---|---|
| I | **Кодовая база.** Свяжи исходную ревизию каждой роли с её установками. Проверь, как различаются версии. | **Codebase.** Trace each deployed role to its source revision and compare deployments. |
| II | **Зависимости.** Сверь объявление и изоляцию пакетов, системные библиотеки и скрытые требования к среде. | **Dependencies.** Check declarations, isolation, system libraries and host assumptions. |
| III | **Конфигурация.** Проследи параметр от значения по умолчанию до установки. Можно ли изменить его без пересборки? | **Config.** Trace a setting through overrides. Can it vary without a rebuild? |
| IV | **Подключаемые ресурсы.** Как переключить ресурс? Что должно сохраниться в данных и контракте? | **Backing services.** How is a resource replaced? Which data and contracts constrain the switch? |
| V | **Сборка, выпуск, запуск.** Свяжи артефакт, конфигурацию выпуска и исполняемую версию. Проверь границы этапов. | **Build, release, run.** Link the built artifact, release settings and running version. Check stage separation. |
| VI | **Процессы.** Что остаётся у экземпляра и что произойдёт при его замене до подтверждения работы? | **Processes.** Identify instance-local state and the fate of unfinished work on replacement. |
| VII | **Привязка порта.** Найди слушающий процесс, интерфейс и маршрут к нему. Какие роли не принимают соединений? | **Port binding.** Identify the listener, interface and route. Which roles need no inbound port? |
| VIII | **Параллелизм.** Какие роли масштабируются отдельно? Что ограничивает конкуренцию и общую пропускную способность? | **Concurrency.** Which roles scale independently? Check shared limits and contention. |
| IX | **Запуск и остановка.** Когда роль способна обслужить запрос? Что с начатой операцией при штатной и внезапной остановке? | **Disposability.** Check readiness and in-flight work during graceful and abrupt shutdown. |
| X | **Сходство сред.** Какие различия среды, ресурсов и зависимостей ограничивают перенос результатов? | **Dev/prod parity.** Identify configuration, capacity and service differences affecting test transfer. |
| XI | **Журналы.** Куда процесс выдаёт события? Кто отвечает за сбор, доставку и хранение? | **Logs.** Trace event output to the boundary where the environment takes over collection and retention. |
| XII | **Разовые операции.** Как запускают обслуживание и миграции? Сверь их код, окружение и права с текущим выпуском. | **Admin processes.** Check how one-off jobs use code, settings and permissions relative to the current release. |

**Учебный пример, VII.** У API на ревизии `demo` сервер открывает порт из настройки (`api.py:18`), маршрут направляет на тот же порт (`service.yaml:9`). Сохранить привязку. Готовность обработчика при старте требует отдельной проверки по IX. Импорт читает файл и завершается (`import.py:7–14`), входящих соединений по контракту нет. Для импорта VII неприменим.
