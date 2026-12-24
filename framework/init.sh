#!/usr/bin/env bash
# Подключение фреймворка к новому проекту.
#
# Запускается человеком из корня проекта — в репозитории без коммитов, где из
# файлов только .gitmodules и submodule фреймворка, то есть сразу после
# git submodule add репозитория фреймворка:
#
#   external/zerolegacy-agents/framework/init.sh [имя-проекта]
#
# Создает файлы проекта из шаблонов в templates/ рядом с этим сценарием,
# подставляя имя проекта вместо <проект>. Ничего не коммитит и песочницу
# не запускает: дальше — по разделу «Как подключить проект» readme фреймворка.
# Существующему проекту отказывает и ничего не создает.
set -euo pipefail

framework_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
templates="$framework_dir/templates"

die() {
    printf 'init.sh: %s\n' "$*" >&2
    exit 1
}

# Текущий каталог — корень репозитория git.
root="$(git rev-parse --show-toplevel 2>/dev/null)" \
    || die "это не репозиторий git. Начните с нового проекта: mkdir <проект> && cd <проект> && git init"
[ "$root" = "$(pwd -P)" ] || die "запустите из корня проекта: $root"

# Каталог фреймворка — submodule этого репозитория, а не копия.
submodule_dir="$(dirname "$framework_dir")"
superproject="$(git -C "$submodule_dir" rev-parse --show-superproject-working-tree 2>/dev/null)" \
    || superproject=""
if [ "$superproject" != "$root" ]; then
    # Внутри submodule'а его корень — не корень проекта.
    if [ -n "$superproject" ]; then
        die "запустите из корня проекта, а не из каталога фреймворка: $superproject"
    fi
    die "каталог фреймворка не подключен как submodule этого проекта. Подключите его первым шагом: git submodule add -b develop <адрес репозитория фреймворка> external/zerolegacy-agents"
fi

# Новый проект: коммитов нет.
if git rev-parse -q --verify HEAD >/dev/null 2>&1; then
    die "в репозитории уже есть коммиты. init.sh работает только с новым проектом — без коммитов и файлов; существующий проект подключают руками, по разделу «Как подключить проект» readme фреймворка"
fi

# Пустой проект: из файлов — только .gitmodules и submodule фреймворка,
# то есть состояние сразу после git submodule add.
submodule="${submodule_dir#"$root"/}"
seen=""
while IFS= read -r line; do
    case "$line" in
        "A  .gitmodules") seen="${seen}m" ;;
        "A  $submodule") seen="${seen}s" ;;
        *)
            die "в проекте уже есть файлы — init.sh работает только с пустым репозиторием, сразу после git submodule add. В статусе репозитория: $line"
            ;;
    esac
done < <(git status --porcelain --untracked-files=normal)
case "$seen" in
    ms | sm) ;;
    *) die "фреймворк не подключен командой git submodule add. Подключите его первым шагом: git submodule add -b develop <адрес репозитория фреймворка> external/zerolegacy-agents" ;;
esac

# Имя проекта — аргумент или имя каталога; имя контейнера песочницы — <имя>-dev:
# строчные буквы, цифры и дефисы.
[ "$#" -le 1 ] || die "аргумент один — имя проекта: init.sh my-project"
given="${1:-}"
name="${given:-$(basename "$root")}"
name="$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9' '-')"
while [[ "$name" == *--* ]]; do name="${name//--/-}"; done
name="${name#-}"
name="${name%-}"
if [ -z "$name" ]; then
    if [ -n "$given" ]; then
        die "из аргумента «$given» имя проекта не получилось: нужны буквы латиницей или цифры — например: init.sh my-project"
    fi
    die "из имени каталога «$(basename "$root")» имя проекта не получилось. Задайте его аргументом: init.sh my-project"
fi
[ "${#name}" -le 59 ] \
    || die "имя проекта длиннее 59 знаков: с -dev оно не поместится в имя контейнера. Задайте короче аргументом"

fill() {
    # $1 — шаблон, $2 — файл: копия шаблона с именем проекта вместо <проект>.
    local content
    content="$(cat "$1")"
    printf '%s\n' "${content//<проект>/$name}" > "$2"
}

cd "$root"
mkdir -p docs/usecases sandbox
# Ссылка на каталог фреймворка в submodule — относительная.
ln -s "../${framework_dir#"$root"/}" docs/framework
fill "$templates/AGENTS.md" AGENTS.md
fill "$templates/CONTEXT.md" CONTEXT.md
fill "$templates/usecases/readme.md" docs/usecases/readme.md
fill "$templates/sandbox/Dockerfile" sandbox/Dockerfile
fill "$templates/sandbox/compose.yaml" sandbox/compose.yaml
fill "$templates/sandbox/.dockerignore" sandbox/.dockerignore
# В сборку приложения не попадает каталог с submodule.
external="$(dirname "$submodule")"
if [ "$external" = "." ]; then external="$submodule"; fi
printf '# Каталог с submodule фреймворка — не часть сборки.\n%s\n' "$external" > .dockerignore

printf 'Фреймворк подключен: %s\n' "$name"
printf 'Создано в %s:\n' "$root"
printf '  %s\n' AGENTS.md CONTEXT.md .dockerignore docs/framework docs/usecases/readme.md \
    sandbox/Dockerfile sandbox/compose.yaml sandbox/.dockerignore
printf '\n'
printf 'Дальше — docs/framework/readme.md, раздел «Как подключить проект», «Новый проект», с шага 4:\n'
printf 'заполнить CONTEXT.md, запустить песочницу, закоммитить и подключить ADE.\n'
