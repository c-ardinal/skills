# ja-lint-disable-file: 本テストは禁止表現を入力値として含む
"""lint_ja_output.py の検知精度（過検知・検知漏れ）と Hook 挙動の検証。"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "plugins/ja-editorial-guard/skills/ja-editorial-guard/scripts/lint_ja_output.py"
sys.path.insert(0, str(SCRIPT.parent))

import lint_ja_output as lint  # noqa: E402


def flagged_words(text: str, markdown: bool = True) -> list[str]:
    return [text[f.start:f.end] for f in lint.find_violations(text, markdown)]


class BanDetectionTest(unittest.TestCase):
    """「〜版」の判定"""

    SHOULD_FLAG = [
        ("最新版をインストールする。", "最新版"),
        ("Python版のSDKを利用する。", "Python版"),
        ("Windows 版も提供する。", "Windows 版"),
        ("v2版で修正済みである。", "v2版"),
        ("ベータ版を公開した。", "ベータ版"),
        ("デスクトップ版の設定", "デスクトップ版"),
        ("旧版との互換性", "旧版"),
        ("新版へ移行する。", "新版"),
        ("無料版と有料版の差異", "無料版"),
        ("開発版をビルドする。", "開発版"),
        ("古い版を削除する。", "い版"),
        ("CLI版とWeb版", "CLI版"),
        ("安定版を採用する。", "安定版"),
        ("更新版を配布する。", "更新版"),
    ]

    SHOULD_PASS = [
        "書籍を出版する。",
        "初版は2020年に刊行した。",
        "改訂版を参照する。",
        "第2版の正誤表",
        "第三版で章構成を変更した。",
        "版画と図版の権利は版元が保有する。",
        "版権表記を追加する。",
        "限定版と特別版、決定版を同梱する。",
        "数量限定版の在庫",
        "完全版のSkill構成",
        "文庫版と新書版",
        "ペーパーバック版を購入する。",
        "組版ルールに準拠する。",
        "「版」という文字",
        "日本語版のドキュメント",
        "文書の版数を管理する。",
        "A4版の用紙に印刷する。",
    ]

    def test_flag(self):
        for text, word in self.SHOULD_FLAG:
            with self.subTest(text=text):
                self.assertIn(word, flagged_words(text))

    def test_pass(self):
        for text in self.SHOULD_PASS:
            with self.subTest(text=text):
                self.assertEqual(flagged_words(text), [])


class MenDetectionTest(unittest.TestCase):
    """「〜面」の判定"""

    SHOULD_FLAG = [
        ("セキュリティ面の課題", "セキュリティ面"),
        ("パフォーマンス面で優位である。", "パフォーマンス面"),
        ("UI面の改善", "UI面"),
        ("コスト面を考慮する。", "コスト面"),
        ("運用面の負荷", "運用面"),
        ("性能面と機能面を評価する。", "性能面"),
        ("制御面と管理面を分離する。", "制御面"),
        ("安全面の対策", "安全面"),
        ("可用性面の要件", "可用性面"),
        ("保守性面で劣る。", "保守性面"),
        ("セキュリティの面で問題がある。", "の面"),
        ("ネットワーク面の詳細設定", "ネットワーク面"),
        ("非機能面の要件", "非機能面"),
        ("システム運用面の改善", "運用面"),
    ]

    SHOULD_PASS = [
        "ログイン画面を表示する。",
        "設定画面と管理画面",
        "UI画面の遷移",
        "表面処理と裏面の印刷",
        "側面から観察する。",
        "断面図を作成する。",
        "正面と背面",
        "平面と曲面",
        "困難な局面に直面する。",
        "対面で面談を実施する。",
        "全面的に刷新する。",
        "多面的な評価",
        "東京方面へ移動する。",
        "面積を算出する。",
        "面接の日程",
        "面倒な手順を自動化する。",
        "面白い挙動",
        "当面の方針",
        "一面に表示する。",
        "反面、コストが増加する。",
        "場面に応じて切り替える。",
        "レコードのA面とB面",
        "ガラス面に付着する。",
        "この面を下にして設置する。",
        "海に面した敷地",
        "両面印刷に対応する。",
        "メンバーの面々",
        "文面を修正する。",
        "額面通りに受け取る。",
        "版面の余白",
    ]

    def test_flag(self):
        for text, word in self.SHOULD_FLAG:
            with self.subTest(text=text):
                self.assertIn(word, flagged_words(text))

    def test_pass(self):
        for text in self.SHOULD_PASS:
            with self.subTest(text=text):
                self.assertEqual(flagged_words(text), [])


class OtherPatternTest(unittest.TestCase):
    SHOULD_FLAG = [
        "本番環境へ配備する。",
        "配備済みのサービス",
        "クラスの実体を生成する。",
        "設定を変更することができます。",
        "削除することが可能です。",
        "重要なので確認する。",
        "動作するけど、遅い。",
        "対応済みですが、未検証である。",
        "設定のやり方を記述する。",
        "認証の仕組みを解説する。",
    ]

    SHOULD_PASS = [
        "設定を変更できる。",
        "削除可能である。",
        "実体験に基づく。",
        "文字実体参照を利用する。",
        "具現化と実体化",
        "それは仕様なのでしょうか。",
        "認証の構造を解説する。",
    ]

    def test_flag(self):
        for text in self.SHOULD_FLAG:
            with self.subTest(text=text):
                self.assertTrue(flagged_words(text), text)

    def test_pass(self):
        for text in self.SHOULD_PASS:
            with self.subTest(text=text):
                self.assertEqual(flagged_words(text), [])


class PreprocessTest(unittest.TestCase):
    def test_inline_code_is_skipped(self):
        self.assertEqual(flagged_words("`最新版` という表記は禁止する。"), [])

    def test_fenced_code_is_skipped(self):
        text = "説明文である。\n```\n最新版 セキュリティ面\n```\n以上。"
        self.assertEqual(flagged_words(text), [])

    def test_nested_fence_is_skipped(self):
        text = "例を示す。\n````markdown\n```\n内側\n```\n最新版\n````\n以上。"
        self.assertEqual(flagged_words(text), [])

    def test_shorter_fence_does_not_close(self):
        text = "````\n```\n最新版\n````\n旧版"
        self.assertEqual(flagged_words(text), ["旧版"])

    def test_tilde_fence_is_skipped(self):
        self.assertEqual(flagged_words("~~~\n最新版\n~~~"), [])

    def test_inline_code_across_line_break_is_skipped(self):
        self.assertEqual(flagged_words("例: `tool install\n最新版` を実行する。"), [])

    def test_inline_code_does_not_cross_paragraph(self):
        self.assertEqual(flagged_words("`開始\n\n最新版の説明`"), ["最新版"])

    def test_double_backtick_span(self):
        self.assertEqual(flagged_words("``a ` 最新版``"), [])

    def test_indented_code_block_is_skipped(self):
        self.assertEqual(flagged_words("例を示す。\n\n    最新版\n    旧版\n\n以上。"), [])

    def test_indented_list_continuation_is_checked(self):
        text = "- 項目である。\n\n    最新版の補足説明\n"
        self.assertEqual(flagged_words(text), ["最新版"])

    def test_indented_line_without_blank_is_checked(self):
        self.assertEqual(flagged_words("段落である。\n    最新版"), ["最新版"])

    def test_inline_code_ending_with_url_is_skipped(self):
        self.assertEqual(flagged_words("`最新版 https://example.com` を参照する。"), [])

    def test_code_file_keeps_backticks(self):
        text = "const label = `最新版を取得`;"
        self.assertTrue(flagged_words(text, markdown=False))

    def test_url_is_skipped(self):
        self.assertEqual(flagged_words("参照: https://example.com/最新版"), [])

    def test_disable_line(self):
        self.assertEqual(flagged_words("最新版 <!-- ja-lint-disable-line -->"), [])

    def test_disable_region(self):
        text = "<!-- ja-lint-disable -->\n最新版\nセキュリティ面\n<!-- ja-lint-enable -->\n本文である。"
        self.assertEqual(flagged_words(text), [])
        text_after = text + "\n旧版"
        self.assertEqual(flagged_words(text_after), ["旧版"])

    def test_disable_file(self):
        self.assertEqual(flagged_words("<!-- ja-lint-disable-file -->\n最新版"), [])

    def test_marker_in_inline_code_does_not_disable(self):
        self.assertEqual(flagged_words("`ja-lint-disable-file` を記述する。最新版"), ["最新版"])

    def test_snippet_uses_original_text(self):
        messages = lint.check_text("ログイン画面の最新版")
        self.assertEqual(len(messages), 1)
        self.assertIn("ログイン画面の最新版", messages[0])


class HookTest(unittest.TestCase):
    def run_hook(self, payload: dict, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, **(env or {})},
        )

    def test_write_blocks(self):
        result = self.run_hook({"tool_name": "Write", "tool_input": {"file_path": "/tmp/a.md", "content": "最新版を導入する。"}})
        self.assertEqual(result.returncode, 2)
        self.assertIn("ja-editorial-guard", result.stderr)

    def test_write_clean_passes(self):
        result = self.run_hook({"tool_name": "Write", "tool_input": {"file_path": "/tmp/a.md", "content": "最新バージョンを導入する。"}})
        self.assertEqual(result.returncode, 0)

    def test_untargeted_extension_passes(self):
        result = self.run_hook({"tool_name": "Write", "tool_input": {"file_path": "/tmp/a.bin", "content": "最新版"}})
        self.assertEqual(result.returncode, 0)

    def test_multiedit_blocks(self):
        payload = {"tool_name": "MultiEdit", "tool_input": {"file_path": "/tmp/a.ts", "edits": [{"old_string": "a", "new_string": "// セキュリティ面の対策"}]}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_edit_respects_file_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dict.md"
            path.write_text("<!-- ja-lint-disable-file -->\n辞書\n", encoding="utf-8")
            payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": "辞書", "new_string": "最新版"}}
            self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_edit_inside_existing_fence_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("説明である。\n```\nPLACEHOLDER\n```\n", encoding="utf-8")
            payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": "PLACEHOLDER", "new_string": "最新版"}}
            self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_multiedit_inside_existing_region_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("<!-- ja-lint-disable -->\nA\n<!-- ja-lint-enable -->\nB\n", encoding="utf-8")
            payload = {"tool_name": "MultiEdit", "tool_input": {"file_path": str(path), "edits": [{"old_string": "A", "new_string": "セキュリティ面"}]}}
            self.assertEqual(self.run_hook(payload).returncode, 0)
            payload["tool_input"]["edits"] = [{"old_string": "B", "new_string": "セキュリティ面"}]
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_edit_ignores_preexisting_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("既存の最新版という記述。\n\n\n\n末尾の段落である。\n", encoding="utf-8")
            payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": "末尾の段落", "new_string": "末尾のセクション"}}
            self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_edit_near_existing_violation_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("最新版を参照する。\n説明を追加する。\n", encoding="utf-8")
            payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": "説明", "new_string": "詳細な説明"}}
            self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_edit_adding_same_word_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text("最新版を参照する。\n説明を追加する。\n", encoding="utf-8")
            payload = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": "説明", "new_string": "最新版の説明"}}
            result = self.run_hook(payload)
            self.assertEqual(result.returncode, 2)
            self.assertIn("最新版の説明", result.stderr)

    def test_edit_new_file_falls_back_to_new_string(self):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "/nonexistent/x.md", "old_string": "a", "new_string": "旧版"}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_field_file_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.md").write_text("運用面を改善する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "gh api repos/o/r/pulls -f title=test -F body=@body.md"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)
            payload["tool_input"]["command"] = "gh api repos/o/r/pulls --field 'body=@body.md'"
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_input_file_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.json").write_text('{"title":"test","body":"最新版"}', encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "gh api repos/o/r/issues --input body.json"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_input_escaped_json_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.json").write_text(json.dumps({"title": "test", "body": "最新版"}), encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "gh api repos/o/r/issues --input body.json"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_partially_quoted_path_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body text.md").write_text("最新版\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": 'gh api repos/o/r/issues -F body=@"body text.md"'}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_pr_body_file_equals_form_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.md").write_text("運用面を改善する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "gh pr create --title x --body-file=body.md"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_line_continuation_commands_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.md").write_text("最新版\n", encoding="utf-8")
            for command in ("gh api \\\n  repos/o/r/issues -F body=@body.md", "gh pr \\\n  create --body-file body.md"):
                with self.subTest(command=command):
                    payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": command}}
                    self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_body_argument_markdown_context(self):
        body_prose = "```\nexample\n```\n最新版を参照する。"
        body_fenced = "```\n最新版\n```\n説明である。"
        cases = [(body_prose, 2), (body_fenced, 0)]
        for body, expected in cases:
            with self.subTest(body=body):
                command = "gh pr create --title t --body " + shlex.quote(body)
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                self.assertEqual(self.run_hook(payload).returncode, expected)

    def test_heredoc_commit_falls_back_to_command(self):
        command = "git commit -F - <<'EOF'\n最新版へ更新\nEOF"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_cd_before_commit_resolves_message_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "repo").mkdir()
            Path(tmp, "repo", "msg.txt").write_text("最新版へ更新する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "cd repo && git commit -F msg.txt"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_global_repo_flag_blocks(self):
        for command in ("gh --repo o/r pr create --title t --body 最新版", "gh -R o/r issue create -b 最新版", "gh --repo=o/r api repos/o/r/issues -f body=最新版"):
            with self.subTest(command=command):
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_stdin_heredoc_with_title_blocks(self):
        command = "gh pr create --title test --body-file - <<'EOF'\n最新版を参照する。\nEOF"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_stdin_heredoc_clean_passes(self):
        command = "gh pr create --title test --body-file - <<'EOF'\n```\n最新版\n```\n説明である。\nEOF"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_attached_short_option_values_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "msg.txt").write_text("最新版へ更新する。\n", encoding="utf-8")
            for command in ("git commit -Fmsg.txt", "git commit -m clean -m最新版"):
                with self.subTest(command=command):
                    payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": command}}
                    self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_stdin_json_escapes_block(self):
        command = "gh api repos/o/r/issues --input - <<'EOF'\n" + '{"title":"test","body":"\\u6700\\u65b0\\u7248"}' + "\nEOF"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_field_file_clean_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "body.md").write_text("運用の観点で改善する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "gh api repos/o/r/pulls -F body=@body.md -F private=true"}}
            self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_git_commit_blocks(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": 'git commit -m "最新版へ更新"'}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_git_commit_with_options_blocks(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": 'git -C repo commit -m "セキュリティ面を強化"'}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_git_commit_message_file_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "msg.txt").write_text("運用面を改善する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "git commit -F msg.txt"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_git_c_option_message_file_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "repo").mkdir()
            Path(tmp, "repo", "msg.txt").write_text("最新版へ更新する。\n", encoding="utf-8")
            payload = {"tool_name": "Bash", "cwd": tmp, "tool_input": {"command": "git -C repo commit -F msg.txt"}}
            self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_gh_api_pull_blocks(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh api repos/o/r/pulls -f title=x -f body='旧版を削除'"}}
        self.assertEqual(self.run_hook(payload).returncode, 2)

    def test_other_bash_passes(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "echo 最新版"}}
        self.assertEqual(self.run_hook(payload).returncode, 0)

    def test_env_disable(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": "/tmp/a.md", "content": "最新版"}}
        self.assertEqual(self.run_hook(payload, {"JA_EDITORIAL_GUARD": "off"}).returncode, 0)

    def test_invalid_payload_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)


class RepositoryDocsTest(unittest.TestCase):
    """リポジトリ内の文書自体がlintを通過することを検証する（ドッグフーディング）。"""

    def test_docs_are_clean(self):
        targets = [ROOT / "README.md", *sorted((ROOT / "plugins").rglob("*.md"))]
        for path in targets:
            with self.subTest(path=str(path.relative_to(ROOT))):
                result = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
