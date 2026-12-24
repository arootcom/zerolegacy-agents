"""Тесты команды-проверки: дефекты находятся во временном дереве, репозиторий чист."""
import shutil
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


class FrameworkArchive(unittest.TestCase):
    """Каталог framework/ работает без остального репозитория: его можно распространить архивом."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        write(self.root, "README.md")

    def tearDown(self):
        self.directory.cleanup()

    def test_missing_directory_is_reported(self):
        self.assertEqual(check.check_framework_archive(self.root), ["framework: нет каталога"])

    def test_link_outside_framework_is_reported_and_code_is_skipped(self):
        write(self.root, "framework/sandbox.md")
        write(self.root, "framework/sandbox.svg")
        write(self.root, "framework/readme.md",
              "[наружу](../README.md), [внутрь](sandbox.md#как), [схема](sandbox.svg) и [сайт](https://example.ru).\n"
              "```bash\nln -s ../external/agents/framework docs/framework\n```\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            ["framework/readme.md:1: ссылка за пределы каталога: ../README.md"],
        )

    def test_repo_root_and_escaping_paths_are_reported(self):
        write(self.root, "framework/AGENTS.md",
              "Есть `framework/AGENTS.md`, `develop/check.py` и `../sandbox.md`; "
              "верно — `docs/framework/AGENTS.md` и точка `..`.\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            [
                "framework/AGENTS.md:1: путь от корня репозитория, а не от docs/framework/: framework/AGENTS.md",
                "framework/AGENTS.md:1: путь от корня репозитория, а не от docs/framework/: develop/check.py",
                "framework/AGENTS.md:1: путь за пределы каталога: ../sandbox.md",
            ],
        )

    def test_diagram_labels_are_reported_except_comments(self):
        write(self.root, "framework/scheme.svg",
              "<svg>\n<!-- было: framework/AGENTS.md и ../x -->\n"
              "<text>docs/framework/AGENTS.md</text>\n<text>framework/AGENTS.md</text>\n</svg>\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            ["framework/scheme.svg:4: путь от корня репозитория, а не от docs/framework/: framework/AGENTS.md"],
        )

    def test_multiline_diagram_comment_is_not_counted(self):
        write(self.root, "framework/scheme.svg",
              "<svg>\n<!--\nбыло: develop/check.py и ../x\n-->\n<text>framework/AGENTS.md</text>\n</svg>\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            ["framework/scheme.svg:5: путь от корня репозитория, а не от docs/framework/: framework/AGENTS.md"],
        )

    def test_framework_path_escaping_directory_is_reported(self):
        write(self.root, "framework/AGENTS.md",
              "Есть `docs/framework/../../README.md`, а `docs/framework/` и `docs/framework/roles/<роль>/AGENTS.md` — можно.\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            ["framework/AGENTS.md:1: путь за пределы каталога: docs/framework/../../README.md"],
        )

    def test_diagram_framework_path_escaping_directory_is_reported(self):
        write(self.root, "framework/scheme.svg",
              "<svg>\n<text>docs/framework/AGENTS.md и docs/framework/roles/</text>\n"
              "<text>docs/framework/../../README.md</text>\n</svg>\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            ["framework/scheme.svg:3: путь за пределы каталога: docs/framework/../../README.md"],
        )

    def test_diagram_placeholders_and_bare_directory_are_not_reported(self):
        write(self.root, "framework/scheme.svg",
              "<svg>\n<text>docs/framework/ и docs/framework/roles/&lt;роль&gt;/AGENTS.md, docs/framework/…</text>\n</svg>\n")
        self.assertEqual(check.check_framework_archive(self.root), [])

    def test_symlink_outside_is_reported_for_links_and_paths(self):
        write(self.root, "framework/readme.md")
        try:
            (self.root / "framework" / "outside").symlink_to(self.root / "README.md")
            (self.root / "framework" / "inside").symlink_to(self.root / "framework" / "readme.md")
        except OSError as error:
            self.skipTest(f"симлинки недоступны: {error}")
        write(self.root, "framework/AGENTS.md",
              "[наружу](outside) и `docs/framework/outside`; [внутрь](inside) и `docs/framework/inside` — можно.\n")
        self.assertEqual(
            check.check_framework_archive(self.root),
            [
                "framework/AGENTS.md:1: ссылка за пределы каталога: outside",
                "framework/AGENTS.md:1: путь за пределы каталога: docs/framework/outside",
            ],
        )

    def test_repository_framework_is_independent(self):
        self.assertEqual(check.check_framework_archive(check.ROOT), [])

    def test_repository_archive_keeps_links_and_paths(self):
        """Буквально: каталог, распакованный из архива в проект как docs/framework/."""
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            placed = project / "docs" / "framework"
            shutil.copytree(check.ROOT / "framework", placed)
            missing = [
                ref for path in check.markdown_files(placed)
                for _, line in check.prose(check.read(path))
                for ref in check.FRAMEWORK_PATH.findall(line)
                if not check.PLACEHOLDER.search(ref) and not (project / ref).exists()
            ]
            self.assertEqual(check.check_links(project) + missing, [])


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
