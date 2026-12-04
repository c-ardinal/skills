# skills

c-ardinal の個人用エージェントSkill群を管理するリポジトリである。Claude Code のプラグインマーケットプレイス形式で構成しており、Claude Code（CLI・デスクトップ・クラウドセッション）と claude.ai・Cowork から導入できる。

## 収録プラグイン

| プラグイン | 出典 | 概要 | 構成要素 |
| :--- | :--- | :--- | :--- |
| [ja-editorial-guard](plugins/ja-editorial-guard) | 本リポジトリ | 英語直訳の漢語と口語的な和語を排除し、熟語とカタカナ語を中心とした日本語へ校正する | Skill・PreToolUse Hook |
| [emil](https://github.com/emilkowalski/skills) | **外部**（emilkowalski/skills） | UI 設計・アニメーション・モーション・ジェスチャー・デザインレビュー用の Skill 群 | Skill |

外部由来のプラグインは本リポジトリへ複製せず、`marketplace.json` から GitHub ソースとして参照する。`ref`・`sha` を固定しないため、導入・更新時は常に外部リポジトリのデフォルトブランチ最新コミットを取得する。仕様・ライセンスは各外部リポジトリの記載に従う。

## リポジトリ構成

```text
.
├── .claude-plugin/
│   └── marketplace.json            # マーケットプレイス定義（名称: c-ardinal-skills）
├── plugins/
│   └── <plugin-name>/
│       ├── .claude-plugin/plugin.json  # プラグインマニフェスト
│       ├── README.md               # プラグイン固有の仕様・利用方法
│       ├── hooks/hooks.json        # Hook 定義（任意。${CLAUDE_PLUGIN_ROOT} 参照）
│       └── skills/<skill-name>/SKILL.md
├── tests/
│   ├── _repo/                      # リポジトリ全体の構造検証（全プラグイン共通）
│   └── <plugin-name>/              # プラグイン固有のテスト（ディレクトリ名 = プラグイン名）
├── scripts/run_tests.sh            # 全テストの一括実行
└── .github/workflows/test.yml      # テスト・全プラグインのマニフェスト検証の CI
```

## 導入手順

以下の `<plugin-name>` は「収録プラグイン」の名称へ置換する。各プラグイン固有の利用方法・仕様は、各プラグインの README を参照する。

### A. Claude Code（CLI・デスクトップ・IDE）

セッション内で以下を実行する。マーケットプレイス登録とプラグイン導入を1コマンドで実行できる（Claude Code v2.1.275 以降）。

```text
/plugin install <plugin-name> --marketplace c-ardinal/skills
```

旧バージョンの Claude Code では、マーケットプレイス登録と導入を個別に実行する。

```text
/plugin marketplace add c-ardinal/skills
/plugin install <plugin-name>@c-ardinal-skills
```

シェルから導入する場合は以下を実行する。

```bash
claude plugin install <plugin-name> --marketplace c-ardinal/skills
```

導入後は `/<plugin-name>:<skill-name>` で Skill を明示的に呼出できる。Hook を含むプラグインは導入時点から Hook が自動で有効になる。

### B. クラウド環境（Claude Code on the web・claude.ai・Cowork）

クラウドセッションは手元の Claude Code に導入したプラグインを参照しない。claude.ai アカウントへ登録する必要がある。

1. [Customize > Plugins](https://claude.ai/customize/plugins) を開く。
2. **Add > Add marketplace** を選択し、`c-ardinal/skills` を入力する。
3. 一覧に表示された対象プラグインを追加する。
4. 新規セッションを開始する。既存のターミナルセッションでは `/reload-plugins` を実行する。

アカウントへ登録したプラグインは、チャット・Cowork・Claude Code（`<name>@synced` として同期）の全環境で利用できる。ただし、チャットで動作する要素は Skill のみである。Hook は Claude Code と Cowork でのみ動作する。

### C. プロジェクト単位での有効化

特定リポジトリの共同作業者全員へ適用する場合は、対象リポジトリの `.claude/settings.json` へ以下を追記する。

```json
{
  "extraKnownMarketplaces": {
    "c-ardinal-skills": {
      "source": { "source": "github", "repo": "c-ardinal/skills" }
    }
  },
  "enabledPlugins": {
    "<plugin-name>@c-ardinal-skills": true
  }
}
```

### D. プラグイン固有の導入方法

Skill 単体の手動配置等、プラグイン固有の導入方法は各プラグインの README に記載する。

## 開発

### テスト

```bash
./scripts/run_tests.sh -v      # 全テスト
python3 -m unittest discover -s tests/<plugin-name> -t tests/<plugin-name>   # 特定プラグインのみ
claude plugin validate .
```

`run_tests.sh` は `tests/` 直下の各ディレクトリを独立プロセスで実行する。このため、プラグイン間でテストモジュール名が重複しても衝突しない。CI は同スクリプトと、`plugins/*/` 全件の `claude plugin validate` を実行する。プラグイン追加時に CI 定義の変更は不要である。

`tests/_repo/` は以下の不整合を検出する。

- `plugins/` 配下のディレクトリと `marketplace.json` の登録内容の不一致
- `plugin.json` の `name` とディレクトリ名の不一致、`version` の未設定
- プラグイン直下の `README.md` の欠落
- 外部プラグインの不正な定義（GitHub 以外のソース、`ref`・`sha` の固定、`external` タグ・README 収録一覧へのリンクの欠落、名称重複）
- `SKILL.md` の frontmatter 欠落、`name` とディレクトリ名の不一致
- `${CLAUDE_PLUGIN_ROOT}` を参照しない Hook コマンド
- プラグイン名と一致しない `tests/` 配下のディレクトリ

### 命名規則

| 対象 | 規則 |
| :--- | :--- |
| プラグインディレクトリ | `plugins/<plugin-name>/`（kebab-case、`plugin.json` の `name` と一致） |
| プラグイン README | `plugins/<plugin-name>/README.md`（プラグイン固有の仕様・利用方法を記載） |
| Skill ディレクトリ | `plugins/<plugin-name>/skills/<skill-name>/`（`SKILL.md` の `name` と一致） |
| テストディレクトリ | `tests/<plugin-name>/`（プラグイン名と一致）。全体共通は `tests/_repo/` |
| テストファイル | `test_*.py`（unittest の探索対象） |

### Skill の追加手順

1. `plugins/<plugin-name>/` を作成し、`.claude-plugin/plugin.json`・`README.md`・`skills/<skill-name>/SKILL.md` を配置する。
2. `.claude-plugin/marketplace.json` の `plugins` 配列へエントリを追加し、本 README の「収録プラグイン」表へ1行追加する。
3. スクリプトを含む場合は `tests/<plugin-name>/test_*.py` を作成する。
4. `./scripts/run_tests.sh` と `claude plugin validate .` で検証する。

### 外部プラグインの追加手順

claude.ai では同一リポジトリ名（例: `<owner>/skills`）のマーケットプレイスを複数登録できない。名称が衝突する外部マーケットプレイスのプラグインは、以下の手順で本マーケットプレイス経由の参照へ切替える。

1. 外部リポジトリの `.claude-plugin/marketplace.json` を確認し、対象プラグインの名称と配置を特定する。
2. 本リポジトリの `marketplace.json` の `plugins` 配列へ、`"source": { "source": "github", "repo": "<owner>/<repo>" }` 形式のエントリを追加する。`tags` へ `external` を含める。外部プラグインがリポジトリ直下以外に存在する場合は `git-subdir` 形式を使用し、構造検証を併せて拡張する。
3. 本 README の「収録プラグイン」表へ、出典を **外部** と明記した1行を追加する。
4. `./scripts/run_tests.sh` と `claude plugin validate .` で検証する。

外部プラグインは `plugins/` 配下・`tests/` 配下のディレクトリを作成しない。`version` の管理も外部リポジトリ側に従う。

既存プラグインを更新した場合は、`plugin.json` の `version` を更新する。`version` を据え置いた場合、導入済み環境へ更新内容は配信されない。

## ライセンス

[MIT](LICENSE)
