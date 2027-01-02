# Skills CLI · Codex

[English](#english) · [Обновление и удаление / Maintenance](#maintenance) · [ZIP](start.md)

## Русский

Для новой установки нужны Node.js с npx, Git и Python 3.10–3.14. Проверьте [содержимое](../skills) и каталог `~/.agents/skills`. Если в нём уже есть любой из двух навыков или отметка `.praxislint-installed`, остановитесь. Сторонний установщик может перезаписать файлы. [Сохраните прежний способ управления](#maintenance).

Проверьте список командой ниже. Установите оба из основной ветки GitHub через [macOS / Linux](../README.ru.md#быстрый-старт) или [Windows](#windows). Копируйте весь блок с проверкой путей. Для одного навыка оставьте только его имя после `--skill`. Для версии 0.9.13 замените `wbe7/praxislint` на `wbe7/praxislint@v0.9.13`.

```sh
npx skills@1.13.1 add wbe7/praxislint --list
```

Откройте новую сессию Codex. Выберите задачу.

- **Аудит** · «Используй $praxislint-review в Quick. Проверь изменения относительно main, приведи свидетельства и ограничения. Ничего не меняй».
- **Инструкции** · [Preview по умолчанию и Apply по явному поручению](guide.md) · «Используй $praxislint-init. Покажи минимальный diff для AGENTS.md с учётом местных правил. Не применяй его».

Review содержит Python-команды и справочники. Init вызывается явно и работает по инструкциям. Для полного CLI, примеров, doctor, проверки SHA-256 и отката используйте [поставку ZIP](start.md). Оба навыка работают с локальными ресурсами. Сам агент может передавать контекст своему провайдеру.

## English

Start with Node.js and npx, Git and Python 3.10–3.14. Review the [files](../skills) first. Stop if either skill or `.praxislint-installed` exists in `~/.agents/skills`. An external installer can overwrite files. [Keep the original manager](#maintenance).

List both skills with `npx skills@1.13.1 add wbe7/praxislint --list`. To install from GitHub's default branch for your account, copy the entire block for [macOS / Linux](../README.md#get-started) or [Windows](#windows), including the path checks. For just one, keep its name after `--skill` and drop the other. To pin a published version, for example, use `wbe7/praxislint@v0.9.13` as the source. Open a new Codex session.

- **Review** · “Use $praxislint-review in Quick mode against main. Show evidence and gaps. Read only.”
- **Setup** · [Preview by default and Apply on explicit request](guide.md) · “Use $praxislint-init to preview a minimal AGENTS.md diff. Preserve local instructions. Do not apply.”

Review includes its Python runner and references. Init is an explicit instruction skill. Both use local resources. Your agent may send context to its provider. For the full CLI, samples, doctor, SHA-256 verification and rollback, choose the [ZIP kit](start.md#english).

## Windows

PowerShell · Скопируйте блок целиком. / Copy the entire block.

```powershell
& {
  foreach ($name in 'praxislint-review','praxislint-init','.praxislint-installed','.praxislint-lock') {
    $dest = Join-Path $env:USERPROFILE ".agents/skills/$name"
    if (Test-Path -LiteralPath $dest -ErrorAction Stop) { throw "Stop — $dest" }
  }
  npx skills@1.13.1 add wbe7/praxislint -g -a codex --skill praxislint-review praxislint-init
}
```

## Maintenance

**ZIP** · [Обновление и откат / Update and rollback](start.md#maintenance). Не смешивайте установщики. / Keep managers separate.

**Skills CLI** · Завершите активные аудиты и сохраните локальные изменения. Выберите проверку, обновление или удаление. Для одного навыка укажите только его. / Finish active audits and back up edits. Choose check, update or removal. Name only the skills you installed.

```sh
npx skills@1.13.1 check -g praxislint-review praxislint-init
npx skills@1.13.1 update -g praxislint-review praxislint-init
npx skills@1.13.1 remove praxislint-review praxislint-init -g -a codex
```

Переход между способами — только после резервной копии и удаления прежним способом. Проверьте общую папку и другие агенты. Для ручной установки копируйте папку каждого навыка целиком. / To switch, back up, remove via the original manager, then verify the shared location and other agents. For manual use, copy the entire folder of each selected skill.

## Discovery

[skills.sh](https://skills.sh/docs/faq) · [SkillsMP](https://skillsmp.com/about) · [Skills CLI](https://github.com/vercel-labs/skills)

Поиск в каталогах может отставать. Прямой путь через GitHub работает независимо от индексации. Для отключения телеметрии Skills CLI задайте `DISABLE_TELEMETRY=1` в окружении. / Directory results may lag. Direct GitHub installation is independent of indexing. Set the environment variable `DISABLE_TELEMETRY=1` to opt out of Skills CLI telemetry.
