"""Тесты команды-проверки: дефекты находятся во временном дереве, репозиторий чист."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check  # noqa: E402


def write(root, name, text=""):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


ROLE_FILE = (
    "# Роль: Пример\n\n"
    "Прочитай `CONTEXT.md` и `docs/roles/demo/AGENTS.md`.\n\n"
    "## 1. Вход и результат\n\n"
    "## 2. Порядок работы\n\n"
    "## 3. Границы\n"
)


class Links(unittest.TestCase):
    """Ссылки в Markdown."""

    def test_broken_link_is_reported_with_line(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "README.md", "[ок](AGENTS.md)\n[нет](missing.md)\n")
            write(root, "AGENTS.md")
            self.assertEqual(check.check_links(root), ["README.md:2: битая ссылка: missing.md"])

    def test_code_blocks_and_hidden_dirs_are_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "README.md", "```md\n[пример](example.md)\n```\n")
            write(root, ".zcode/plan.md", "[план](nowhere.md)\n")
            self.assertEqual(check.check_links(root), [])


class FrameworkPaths(unittest.TestCase):
    """Пути docs/framework/… во всех Markdown-файлах."""

    def test_missing_path_is_reported_and_placeholder_is_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "framework/readme.md",
                  "Есть `docs/framework/AGENTS.md` и `docs/framework/roles/<роль>/AGENTS.md`, "
                  "нет `docs/framework/templates/adr/0000-template.md`.\n")
            write(root, "framework/AGENTS.md")
            self.assertEqual(
                check.check_framework_paths(root),
                ["framework/readme.md:1: пути нет: docs/framework/templates/adr/0000-template.md"],
            )


class RootPaths(unittest.TestCase):
    """Пути develop/ и framework/ от корня репозитория."""

    def test_missing_root_path_is_reported_and_project_paths_are_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "develop/AGENTS.md",
                  "Шаблон `develop/templates/tasks/0000-template.md`; в проекте `docs/framework/AGENTS.md`.\n")
            write(root, "docs/adr/0001-one.md", "В проекте `framework/чего-то-нет.md`.\n")
            self.assertEqual(
                check.check_root_paths(root),
                ["develop/AGENTS.md:1: пути нет: develop/templates/tasks/0000-template.md"],
            )


class RoleSet(unittest.TestCase):
    """Набор ролей: таблица Tech Lead, файлы ролей и их разделы."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        write(self.root, "framework/AGENTS.md",
              "| Роль | Файл |\n|---|---|\n"
              "| Аналитик | `docs/framework/roles/analyst/AGENTS.md` |\n")
        write(self.root, "framework/roles/analyst/AGENTS.md", ROLE_FILE.replace("demo", "analyst"))
        write(self.root, "framework/roles/extra/AGENTS.md", ROLE_FILE.replace("demo", "extra"))

    def tearDown(self):
        self.directory.cleanup()

    def roles(self):
        return check.check_role_set(self.root, "framework/AGENTS.md", "framework/roles", "docs/framework", True)

    def test_role_missing_from_table_is_reported(self):
        defects = self.roles()
        self.assertEqual(defects, ["framework/AGENTS.md: в таблице нет роли: framework/roles/extra/AGENTS.md"])

    def test_missing_role_file_is_reported(self):
        write(self.root, "framework/AGENTS.md",
              "| Роль | Файл |\n|---|---|\n"
              "| Архитектор | `docs/framework/roles/architect/AGENTS.md` |\n")
        self.assertIn("framework/AGENTS.md: нет файла роли: framework/roles/architect/AGENTS.md", self.roles())

    def test_role_file_without_intro_or_section_is_reported(self):
        write(self.root, "framework/roles/analyst/AGENTS.md", "# Роль: Аналитик\n\n## 1. Порядок работы\n")
        defects = self.roles()
        self.assertIn(
            "framework/roles/analyst/AGENTS.md:1: во вступлении нет команды прочитать CONTEXT.md", defects
        )
        self.assertIn(
            "framework/roles/analyst/AGENTS.md:1: "
            "во вступлении нет проектной инструкции docs/roles/analyst/AGENTS.md",
            defects,
        )
        self.assertIn("framework/roles/analyst/AGENTS.md: нет раздела «Вход и результат»", defects)
        self.assertIn("framework/roles/analyst/AGENTS.md: нет раздела «Границы»", defects)


class Docs(unittest.TestCase):
    """Имена, нумерация и статусы в docs/."""

    def test_bad_status_is_reported_with_line(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "docs/adr/0001-one.md", "# ADR-0001\n\n* **Статус:** Принято (Accepted)\n")
            write(root, "docs/adr/0002-two.md", "# ADR-0002\n\n* **Статус:** Согласовано\n")
            self.assertEqual(
                check.check_docs(root, "adr"),
                ["docs/adr/0002-two.md:3: недопустимый статус «Согласовано»"],
            )

    def test_bad_name_and_numbering_gap_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "docs/adr/0001-one.md", "* **Статус:** Принято\n")
            write(root, "docs/adr/0003-three.md", "* **Статус:** Предложено\n")
            write(root, "docs/adr/0004-Bad Name.md", "* **Статус:** Принято\n")
            defects = check.check_docs(root, "adr")
            self.assertIn("docs/adr/0004-Bad Name.md: имя не по виду NNNN-название.md", defects)
            self.assertIn("docs/adr: нумерация не непрерывна от 1: 1, 3", defects)


class Templates(unittest.TestCase):
    """Шаблоны, на которые опираются роли."""

    def test_missing_template_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            defects = check.check_templates(Path(directory))
            self.assertIn("framework/templates/adr/0000-template.md: нет шаблона", defects)
            self.assertIn("develop/templates/tasks/0000-template.md: нет шаблона", defects)
            self.assertEqual(len(defects), len(check.REQUIRED_TEMPLATES))


class Repository(unittest.TestCase):
    """Сам репозиторий — без дефектов."""

    def test_repository_is_consistent(self):
        self.assertEqual(check.check_repo(check.ROOT), [])


if __name__ == "__main__":
    unittest.main()
