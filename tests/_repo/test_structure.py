"""リポジトリ全体の構造検証。プラグイン追加時の登録漏れ・命名不整合を検出する。"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGINS_DIR = ROOT / "plugins"
TESTS_DIR = ROOT / "tests"
README = ROOT / "README.md"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def load_marketplace() -> dict:
    return json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))


def is_external(entry: dict) -> bool:
    """リポジトリ外のソース（GitHub 等）を参照するエントリか判定する。外部エントリはローカルの構造検証対象外とする。"""
    return not isinstance(entry["source"], str)


def plugin_dirs() -> list[Path]:
    return sorted(p for p in PLUGINS_DIR.iterdir() if p.is_dir())


class MarketplaceConsistencyTest(unittest.TestCase):
    def test_every_plugin_dir_is_registered(self):
        entries = {e["name"]: e for e in load_marketplace()["plugins"]}
        for plugin in plugin_dirs():
            with self.subTest(plugin=plugin.name):
                self.assertIn(plugin.name, entries, "marketplace.json へ未登録")
                self.assertEqual(entries[plugin.name]["source"], f"./plugins/{plugin.name}")

    def test_every_entry_has_plugin_dir(self):
        for entry in load_marketplace()["plugins"]:
            if is_external(entry):
                continue
            with self.subTest(plugin=entry["name"]):
                self.assertTrue((ROOT / entry["source"]).is_dir(), "source のディレクトリが存在しない")

    def test_external_entries(self):
        # 外部リポジトリ由来のプラグインは GitHub ソースで参照し、ref/sha を固定せず常に最新版を取得する
        local = {p.name for p in plugin_dirs()}
        for entry in load_marketplace()["plugins"]:
            if not is_external(entry):
                continue
            with self.subTest(plugin=entry["name"]):
                source = entry["source"]
                self.assertEqual(source.get("source"), "github", "外部ソースは github 形式のみ許容")
                self.assertRegex(source.get("repo", ""), r"^[\w.-]+/[\w.-]+$")
                self.assertFalse({"ref", "sha"} & source.keys(), "外部ソースは ref/sha 非固定とする")
                self.assertNotIn(entry["name"], local, "plugins/ 配下のプラグイン名と重複")
                self.assertIn("external", entry.get("tags", []), "外部由来を示す external タグが必要")
                self.assertIn(f"](https://github.com/{source['repo']})", README.read_text(encoding="utf-8"),
                              "README の収録一覧へ外部リポジトリへのリンクが必要")

    def test_entry_names_unique(self):
        names = [e["name"] for e in load_marketplace()["plugins"]]
        self.assertEqual(len(names), len(set(names)), "marketplace.json のプラグイン名が重複")


class PluginLayoutTest(unittest.TestCase):
    def test_plugin_manifest(self):
        for plugin in plugin_dirs():
            with self.subTest(plugin=plugin.name):
                self.assertRegex(plugin.name, NAME_RE)
                manifest = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["name"], plugin.name, "plugin.json の name とディレクトリ名が不一致")
                self.assertTrue(manifest.get("version"), "version 未設定（更新が配信されない）")

    def test_plugin_readme(self):
        # プラグイン固有の記述はリポジトリ直下ではなく各プラグインの README へ記載する
        for plugin in plugin_dirs():
            with self.subTest(plugin=plugin.name):
                self.assertTrue((plugin / "README.md").is_file(), "プラグイン直下の README.md が存在しない")

    def test_skill_frontmatter(self):
        for plugin in plugin_dirs():
            for skill_md in sorted(plugin.glob("skills/*/SKILL.md")):
                with self.subTest(skill=str(skill_md.relative_to(ROOT))):
                    match = FRONTMATTER_RE.match(skill_md.read_text(encoding="utf-8"))
                    self.assertIsNotNone(match, "frontmatter が存在しない")
                    fields = dict(
                        line.split(":", 1) for line in match.group(1).splitlines() if ":" in line
                    )
                    self.assertEqual(fields.get("name", "").strip(), skill_md.parent.name)
                    self.assertTrue(fields.get("description", "").strip(), "description 未設定")

    def test_hooks_use_plugin_root(self):
        for plugin in plugin_dirs():
            hooks = plugin / "hooks" / "hooks.json"
            if not hooks.exists():
                continue
            with self.subTest(plugin=plugin.name):
                data = json.loads(hooks.read_text(encoding="utf-8"))
                for groups in data["hooks"].values():
                    for group in groups:
                        for hook in group["hooks"]:
                            if hook.get("type") == "command":
                                self.assertIn("${CLAUDE_PLUGIN_ROOT}", hook["command"], "絶対パス・相対パスの直書きは禁止")


class TestLayoutTest(unittest.TestCase):
    def test_test_dirs_match_plugins(self):
        names = {p.name for p in plugin_dirs()}
        for test_dir in sorted(p for p in TESTS_DIR.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
            with self.subTest(test_dir=test_dir.name):
                self.assertIn(test_dir.name, names, "tests/<plugin-name>/ はプラグイン名と一致させる")


if __name__ == "__main__":
    unittest.main()
