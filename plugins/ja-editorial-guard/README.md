# ja-editorial-guard

英語直訳の漢語と口語的な和語を排除し、熟語とカタカナ語を中心とした日本語へ校正するプラグインである。校正プロトコルを定義する Skill と、NG 表現を機械的に検知する PreToolUse Hook で構成する。

## 構成

```text
ja-editorial-guard/
├── .claude-plugin/plugin.json      # プラグインマニフェスト
├── hooks/hooks.json                # PreToolUse Hook 定義（${CLAUDE_PLUGIN_ROOT} 参照）
└── skills/ja-editorial-guard/
    ├── SKILL.md                    # 校正プロトコル本体
    ├── references/ng-dictionary.md # NG 辞書・判定基準
    └── scripts/lint_ja_output.py   # NG 表現の検知スクリプト
```

## 導入

マーケットプレイス経由の導入手順は [リポジトリ README](../../README.md#導入手順) を参照する。プラグイン名は `ja-editorial-guard` である。

導入後は `/ja-editorial-guard:ja-editorial-guard` で Skill を明示的に呼出できる。Hook は導入時点から自動で有効になる。チャット環境で動作する要素は Skill のみであり、Hook は Claude Code と Cowork でのみ動作する。

### Skill 単体での手動配置

プラグイン機構を利用しない場合は、`skills/ja-editorial-guard/` ディレクトリを `~/.claude/skills/`（全プロジェクト共通）または `.claude/skills/`（プロジェクト固有）へ複製する。Hook を併用する場合は `~/.claude/settings.json` へ以下を追記する。

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/skills/ja-editorial-guard/scripts/lint_ja_output.py"
          }
        ]
      }
    ]
  }
}
```

claude.ai へ Skill 単体で登録する場合は、同ディレクトリを ZIP 圧縮し、[Customize > Skills](https://claude.ai/customize/skills) からアップロードする。

## Hook 仕様

`lint_ja_output.py` は PreToolUse Hook として以下の操作を検査し、NG 表現の検出時に終了コード 2 で実行をブロックする。Claude は指摘内容に従ってリライトし、操作を再実行する。

| 対象ツール | 検査対象 |
| :--- | :--- |
| `Write` / `Edit` / `MultiEdit` | Markdown・テキスト・主要なソースコード・設定ファイルへの書込内容。`Edit` / `MultiEdit` は編集前後の全文を検査し、編集で新規に発生した違反のみを指摘する（既存のコードブロック・抑止マーカーを考慮する） |
| `Bash` | `git commit`・`gh pr`・`gh issue`・`gh api`（PR/Issue 系）のコマンド文字列と、`-F` / `--body-file` / `-F key=@path` / `--input` で指定したメッセージファイル |

動作要件は `python3`（3.9 以降）である。`python3` が存在しない環境では Hook がエラー終了し、ブロックは発生しない。

### 検知ロジック

漢字1文字の直訳語（`版`・`面`）は正当な熟語が多数存在する。単純な文字一致では過検知が多発するため、**直前の語の文字種**で判定する。

- 英数字・カタカナ語の直後は検出する（例: `Python版`・`セキュリティ面`）。
- 漢字熟語の直後は NG 熟語リストの該当時のみ検出する（例: `最新版`・`運用面`・`可用性面`）。
- 独立した正当な熟語（例: `画面`・`表面`・`出版`・`初版`・`第2版`・`A面`）はホワイトリストで除外する。

ブロックは作業を停止させるため、検知漏れより過検知の抑制を優先する。判定基準の詳細は [ng-dictionary.md](skills/ja-editorial-guard/references/ng-dictionary.md) に記載する。

### 検査の抑止

| 手段 | 効果 |
| :--- | :--- |
| インラインコード・コードブロック | Markdown 内の該当箇所を検査対象外とする（禁止表現の引用・解説用） |
| `ja-lint-disable-line` | 記述した行を検査対象外とする |
| `ja-lint-disable` 〜 `ja-lint-enable` | 両マーカー間の行を検査対象外とする |
| `ja-lint-disable-file` | ファイル全体を検査対象外とする |
| 環境変数 `JA_EDITORIAL_GUARD=off` | 検査全体を無効化する |

### 手動検査

```bash
python3 plugins/ja-editorial-guard/skills/ja-editorial-guard/scripts/lint_ja_output.py README.md
```

違反を検出した場合は指摘を出力し、終了コード 1 で終了する。

## テスト

```bash
python3 -m unittest discover -s tests/ja-editorial-guard -t tests/ja-editorial-guard
```
