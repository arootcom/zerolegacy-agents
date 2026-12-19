#!/usr/bin/env python3
"""Команда-проверка репозитория протокола.

Сверяет файлы протокола друг с другом: ссылки во всех Markdown-файлах,
пути docs/protocol/…, пути от корня репозитория вне протокола,
файлы ролей и их обязательные разделы, шаблоны,
имена и статусы в docs/adr/ и docs/tasks/, ссылки из README на ADR.

Запуск из корня репозитория: python3 develop/check.py
Дефекты выводятся построчно «файл:строка: что не так», код выхода 1.
"""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent

# Набор ролей: файл Tech Lead с таблицей ролей, каталог ролей, как файл Tech Lead
# называет путь к файлу роли и есть ли у роли проектная инструкция
# docs/roles/<роль>/AGENTS.md, которую файл роли обязан упомянуть во вступлении.
ROLE_SETS = (
    ("protocol/AGENTS.md", "protocol/roles", "docs/protocol", True),
    ("develop/AGENTS.md", "develop/roles", "develop", False),
)
ROLE_SECTIONS = ("Вход и результат", "Порядок работы", "Границы")
REQUIRED_TEMPLATES = (
    "protocol/templates/adr/0000-template.md",
    "protocol/templates/tasks/0000-template.md",
    "protocol/templates/usecases/0000-template.md",
    "protocol/templates/usecases/readme.md",
    "develop/templates/tasks/0000-template.md",
)
# docs/<каталог>: допустимые первые слова строки «Статус»
DOC_STATUSES = {
    "adr": {"Предложено", "Принято", "Устарело"},
    "tasks": {"В", "Ожидает", "Завершена"},
}

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
PROTOCOL_PATH = re.compile(r"`([^`\s]*docs/protocol/[^`\s]*)`")
ROOT_PATH = re.compile(r"`((?:develop|protocol)/[^`\s]*)`")
# Где пути пишут от корня репозитория; внутри protocol/ — от docs/protocol/, в docs/ — пути проектов.
ROOT_PATH_FILES = ("README.md", "AGENTS.md", "CHANGELOG.md", "develop")
PLACEHOLDER = re.compile(r"[<>*…]|\b[NX]{4}\b")
DOC_NAME = re.compile(r"^(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
STATUS = re.compile(r"\*\s*Статус:\*\*\s*(\S+)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def read(path):
    return path.read_text(encoding="utf-8")


def show(root, path):
    return path.relative_to(root).as_posix()


def line_of(text, position):
    return text.count("\n", 0, position) + 1


def markdown_files(root):
    # Скрытые каталоги — не протокол: файлы среды и git
    return sorted(
        path for path in root.rglob("*.md")
        if not any(part.startswith(".") for part in path.relative_to(root).parts)
    )


def prose(text):
    """Строки текста вне блоков кода: в них примеры, а не ссылки репозитория."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        mark = FENCE.match(line)
        if mark:
            if fence is None:
                fence = mark.group(1)[0]
            elif fence == mark.group(1)[0]:
                fence = None
            continue
        if fence is None:
            yield number, line


def check_links(root):
    defects = []
    for path in markdown_files(root):
        for number, line in prose(read(path)):
            for target in LINK.findall(line):
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                    continue
                rel = unquote(target.split("#", 1)[0])
                if not (path.parent / rel).exists():
                    defects.append(f"{show(root, path)}:{number}: битая ссылка: {target}")
    return defects


def check_protocol_paths(root):
    defects = []
    for path in markdown_files(root):
        for number, line in prose(read(path)):
            for ref in PROTOCOL_PATH.findall(line):
                if PLACEHOLDER.search(ref):
                    continue
                if not (root / ref.replace("docs/protocol/", "protocol/", 1)).exists():
                    defects.append(f"{show(root, path)}:{number}: пути нет: {ref}")
    return defects


def check_root_paths(root):
    defects = []
    for path in markdown_files(root):
        if path.relative_to(root).parts[0] not in ROOT_PATH_FILES:
            continue
        for number, line in prose(read(path)):
            for ref in ROOT_PATH.findall(line):
                if PLACEHOLDER.search(ref):
                    continue
                if not (root / ref).exists():
                    defects.append(f"{show(root, path)}:{number}: пути нет: {ref}")
    return defects


def check_role_set(root, lead, roles_dir, prefix, project_instruction):
    lead_path = root / lead
    if not lead_path.is_file():
        return [f"{lead}: нет файла"]
    named = re.compile(re.escape(prefix) + r"/roles/([a-z][a-z-]*)/AGENTS\.md")
    listed = set(named.findall(read(lead_path)))
    directory = root / roles_dir
    actual = {path.name for path in directory.iterdir() if path.is_dir()} if directory.is_dir() else set()

    defects = [f"{lead}: в таблице нет роли: {roles_dir}/{role}/AGENTS.md" for role in sorted(actual - listed)]
    for role in sorted(listed):
        path = directory / role / "AGENTS.md"
        if not path.is_file():
            defects.append(f"{lead}: нет файла роли: {roles_dir}/{role}/AGENTS.md")
            continue
        text = read(path)
        intro = text.split("\n## ", 1)[0]
        if "CONTEXT.md" not in intro:
            defects.append(f"{roles_dir}/{role}/AGENTS.md:1: во вступлении нет команды прочитать CONTEXT.md")
        if project_instruction and f"docs/roles/{role}/AGENTS.md" not in intro:
            defects.append(
                f"{roles_dir}/{role}/AGENTS.md:1: во вступлении нет проектной инструкции docs/roles/{role}/AGENTS.md"
            )
        for section in ROLE_SECTIONS:
            if not re.search(r"^#+\s*(?:\d+\.\s*)?" + re.escape(section) + r"\s*$", text, re.M):
                defects.append(f"{roles_dir}/{role}/AGENTS.md: нет раздела «{section}»")
    return defects


def check_templates(root):
    return [
        f"{name}: нет шаблона"
        for name in REQUIRED_TEMPLATES
        if not (root / name).is_file()
    ]


def check_docs(root, kind):
    directory = root / "docs" / kind
    if not directory.is_dir():
        return []
    defects, numbers = [], []
    for path in sorted(directory.glob("*.md")):
        name = DOC_NAME.match(path.name)
        if not name:
            defects.append(f"docs/{kind}/{path.name}: имя не по виду NNNN-название.md")
            continue
        numbers.append(int(name.group(1)))
        text = read(path)
        status = STATUS.search(text)
        if not status:
            defects.append(f"docs/{kind}/{path.name}: нет строки «Статус»")
        elif status.group(1) not in DOC_STATUSES[kind]:
            where = f"docs/{kind}/{path.name}:{line_of(text, status.start())}"
            defects.append(f"{where}: недопустимый статус «{status.group(1)}»")
    if sorted(numbers) != list(range(1, len(numbers) + 1)):
        defects.append(f"docs/{kind}: нумерация не непрерывна от 1: {', '.join(map(str, sorted(numbers)))}")
    return defects


def check_readme_decisions(root):
    path = root / "README.md"
    if not path.is_file():
        return []
    defects, in_decisions = [], False
    for number, line in prose(read(path)):
        if line.startswith("#"):
            in_decisions = line.strip() == "## Архитектура"
            continue
        if in_decisions and re.match(r"^- \*\*", line):
            if not re.search(r"\]\(docs/adr/\d{4}-[a-z0-9-]+\.md\)", line):
                defects.append(f"README.md:{number}: решение без ссылки на ADR")
    return defects


def check_repo(root):
    defects = check_links(root) + check_protocol_paths(root) + check_root_paths(root)
    for role_set in ROLE_SETS:
        defects += check_role_set(root, *role_set)
    defects += check_templates(root)
    for kind in DOC_STATUSES:
        defects += check_docs(root, kind)
    return defects + check_readme_decisions(root)


def main():
    defects = check_repo(ROOT)
    for defect in defects:
        print(defect)
    if defects:
        print(f"Дефектов: {len(defects)}")
        return 1
    print("OK: протокол согласован")
    return 0


if __name__ == "__main__":
    sys.exit(main())
