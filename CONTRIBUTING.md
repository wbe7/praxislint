# Как предложить изменение

Начните с ID правила, обезличенного сценария и наблюдаемого результата. Укажите пример, где правило нужно, и контрпример, где оно создаёт лишнюю работу. Для изменения уровня объясните риск и цену проверки. Не публикуйте приватные репозитории, секреты, производственные журналы или профили без согласования.

1. Сверьтесь с [редакционным стандартом](docs/authoring.md). Изменяйте исходные TSV и HTML-шаблон. Для нового ID укажите первую редакцию и статус в catalog/ids.tsv. Сохраняйте историю из catalog/mapping.tsv. Сгенерированную таблицу обновляйте через сборку.
2. Добавьте проверку границы применимости в tests. Для важных изменений приведите неполный профиль.
3. Выполните команды из корня и проверьте таблицу локально.

```sh
python3 praxislint.py build
python3 praxislint.py check
python3 -m unittest discover -s tests -v
node tests/browser.cjs
python3 praxislint.py coverage < examples/deep.json > /dev/null
python3 bundle.py
python3 -c 'import bundle; bundle.verify("praxislint-skills.zip", dict(bundle.files()))'
```

4. В PR покажите разницу выборки и способ проверки. Не включайте личные экспорты обсуждений и собранный архив. Вклад распространяется на условиях [Apache-2.0](LICENSE).

## Distribution

Build inputs live in `skill-templates/`. Edit a single `SKILL.md.in` per skill.
Run `python3 bundle.py --sync` after changing a template, reference or runtime.
Commit the generated `skills/` tree alongside the inputs. Never edit its copies.
`python3 bundle.py --check` rebuilds the ZIP and compares every file with Git's
installable folders. Move unexpected files aside before regenerating.
`python3 release.py /path/to/new-directory` builds from committed HEAD only.
Use a new path outside the checkout. Run `python3 tests/distribution.py /path/to/new-directory`
to check the extracted distribution in a temporary home. Supply the official
0.9.0 skills ZIP as a second argument and the full 0.9.1, 0.9.2, 0.9.3, 0.9.4 and 0.9.5 ZIPs as arguments three through seven
to exercise published migrations and rollback. Optional arguments eight through ten
check the pinned local 0.9.6, 0.9.7 and 0.9.8 full ZIPs, respectively.
Use `python3 tests/distribution.py /path/to/new-directory --v0912 /path/to/0.9.12/praxislint.zip`
to check upgrade and rollback independently of the earlier archives. Pass
`--v099 /path/to/0.9.9/praxislint.zip`, `--v0910 /path/to/0.9.10/praxislint.zip`
or `--v0911 /path/to/0.9.11/praxislint.zip`
separately or alongside `--v0912` for those versions. The setup test uses local files
instead of GitHub. Keep the two Python snippets in docs/start.md aligned.
Rebuild the
[synthetic reports](examples/orders/) from the notes when editing the example.
[Compatibility](docs/agents.md) explains CI coverage.

[Профиль](docs/profile.md) · [Калибровка](docs/calibration.md) · [Учебные проверки](docs/benchmark.md) · [Репозитории](docs/trials.md) · [Передача](docs/transitions.md) · [Повторные испытания](docs/series.md)
