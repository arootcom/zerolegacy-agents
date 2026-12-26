"""Тесты команды-проверки: дефекты находятся во временном дереве, репозиторий чист."""
import os
import shutil
import subprocess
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
            # запись: путь назван на дату записи и не сверяется
            write(root, "develop/docs/adr/0001-one.md", "`develop/чего-то-нет.md` и `framework/бывшее.md`.\n")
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
    """Имена, нумерация и статусы: вид в двух каталогах, номер один на оба."""

    def test_bad_status_is_reported_with_line(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "framework/docs/adr/0001-one.md", "# ADR-0001\n\n* **Статус:** Принято (Accepted)\n")
            write(root, "develop/docs/adr/0002-two.md", "# ADR-0002\n\n* **Статус:** Согласовано\n")
            self.assertEqual(
                check.check_docs(root, "adr"),
                ["develop/docs/adr/0002-two.md:3: недопустимый статус «Согласовано»"],
            )

    def test_bad_name_and_numbering_gap_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write(root, "framework/docs/adr/0001-one.md", "* **Статус:** Принято\n")
            write(root, "develop/docs/adr/0003-three.md", "* **Статус:** Предложено\n")
            write(root, "develop/docs/adr/0004-Bad Name.md", "* **Статус:** Принято\n")
            defects = check.check_docs(root, "adr")
            self.assertIn("develop/docs/adr/0004-Bad Name.md: имя не по виду NNNN-название.md", defects)
            self.assertIn("adr: нумерация не непрерывна от 1: 1, 3", defects)

    def test_number_in_both_directories_is_reported(self):
        for kind, status in (("adr", "Принято"), ("tasks", "Завершена")):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                write(root, f"framework/docs/{kind}/0001-one.md", f"* **Статус:** {status}\n")
                write(root, f"develop/docs/{kind}/0001-one.md", f"* **Статус:** {status}\n")
                self.assertEqual(
                    check.check_docs(root, kind),
                    [f"{kind}: номер 0001 в двух каталогах: framework/docs/{kind}/0001-one.md, "
                     f"develop/docs/{kind}/0001-one.md"],
                )


class Templates(unittest.TestCase):
    """Шаблоны, на которые опираются роли."""

    def test_missing_template_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            defects = check.check_templates(Path(directory))
            self.assertIn("framework/templates/adr/0000-template.md: нет шаблона", defects)
            self.assertIn("develop/templates/tasks/0000-template.md: нет шаблона", defects)
            self.assertEqual(len(defects), len(check.REQUIRED_TEMPLATES))


LEAD_SECTIONS = (
    "# Tech Lead\n\n## 5. Приемка\n\n| Роль | Путь |\n|---|---|\n| Аналитик | a |\n\n"
    "## 6. Локальный уровень\n\n| Раздел | Что в нем | Кому |\n|---|---|---|\n"
    "| Что за проект | Продукт | Всем |\n| Песочница | Контейнер | Всем |\n\n## 7. Документация\n"
)


