# zerolegacy-core

Глобальный протокол мультиагентной разработки: инструкции для агентной среды разработки (ADE), по которым агент работает как Tech Lead / Project Manager и передает задачи ролям — Аналитику, Архитектору, Разработчику и Тестировщику. Протокол один для всех проектов; проектное в него не входит и остается в самом проекте.

## Состав

| Путь | Что там |
|---|---|
| `protocol/` | Сам протокол: [AGENTS.md](protocol/AGENTS.md) — роль Tech Lead и общие правила, `roles/` — инструкции ролей, `templates/` — шаблоны документации. Начать — с [protocol/readme.md](protocol/readme.md) |

## Ветка `stable`

Проекты подключают ветку `stable` — в ней лежит версия протокола, готовая к использованию. Разработка ведется в этом репозитории; в проект файлы протокола попадают только через `stable`.

## Подключение к проекту

Проект подключает репозиторий как submodule и связывает с ним путь `docs/protocol/` символической ссылкой — тогда все внутренние ссылки протокола работают без изменений. Подробно — в [protocol/readme.md](protocol/readme.md), раздел «Как подключить проект». Кратко:

```bash
git submodule add -b stable git@github.com:arootcom/zerolegacy-core.git external/zerolegacy-core
ln -s ../external/zerolegacy-core/protocol docs/protocol
git add docs/protocol
```

Клонировать проект после этого нужно с `--recurse-submodules`, а в существующем клоне выполнять `git submodule update --init`.
