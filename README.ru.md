<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-dark.svg">
    <img alt="PraxisLint" src="logo.svg" width="292" height="64">
  </picture>
</h1>

**Линтер инженерных практик**  ·  [English](README.md)

[![Релиз](https://img.shields.io/github/v/release/wbe7/praxislint)](https://github.com/wbe7/praxislint/releases)
[![Python](https://img.shields.io/badge/Python-3.10%E2%80%933.14-285778)](docs/agents.md)
[![Лицензия](https://img.shields.io/badge/license-Apache--2.0-505969)](LICENSE)
[![Совместимость](https://github.com/wbe7/praxislint/actions/workflows/compatibility.yml/badge.svg?branch=main)](https://github.com/wbe7/praxislint/actions/workflows/compatibility.yml)

**PraxisLint делает лучшие мировые инженерные практики доступными любой команде разработки.**

Помогает понять текущее состояние проекта, определить существенные риски, спланировать улучшения и сохранить достигнутое качество с учётом архитектуры, ресурсов и зрелости проекта.

Магазин принял один заказ, а склад дважды зарезервировал товар. Что произойдёт, если обработчик остановится между записью в БД и подтверждением сообщения?

С PraxisLint вы или ваш AI-агент можете проследить путь заказа через несколько компонентов, разобрать повторную обработку сообщения и проверить исправление на следующей ревизии.

**[Открыть пример аудита](examples/orders/report.ru.md)** · [Опубликованные версии](https://github.com/wbe7/praxislint/releases) · [Установка](docs/start.md)

**[v0.9.11](https://github.com/wbe7/praxislint/releases/tag/v0.9.11)** · [Что изменилось](CHANGES.md) · [Как сохранить выборку и сверить ключевые гарантии](docs/drift.md)

## Быстрый старт

**[Запустите Quick из скачанного ZIP](docs/quick.md)** без глобальной установки. Распакуйте проверенный `praxislint.zip` вне проекта.

**Впервые ставите навыки для Codex?** Нужны Node.js с npx, Git и Python 3.10–3.14. Если в `~/.agents/skills` уже есть PraxisLint, [обновите его прежним способом](docs/skills.md#maintenance).

macOS / Linux · [Windows PowerShell](docs/skills.md#windows)

```sh
(
  for name in praxislint-review praxislint-init .praxislint-installed .praxislint-lock; do
    dest="$HOME/.agents/skills/$name"
    if [ -e "$dest" ] || [ -L "$dest" ]; then echo "Stop — $dest" >&2; exit 1; fi
  done
  npx skills@1.13.1 add wbe7/praxislint -g -a codex --skill praxislint-review praxislint-init
)
```

[Только один навык и выбор версии](docs/skills.md) · [Полная поставка с CLI, офлайн-установкой и откатом](docs/start.md)

Откройте новую сессию Codex в проекте. Укажите разрешённый коммит и попросите провести проверку в режиме чтения.

> Используй $praxislint-review для аудита Standard на этом коммите. Проследи главную операцию. Что сохранить, где самый дорогой риск и с чего начать исправления? Приведи свидетельства и пробелы.

[Windows PowerShell](docs/start.md#windows) · [Другие агенты](docs/agents.md) · [Попробовать без AI](docs/start.md#offline) · [Обновить или удалить](docs/start.md#maintenance)

| Режим | Когда выбрать |
|---|---|
| [Quick](docs/quick.md) | Проверить небольшой PR и его прямые последствия относительно согласованной базы. |
| [Focused](docs/brief.md#темы-по-запросу) | Разобрать одну тему по ролям, привести свидетельства и открытые вопросы. |
| [Standard](docs/standard.md) | Разобрать существенные операции проекта по 17 направлениям. |
| [Exhaustive](docs/expected.md) | Пройти согласованную карту, вернуться к пробелам и проконтролировать остаток. [Дополнительные проходы по запросу](docs/program.md#continuation). |

## От находки до проверки исправления

**Assessment → Improvement → Preservation**<br>
Аудит → Приоритеты → Исправление → Проверка → Повторный аудит

[![Учебный HTML-отчёт по сервису заказов](docs/images/report-ru.png)](examples/orders/report.ru.md)

Откройте `examples/orders/report.ru.html` из комплекта. Отберите задачи по приоритету, проверьте основания и распечатайте полный отчёт без сети.

В [учебном сервисе Parcel Desk](examples/orders/) повтор HTTP-запроса безопасен, а повторная доставка сообщения удваивает резерв. Посмотрите [задачу с приёмкой](examples/orders/report.ru.md#t1--p1), [разбор Twelve-Factor App](examples/orders/factors.md) и [следующую ревизию](examples/orders/next.txt). Дубль устранили, но при выпуске пропала проверка операции. [Drift](examples/orders/drift.json) показывает оба изменения.

<details>
<summary>Посмотреть интерактивный каталог из 181 практики</summary>

Откройте <code>catalog.html</code> локально. Сравните сценарии «Локальный скрипт» и «Очистка данных». Введите <code>fact:http</code> для поиска по условию. В режиме «Нет данных» неизвестные признаки остаются открытыми. Комментарии общие для сценариев. Перед закрытием вкладки сохраните JSON приватно. Для импорта нужны та же редакция, хеш и история ID.

![Интерактивный каталог с выбранным сценарием очистки](docs/images/catalog.png)

</details>

## Совместимость

| Среда | Условия |
|---|---|
| Python 3.10–3.14 | Стандартная библиотека. Для чтения коммитов нужен Git с `--no-lazy-fetch`. |
| Ubuntu · macOS · Windows | [Выбранные сочетания CI и ограничения](docs/agents.md#platforms). |
| Codex · Claude Code | Обнаружение навыков в изолированных профилях проверено для PraxisLint 0.9.5 в Codex и 0.9.1 в Claude Code. |
| OpenClaw · Cursor · Gemini CLI | Проверены документация и локальный комплект. [Подключение](docs/agents.md). |

CLI работает локально без API-ключей. Агент может отправлять контекст своему провайдеру. Для закрытого кода заранее проверьте разрешения.

AI может упустить применимую практику или неверно понять контекст. Результаты независимых проверок могут различаться. Завершённая программа не гарантирует обнаружения всех дефектов. Инженер сверяет основания, уточняет задачи и решает, что принять.

[Сценарии и FAQ](docs/guide.md#ru) · [Все режимы](docs/routing.md) · [Справочник CLI](docs/usage.md) · [Изменения](CHANGES.md) · [Источники](docs/sources.md) · [Как помочь](CONTRIBUTING.md) · [Apache-2.0](LICENSE)

*Engineering quality is not a state. It's a continuous practice.*
