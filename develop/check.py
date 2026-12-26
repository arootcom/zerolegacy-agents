#!/usr/bin/env python3
"""Команда-проверка репозитория Процессного фреймворка для управляемой ИИ-разработки.

Сверяет файлы фреймворка друг с другом: ссылки во всех Markdown-файлах,
пути docs/framework/…, независимость каталога framework/ — он работает сам по себе, его можно
распространить архивом, — пути develop/ и framework/ от корня репозитория, файлы ролей и их обязательные разделы,
шаблоны и разделы шаблона CONTEXT.md — с таблицей раздела 6 файла Tech Lead, имена, статусы и нумерацию
документов этого репозитория — в framework/docs/ и develop/docs/.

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
    ("framework/AGENTS.md", "framework/roles", "docs/framework", True),
    ("develop/AGENTS.md", "develop/roles", "develop", False),
)
ROLE_SECTIONS = ("Вход и результат", "Порядок работы", "Границы")
REQUIRED_TEMPLATES = (
    "framework/templates/adr/0000-template.md",
    "framework/templates/tasks/0000-template.md",
    "framework/templates/usecases/0000-template.md",
    "framework/templates/usecases/readme.md",
    "framework/templates/AGENTS.md",
    "framework/templates/CONTEXT.md",
    "framework/templates/sandbox/Dockerfile",
    "framework/templates/sandbox/compose.yaml",
    "framework/templates/sandbox/.dockerignore",
    "develop/templates/tasks/0000-template.md",
)
# Обязательные разделы CONTEXT.md проекта: первый столбец таблицы раздела 6 файла Tech Lead
# и заголовки «## » шаблона — они совпадают.
CONTEXT_TEMPLATE = "framework/templates/CONTEXT.md"
CONTEXT_TABLE = re.compile(r"^## 6\.[^\n]*\n(.*?)(?=^## |\Z)", re.S | re.M)
TABLE_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|", re.M)
TEMPLATE_HEADING = re.compile(r"^## (.+?)\s*$", re.M)
# Допустимые первые слова строки «Статус» — у ADR и задач в обоих каталогах
DOC_STATUSES = {
    "adr": {"Предложено", "Принято", "Устарело"},
    "tasks": {"В", "Ожидает", "Завершена"},
}

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
FRAMEWORK_PATH = re.compile(r"`([^`\s]*docs/framework/[^`\s]*)`")
ROOT_PATH = re.compile(r"`((?:develop|framework)/[^`\s]*)`")
# Где пути пишут от корня репозитория; внутри framework/ — от docs/framework/.
ROOT_PATH_FILES = ("README.md", "AGENTS.md", "CHANGELOG.md", "develop")
# Записи — develop/docs/: путь в них назван на дату записи, с номером строки или еще не созданный.
RECORDS = ("develop", "docs")
# Документы этого репозитория — по предмету: о фреймворке в каталоге, о разработке в develop/docs/;
# вид — тот же, что у DOC_STATUSES, нумерация одна на два каталога.
DOC_DIRS = {
    "adr": ("framework/docs/adr", "develop/docs/adr"),
    "tasks": ("framework/docs/tasks", "develop/docs/tasks"),
}
# Каталог framework/ работает сам по себе: его можно распространить архивом, и в проекте он лежит
# один — как docs/framework/. Поэтому ссылки из него ведут внутри каталога, а пути не написаны
# от корня репозитория и не ведут за его пределы. В Markdown пути стоят в кавычках, в схемах — в подписях.
PATHS_OUTSIDE_MARKDOWN = (
    (re.compile(r"`((?:framework|develop)/[^`\s]*)`"), "путь от корня репозитория, а не от docs/framework/"),
    (re.compile(r"`((?:\.\./)+[^`\s]*)`"), "путь за пределы каталога"),
)
PATHS_OUTSIDE_DIAGRAM = (
    (re.compile(r"(?<![\w/.-])(?:framework|develop)/[\w./-]+"), "путь от корня репозитория, а не от docs/framework/"),
    (re.compile(r"(?<![\w/.-])(?:\.\./)+[\w./-]+"), "путь за пределы каталога"),
)
DIAGRAM_FRAMEWORK_PATH = re.compile(r"(?<![\w/.-])docs/framework/[^)\s<\"]+")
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
    # Скрытые каталоги — не фреймворк: файлы среды и git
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


def local_links(path):
    """Ссылки файла вне блоков кода, ведущие в репозиторий: строка, адрес и путь без якоря."""
    for number, line in prose(read(path)):
        for target in LINK.findall(line):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            yield number, target, unquote(target.split("#", 1)[0])


def check_links(root):
    defects = []
    for path in markdown_files(root):
        for number, target, rel in local_links(path):
            if not (path.parent / rel).exists():
                defects.append(f"{show(root, path)}:{number}: битая ссылка: {target}")
    return defects


def outward_paths(root, path, lines, patterns):
    """Пути в строках текста или подписей схемы — от корня репозитория или за пределы каталога."""
    return [
        f"{show(root, path)}:{number}: {message}: {ref}"
        for number, line in lines
        for pattern, message in patterns
        for ref in pattern.findall(line)
    ]


def check_framework_archive(root):
    """Каталог framework/ работает сам по себе: его можно распространить архивом,
    и в проекте он лежит один — как docs/framework/.

    Ссылки и пути docs/framework/… ведут внутри каталога; пути в тексте и в подписях схем
    не написаны от корня репозитория и не ведут за его пределы — в архиве они не работают.
    """
    framework = root / "framework"
    if not framework.is_dir():
        return ["framework: нет каталога"]
    inside = framework.resolve()

    def escapes(ref):
        return not (framework / ref.split("docs/framework/", 1)[1]).resolve().is_relative_to(inside)

    defects = []
    for path in markdown_files(framework):
        lines = list(prose(read(path)))
        defects += [
            f"{show(root, path)}:{number}: ссылка за пределы каталога: {target}"
            for number, target, rel in local_links(path)
            if not (path.parent / rel).resolve().is_relative_to(inside)
        ]
        defects += [
            f"{show(root, path)}:{number}: путь за пределы каталога: {ref}"
            for number, line in lines
            for ref in FRAMEWORK_PATH.findall(line)
            if not PLACEHOLDER.search(ref) and escapes(ref)
        ]
        defects += outward_paths(root, path, lines, PATHS_OUTSIDE_MARKDOWN)
    for path in sorted(framework.rglob("*.svg")):
        # Комментарии не считаются; строк в них столько же, сколько было, — номера подписей верны.
        text = re.sub(r"<!--.*?-->", lambda comment: "\n" * comment.group().count("\n"), read(path), flags=re.S)
        lines = list(enumerate(text.splitlines(), 1))
        defects += [
            f"{show(root, path)}:{number}: путь за пределы каталога: {ref}"
            for number, line in lines
            for ref in DIAGRAM_FRAMEWORK_PATH.findall(line)
            if escapes(ref)
        ]
        defects += outward_paths(root, path, lines, PATHS_OUTSIDE_DIAGRAM)
    return defects


def check_framework_paths(root):
    defects = []
    for path in markdown_files(root):
        for number, line in prose(read(path)):
            for ref in FRAMEWORK_PATH.findall(line):
                if PLACEHOLDER.search(ref):
                    continue
                if not (root / ref.replace("docs/framework/", "framework/", 1)).exists():
                    defects.append(f"{show(root, path)}:{number}: пути нет: {ref}")
    return defects


def check_root_paths(root):
    defects = []
    for path in markdown_files(root):
        parts = path.relative_to(root).parts
        if parts[0] not in ROOT_PATH_FILES or parts[:2] == RECORDS:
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


def context_sections(lead_text):
    """Обязательные разделы CONTEXT.md проекта — первый столбец таблицы раздела 6 файла Tech Lead."""
    section = CONTEXT_TABLE.search(lead_text)
    if not section:
        return None
    return [row for row in TABLE_ROW.findall(section.group(1)) if row != "Раздел" and set(row) != {"-"}]


def check_context_template(root):
    """Шаблон CONTEXT.md повторяет раздел 6 файла Tech Lead: те же разделы, в том же порядке.

    Изменился раздел в таблице — изменился шаблон, иначе проект начинается с устаревшей формы.
    """
    lead = root / "framework/AGENTS.md"
    template = root / CONTEXT_TEMPLATE
    if not lead.is_file() or not template.is_file():
        return []  # недостающий файл сообщает другая проверка
    sections = context_sections(read(lead))
    if not sections:
        return [f"{show(root, lead)}: нет раздела 6 с таблицей разделов CONTEXT.md"]
    text = read(template)
    defects = []
    headings = []
    for match in TEMPLATE_HEADING.finditer(text):
        heading = match.group(1)
        headings.append(heading)
        if heading not in sections:
            defects.append(
                f"{CONTEXT_TEMPLATE}:{line_of(text, match.start())}: "
                f"лишний раздел «{heading}» — в разделе 6 framework/AGENTS.md его нет"
            )
    defects += [
        f"{CONTEXT_TEMPLATE}: нет раздела «{section}» из раздела 6 framework/AGENTS.md"
        for section in sections
        if section not in headings
    ]
    if not defects and headings != sections:
        defects.append(f"{CONTEXT_TEMPLATE}:1: порядок разделов расходится с разделом 6 framework/AGENTS.md")
    return defects


def check_docs(root, kind):
    """Документы одного вида — в двух каталогах, с одной нумерацией: номер не повторяется между каталогами."""
    defects, numbers, where = [], [], {}
    for name in DOC_DIRS[kind]:
        directory = root / name
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.md")):
            match = DOC_NAME.match(path.name)
            if not match:
                defects.append(f"{show(root, path)}: имя не по виду NNNN-название.md")
                continue
            number = int(match.group(1))
            numbers.append(number)
            where.setdefault(number, []).append(show(root, path))
            text = read(path)
            status = STATUS.search(text)
            if not status:
                defects.append(f"{show(root, path)}: нет строки «Статус»")
            elif status.group(1) not in DOC_STATUSES[kind]:
                defects.append(f"{show(root, path)}:{line_of(text, status.start())}: недопустимый статус «{status.group(1)}»")
    unique = sorted(set(numbers))
    defects += [
        f"{kind}: номер {number:04d} в двух каталогах: {', '.join(where[number])}"
        for number in unique if len(where[number]) > 1
    ]
    if unique != list(range(1, len(unique) + 1)):
        defects.append(f"{kind}: нумерация не непрерывна от 1: {', '.join(map(str, unique))}")
    return defects


def check_repo(root):
    defects = (
        check_links(root)
        + check_framework_paths(root)
        + check_root_paths(root)
        + check_framework_archive(root)
        + check_context_template(root)
    )
    for role_set in ROLE_SETS:
        defects += check_role_set(root, *role_set)
    defects += check_templates(root)
    for kind in DOC_STATUSES:
        defects += check_docs(root, kind)
    return defects


def main():
    defects = check_repo(ROOT)
    for defect in defects:
        print(defect)
    if defects:
        print(f"Дефектов: {len(defects)}")
        return 1
    print("OK: фреймворк согласован")
    return 0


if __name__ == "__main__":
    sys.exit(main())