class ContextTemplate(unittest.TestCase):
    """Шаблон CONTEXT.md повторяет раздел 6 файла Tech Lead: таблица в другом разделе не считается."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        write(self.root, "framework/AGENTS.md", LEAD_SECTIONS)

    def tearDown(self):
        self.directory.cleanup()

    def template(self, text):
        write(self.root, "framework/templates/CONTEXT.md", text)
        return check.check_context_template(self.root)

    def test_same_sections_are_not_reported(self):
        self.assertEqual(self.template("# Проект\n\n## Что за проект\n\n*Продукт.*\n\n## Песочница\n\n*Контейнер.*\n"), [])

    def test_missing_and_extra_sections_are_reported(self):
        defects = self.template("# Проект\n\n## Что за проект\n\n*Продукт.*\n\n## Глоссарий\n\n*Термины.*\n")
        self.assertEqual(
            defects,
            [
                "framework/templates/CONTEXT.md:7: лишний раздел «Глоссарий» — в разделе 6 framework/AGENTS.md его нет",
                "framework/templates/CONTEXT.md: нет раздела «Песочница» из раздела 6 framework/AGENTS.md",
            ],
        )

    def test_other_order_is_reported(self):
        defects = self.template("# Проект\n\n## Песочница\n\n*Контейнер.*\n\n## Что за проект\n\n*Продукт.*\n")
        self.assertEqual(
            defects, ["framework/templates/CONTEXT.md:1: порядок разделов расходится с разделом 6 framework/AGENTS.md"]
        )

    def test_lead_without_table_is_reported(self):
        write(self.root, "framework/AGENTS.md", "# Tech Lead\n\n## 6. Локальный уровень\n\nТаблицы нет.\n")
        self.assertEqual(
            self.template("# Проект\n\n## Что за проект\n\n*Продукт.*\n"),
            ["framework/AGENTS.md: нет раздела 6 с таблицей разделов CONTEXT.md"],
        )


class InitScript(unittest.TestCase):
    """init.sh подключает к фреймворку только новый пустой проект.

    Репозиторий фреймворка для теста собирается из рабочего каталога framework/ — вместе
    с незакоммиченными файлами, — и коммитится во временном каталоге: это фикстура теста,
    а не коммит в репозитории фреймворка.
    """

    SCRIPT = "external/zerolegacy-agents/framework/init.sh"
    CREATED = (
        "AGENTS.md",
        "CONTEXT.md",
        ".dockerignore",
        "docs/framework",
        "docs/usecases/readme.md",
        "sandbox/Dockerfile",
        "sandbox/compose.yaml",
        "sandbox/.dockerignore",
    )

    def setUp(self):
        if not shutil.which("git"):
            self.skipTest("нет git")
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.source = self.root / "source"
        shutil.copytree(check.ROOT / "framework", self.source / "framework")
        self.git(self.source, "init", "--quiet")
        self.git(self.source, "add", "--all")
        self.git(
            self.source, "-c", "user.name=test", "-c", "user.email=test@test",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "framework",
        )

    def tearDown(self):
        self.directory.cleanup()

    def git(self, cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)

    def project(self, name, connect=True):
        """Новый репозиторий — в состоянии сразу после git submodule add, если фреймворк подключен."""
        path = self.root / "project" / name
        path.mkdir(parents=True)
        self.git(path, "init", "--quiet")
        if connect:
            self.git(
                path, "-c", "protocol.file.allow=always", "submodule", "add", "--quiet",
                str(self.source), "external/zerolegacy-agents",
            )
        return path

    def init(self, project, *args, cwd=None):
        script = project / self.SCRIPT
        if not os.access(script, os.X_OK):
            self.fail("framework/init.sh без права на исполнение — chmod +x")
        return subprocess.run([str(script), *args], cwd=cwd or project, capture_output=True, encoding="utf-8")

    def read(self, project, name):
        return (project / name).read_text(encoding="utf-8")

    def assert_refused(self, project, result, word):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(word, result.stderr)
        for name in self.CREATED:
            self.assertFalse((project / name).exists(), name)

    def test_new_empty_project_is_connected(self):
        project = self.project("demo")
        result = self.init(project)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Фреймворк подключен: demo", result.stdout)
        for name in self.CREATED:
            self.assertTrue((project / name).exists(), name)
        self.assertEqual(os.readlink(project / "docs/framework"), "../external/zerolegacy-agents/framework")
        self.assertTrue((project / "docs/framework/AGENTS.md").is_file())
        entry = self.read(project, "AGENTS.md")
        self.assertEqual(entry.splitlines()[0], "# demo: инструкции для агентов")
        for name in ("AGENTS.md", "CONTEXT.md", "sandbox/compose.yaml"):
            self.assertNotIn("<проект>", self.read(project, name), name)
        for _, line in check.prose(entry):
            for ref in check.FRAMEWORK_PATH.findall(line):
                self.assertTrue((project / ref).exists(), ref)
        self.assertEqual(
            [line[3:] for line in self.read(project, "CONTEXT.md").splitlines() if line.startswith("## ")],
            check.context_sections(check.read(check.ROOT / "framework/AGENTS.md")),
        )
        self.assertIn("контейнере `demo-dev`", self.read(project, "CONTEXT.md"))
        self.assertIn("container_name: demo-dev\n", self.read(project, "sandbox/compose.yaml"))

    def test_name_is_normalized_and_argument_wins(self):
        for directory, args, name in (("My Demo", (), "my-demo"), ("проект", ("My_App",), "my-app")):
            with self.subTest(directory=directory, args=args):
                project = self.project(directory)
                result = self.init(project, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    self.read(project, "AGENTS.md").splitlines()[0], f"# {name}: инструкции для агентов"
                )
                self.assertIn(f"container_name: {name}-dev\n", self.read(project, "sandbox/compose.yaml"))

    def test_unusable_directory_name_is_refused_until_given(self):
        project = self.project("проект")
        self.assert_refused(project, self.init(project), "из имени каталога")
        self.assert_refused(project, self.init(project, "проект"), "из аргумента «проект»")
        self.assertEqual(self.init(project, "app").returncode, 0)

    def test_anything_but_new_empty_project_is_refused(self):
        project = self.project("with-file")
        write(project, "README.md", "В проекте уже есть файлы.\n")
        self.assert_refused(project, self.init(project), "файлы")

        project = self.project("with-commit")
        self.git(
            project, "-c", "user.name=test", "-c", "user.email=test@test",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "init",
        )
        self.assert_refused(project, self.init(project), "коммиты")

        project = self.project("with-copy", connect=False)
        shutil.copytree(self.source / "framework", project / "external/zerolegacy-agents/framework")
        self.assert_refused(project, self.init(project), "submodule")

        project = self.project("demo")
        (project / "notes").mkdir()  # пустой каталог git не считает файлом — проект все еще пуст
        self.assert_refused(project, self.init(project, cwd=project / "notes"), "из корня проекта")
        self.assert_refused(project, self.init(project, cwd=project / "external/zerolegacy-agents"), "из корня проекта")


class Repository(unittest.TestCase):
    """Сам репозиторий — без дефектов."""

    def test_repository_is_consistent(self):
        self.assertEqual(check.check_repo(check.ROOT), [])


if __name__ == "__main__":
    unittest.main()
