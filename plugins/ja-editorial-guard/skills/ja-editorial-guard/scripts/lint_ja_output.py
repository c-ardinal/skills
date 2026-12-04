#!/usr/bin/env python3
# ja-lint-disable-file: 本スクリプトは禁止表現を定義として含むため、自己検査の対象外とする
"""ja-editorial-guard 日本語NG表現検知スクリプト。

2種類の起動モードを持つ。

1. Claude Code の PreToolUse Hook（引数なし、標準入力にHookペイロードJSON）
   - Write / Edit / MultiEdit: 対象拡張子のファイルへ書き込むテキストを検査する。
   - Bash: git commit・gh pr・gh issue・gh api（PR/Issue系）の実行時にコマンド文字列と
     メッセージファイルを検査する。
   - 違反検出時は標準エラー出力へ指摘を書き込み、終了コード 2 で実行をブロックする。
2. 手動検査 CLI（引数にファイルパス）
   - 違反検出時は標準出力へ指摘を書き込み、終了コード 1 で終了する。

環境変数 JA_EDITORIAL_GUARD=off で検査全体を無効化できる。
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# ---------------------------------------------------------------------------
# 設定値
# ---------------------------------------------------------------------------

DISABLE_ENV = "JA_EDITORIAL_GUARD"
DISABLE_VALUES = {"off", "0", "false", "no", "disable", "disabled"}

MAX_REPORTED = 20
SNIPPET_RADIUS = 12
MASK_CHAR = "〓"

MARKDOWN_EXTENSIONS = (".md", ".mdx", ".markdown", ".txt", ".rst", ".adoc")
CODE_EXTENSIONS = (
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro",
    ".json", ".yaml", ".yml", ".toml", ".html", ".htm", ".xml",
    ".py", ".go", ".rs", ".java", ".kt", ".swift", ".rb", ".php",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".dart", ".scala",
    ".css", ".scss", ".po", ".properties", ".strings", ".arb",
)
TARGET_EXTENSIONS = MARKDOWN_EXTENSIONS + CODE_EXTENSIONS

# 「版」「面」を含む正当な熟語。直前が漢字でない位置（独立した熟語）のみ、判定前に同一長のマスク文字へ置換する。
# 直前が漢字の場合（例: 「安全面」中の「全面」）はマスクせず、NG熟語リストで判定する。
WHITELIST_WORDS = [
    # 面
    "画面", "表面", "裏面", "背面", "側面", "断面", "正面", "平面", "局面", "盤面",
    "斜面", "対面", "直面", "全面", "方面", "前面", "後面", "両面", "片面", "曲面",
    "球面", "水面", "海面", "路面", "地面", "壁面", "紙面", "誌面", "帳面", "文面",
    "額面", "場面", "一面", "多面", "反面", "当面", "体面", "顔面", "仮面", "覆面",
    "鏡面", "液面", "界面", "上面", "下面", "底面", "外面", "内面", "版面",
    "面積", "面接", "面談", "面会", "面識", "面倒", "面白", "面目", "面持", "面影",
    "面子", "面々", "面前", "面舵", "面取", "面的",
    # 版
    "出版", "初版", "再版", "重版", "絶版", "改訂版", "改版", "縮刷版", "愛蔵版",
    "限定版", "特別版", "決定版", "完全版", "普及版", "豪華版", "復刻版", "海賊版",
    "文庫版", "新書版", "単行本版", "電子書籍版", "版権", "版元", "版図", "版画", "版下",
    "版木", "版型", "版組", "活版", "凸版", "凹版", "平版", "孔版", "製版",
    "組版", "写真版", "図版", "木版", "銅版", "石版", "鉛版",
]
WHITELIST_PATTERNS = [
    re.compile(r"第[0-9０-９一二三四五六七八九十百]+版"),  # 出版物の版次
    re.compile(r"(?<![A-Za-zＡ-Ｚａ-ｚ0-9０-９])[A-ZＡ-Ｚ]面"),  # A面・B面
    re.compile(r"(?<![A-Za-zＡ-Ｚａ-ｚ0-9０-９])[ABＡＢ][0-9０-９]{1,2}版"),  # A4版・B5版（用紙サイズ）
]

# カタカナ語＋「版」「面」のうち許容する語（語末一致）
KATAKANA_OK_BAN = ("ペーパーバック", "ハードカバー", "ポケット", "コミック", "カラー", "モノクロ")
KATAKANA_OK_MEN = ("ガラス", "レンズ", "ミラー", "テーブル", "ディスク", "パネル", "タイヤ", "レコード", "コンクリート")

# 漢字熟語＋「版」で検出する語（1文字の語は完全一致、2文字以上は語末一致）
NG_KANJI_BAN = (
    "新", "旧", "前", "次", "現",
    "最新", "最終", "更新", "現行", "次期", "前回", "今回", "安定", "開発", "試用", "体験",
    "無料", "有料", "製品", "正式", "簡易", "軽量", "標準", "通常", "拡張", "上位", "下位",
    "互換", "修正", "改良", "評価", "先行", "早期", "公開", "配布", "移植", "派生", "検証",
    "試験", "暫定", "仮", "旧来", "従来", "後継",
)
# 漢字熟語＋「面」で検出する語（1文字の語は完全一致、2文字以上は語末一致）
NG_KANJI_MEN = (
    "性能", "運用", "機能", "技術", "制御", "管理", "安全", "品質", "費用", "保守", "設計",
    "実装", "開発", "速度", "体制", "環境", "構成", "仕様", "資金", "人材", "予算", "価格",
    "処理", "効率", "経営", "財務", "法務", "法律", "制度", "教育", "組織", "業務", "戦略",
    "収益", "工数", "負荷", "精度", "表現", "内容", "構造", "経済", "金銭", "時間", "工程",
)

FOLLOW_OK_BAN = ("画", "権", "元", "下", "図", "木", "型", "面", "組", "数", "次")
FOLLOW_OK_MEN = ("倒", "白", "積", "接", "談", "会", "識", "目", "持", "影", "子", "的", "々", "前")

ADVICE_BAN = "不自然な「〜版」が検出されました。「〜バージョン」に置換してください（例: 最新版 → 最新バージョン、Python版 → Pythonのバージョン）。"
ADVICE_MEN = "不自然な「〜面」が検出されました。「観点」「側面」「レイヤー」「プレーン」「UI」等に置換してください（例: セキュリティ面 → セキュリティの観点）。"

# 単純な正規表現で検出するNG表現（正規表現, 修正指示）
NG_PATTERNS = [
    (
        re.compile(r"配備(?:する|した|して|され|させ|し[、。]|を|が|の|は|済|先|時)"),
        "IT文脈の「配備」は「デプロイ」に置換してください。",
    ),
    (
        re.compile(r"(?<!実)実体(?!験|化|的|参照|関連|法)"),
        "オブジェクトやプロセスの意味での「実体」は「インスタンス」に置換してください。",
    ),
    (
        re.compile(r"することが(?:でき(?:る|ます|ない|ません)|可能(?:です|である|だ))"),
        "冗長な助動詞表現「〜することができる」は、可能動詞（「〜できる」）または「〜可能である」に簡潔化してください。",
    ),
    (
        re.compile(r"なので(?!しょう|す)|だけど|(?<![だ])けど[、。,，]|ですが[、。,，]"),
        "口語的な接続詞（「なので」「だけど」「けど」「ですが」）は「〜ため」「しかし」「一方で」に修正してください。",
    ),
    (
        re.compile(r"のやり方|の仕方"),
        "稚拙な和語表現（「〜のやり方」）は「〜の手法」「手順」「アプローチ」に置換してください。",
    ),
    (
        re.compile(r"の仕組み"),
        "和語表現（「〜の仕組み」）は「〜の構造」「アーキテクチャ」「メカニズム」に置換してください。",
    ),
]

URL_RE = re.compile(r"https?://[^\s`]+")
FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
INDENTED_CODE_RE = re.compile(r"^(?: {4}|\t)")
LIST_ITEM_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]")
# 段落内（空行を跨がない範囲）の改行を含むコードスパンにも一致させる
INLINE_CODE_RE = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n)[\s\S])+?)(?<!`)\1(?!`)")

MARKER_FILE = "ja-lint-disable-file"
MARKER_LINE = "ja-lint-disable-line"
MARKER_REGION_START = "ja-lint-disable"
MARKER_REGION_END = "ja-lint-enable"

# Bash コマンドのうち検査対象とするもの
COMMIT_CMD_RE = re.compile(r"\bgit\b[^\n|;&]*?\scommit\b")
# gh の継承フラグ（-R/--repo 等）がサブコマンドより前に置かれる記法も許容する
_GH_PREFIX = r"\bgh(?:\s+-{1,2}[\w-]+(?:[= ](?!pr\b|issue\b|api\b)\S+)?)*"
GH_TEXT_CMD_RE = re.compile(_GH_PREFIX + r"\s+(?:pr|issue)\s+(?:create|edit|comment|review)\b")
GH_API_TEXT_RE = re.compile(_GH_PREFIX + r"\s+api\b[^\n]*?(?:/pulls|/issues|/comments|/reviews)")


# ---------------------------------------------------------------------------
# 文字種判定
# ---------------------------------------------------------------------------

def _is_ascii_word(ch: str) -> bool:
    return bool(re.match(r"[A-Za-z0-9Ａ-Ｚａ-ｚ０-９._+#\-]", ch))


def _is_katakana(ch: str) -> bool:
    return ("゠" <= ch <= "ヿ" and ch != "・") or ("ｦ" <= ch <= "ﾟ")


def _is_kanji(ch: str) -> bool:
    return "一" <= ch <= "鿿" or ch in "々〆"


def _is_hiragana(ch: str) -> bool:
    return "぀" <= ch <= "ゟ"


def _char_class(ch: str) -> str:
    if _is_ascii_word(ch):
        return "ascii"
    if _is_katakana(ch):
        return "katakana"
    if _is_kanji(ch):
        return "kanji"
    if _is_hiragana(ch):
        return "hiragana"
    return "other"


def _preceding_run(text: str, index: int) -> tuple[str, str, int]:
    """index 直前の同一文字種の連続（空白は読み飛ばす）を返す。(文字種, 語, 語の開始位置)"""
    pos = index - 1
    while pos >= 0 and text[pos] in " 　":
        pos -= 1
    if pos < 0:
        return "other", "", index
    cls = _char_class(text[pos])
    if cls == "other":
        return "other", "", pos + 1
    end = pos + 1
    while pos >= 0 and _char_class(text[pos]) == cls:
        pos -= 1
    return cls, text[pos + 1:end], pos + 1


def _matches_kanji_list(run: str, words: tuple[str, ...]) -> bool:
    for word in words:
        if len(word) == 1:
            if run == word:
                return True
        elif run.endswith(word):
            return True
    return False


# ---------------------------------------------------------------------------
# 前処理
# ---------------------------------------------------------------------------

def _blank(segment: str) -> str:
    """改行を保持したまま同一長の空白へ置換する。"""
    return re.sub(r"[^\n]", " ", segment)


def _strip_markdown_code(text: str) -> str:
    """コードブロックとインラインコードを空白化する。

    閉じフェンスは開きフェンスと同一文字・同等以上の長さで、後続文字のない行のみ受理する
    （CommonMark 準拠。4連バッククォート内の3連バッククォートで終了しない）。
    インラインコードはフェンス外の連続行をまとめて処理し、段落内の改行を跨ぐスパンも除外する。
    """
    lines = text.split("\n")
    open_char, open_len = "", 0
    result: list[str] = []
    prose: list[str] = []

    def flush() -> None:
        if prose:
            chunk = "\n".join(prose)
            result.extend(INLINE_CODE_RE.sub(lambda m: _blank(m.group(0)), chunk).split("\n"))
            prose.clear()

    prev_blank = True
    in_list = False
    in_indented = False
    for line in lines:
        fence = FENCE_RE.match(line)
        if open_len == 0:
            is_blank = not line.strip()
            # インデントコードブロック: 空行直後（リスト文脈外）の4スペース・タブ字下げ行
            if INDENTED_CODE_RE.match(line) and (in_indented or (prev_blank and not in_list)):
                flush()
                in_indented = True
                result.append(_blank(line))
                continue
            if not is_blank:
                in_indented = False
                if LIST_ITEM_RE.match(line):
                    in_list = True
                elif not line.startswith((" ", "\t")):
                    in_list = False
            prev_blank = is_blank
            if fence and not (fence.group(1)[0] == "`" and "`" in fence.group(2)):
                flush()
                open_char, open_len = fence.group(1)[0], len(fence.group(1))
                result.append(_blank(line))
                continue
            prose.append(line)
            continue
        if (
            fence
            and fence.group(1)[0] == open_char
            and len(fence.group(1)) >= open_len
            and not fence.group(2).strip()
        ):
            open_char, open_len = "", 0
        result.append(_blank(line))
    flush()
    return "\n".join(result)


def _apply_markers(text: str) -> str | None:
    """抑止マーカーを適用する。ファイル単位の抑止時は None を返す。"""
    if MARKER_FILE in text:
        return None
    lines = text.split("\n")
    disabled = False
    result = []
    for line in lines:
        has_start = MARKER_REGION_START in line.replace(MARKER_LINE, "").replace(MARKER_FILE, "")
        has_end = MARKER_REGION_END in line
        if MARKER_LINE in line or disabled or has_start:
            result.append(_blank(line))
        else:
            result.append(line)
        if has_start and not has_end:
            disabled = True
        elif has_end:
            disabled = False
    return "\n".join(result)


_WHITELIST_WORD_PATTERNS = [
    re.compile(r"(?<![\u4e00-\u9fff々])" + re.escape(word))
    for word in sorted(WHITELIST_WORDS, key=len, reverse=True)
]


def _mask_whitelist(text: str) -> str:
    def mask(m: re.Match) -> str:
        return MASK_CHAR * len(m.group(0))

    for pattern in WHITELIST_PATTERNS:
        text = pattern.sub(mask, text)
    for pattern in _WHITELIST_WORD_PATTERNS:
        text = pattern.sub(mask, text)
    return text


def prepare(text: str, markdown: bool) -> str | None:
    """検査用テキストを生成する。全置換は同一長のため、位置は原文と一致する。"""
    # コードスパンの区切り記号を URL マスクで消費しないよう、Markdown コード除外を先に実行する
    cleaned = _strip_markdown_code(text) if markdown else text
    cleaned = URL_RE.sub(lambda m: _blank(m.group(0)), cleaned)
    cleaned = _apply_markers(cleaned)
    if cleaned is None:
        return None
    return _mask_whitelist(cleaned)


# ---------------------------------------------------------------------------
# 判定
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Finding:
    start: int
    end: int
    advice: str


def _judge_ban(text: str, i: int) -> bool:
    if text[i + 1:i + 2] in FOLLOW_OK_BAN:
        return False
    cls, run, _ = _preceding_run(text, i)
    if cls == "ascii":
        return True
    if cls == "katakana":
        return not run.endswith(KATAKANA_OK_BAN)
    if cls == "kanji":
        return _matches_kanji_list(run, NG_KANJI_BAN)
    if cls == "hiragana":
        return True
    return False


def _judge_men(text: str, i: int) -> bool:
    if text[i + 1:i + 2] in FOLLOW_OK_MEN:
        return False
    cls, run, _ = _preceding_run(text, i)
    if cls == "ascii":
        return True
    if cls == "katakana":
        return not run.endswith(KATAKANA_OK_MEN)
    if cls == "kanji":
        return _matches_kanji_list(run, NG_KANJI_MEN) or (len(run) >= 2 and run.endswith("性"))
    if cls == "hiragana":
        if run.endswith(("この", "その", "あの", "どの")):
            return False
        return run.endswith(("の", "という"))
    return False


def find_violations(text: str, markdown: bool = True) -> list[Finding]:
    cleaned = prepare(text, markdown)
    if cleaned is None:
        return []
    findings: list[Finding] = []
    for i, ch in enumerate(cleaned):
        if ch == "版" and _judge_ban(cleaned, i):
            _, _, start = _preceding_run(cleaned, i)
            findings.append(Finding(start, i + 1, ADVICE_BAN))
        elif ch == "面" and _judge_men(cleaned, i):
            _, _, start = _preceding_run(cleaned, i)
            findings.append(Finding(start, i + 1, ADVICE_MEN))
    for pattern, advice in NG_PATTERNS:
        for m in pattern.finditer(cleaned):
            findings.append(Finding(m.start(), m.end(), advice))
    findings.sort(key=lambda f: f.start)
    return findings


def _format_all(text: str, findings: list[Finding], label: str = "") -> list[str]:
    messages = []
    prefix = f"[{label}] " if label else ""
    for f in findings:
        start = max(0, f.start - SNIPPET_RADIUS)
        end = min(len(text), f.end + SNIPPET_RADIUS)
        snippet = text[start:end].replace("\n", " ")
        word = text[f.start:f.end]
        messages.append(f"- {prefix}「{word}」 `...{snippet}...` -> {f.advice}")
    return messages


def check_text_all(text: str, markdown: bool = True, label: str = "") -> list[str]:
    """重複を除去しない指摘一覧（編集前後の差分判定用）。"""
    return _format_all(text, find_violations(text, markdown), label)


def check_text(text: str, markdown: bool = True, label: str = "") -> list[str]:
    return list(dict.fromkeys(check_text_all(text, markdown, label)))


# ---------------------------------------------------------------------------
# Hook 処理
# ---------------------------------------------------------------------------

def _is_markdown_path(path: str) -> bool:
    return path.lower().endswith(MARKDOWN_EXTENSIONS)


def _message_args(command: str, is_gh_api: bool) -> list[str]:
    """コマンドからメッセージ本文の引数値を抽出する（git -m・gh --title/--body・gh api -f/-F key=value）。"""
    values = _option_values(command, ("-m", "--message", "-t", "--title", "-b", "--body"))
    if is_gh_api:
        for value in _option_values(command, ("-f", "--raw-field", "-F", "--field")):
            key, sep, rest = value.partition("=")
            if sep and not rest.startswith("@"):
                values.append(rest)
    return [v for v in values if v]


HEREDOC_RE = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][\w-]*)\1[^\n]*\n(.*?)\n[ \t]*\2[ \t]*(?:\n|$)", re.S)


def _heredoc_bodies(command: str) -> list[str]:
    """コマンド内のヒアドキュメント本文を列挙する。"""
    return [m.group(3) for m in HEREDOC_RE.finditer(command)]


def _reads_stdin(command: str) -> bool:
    """メッセージ・本文を標準入力から読み込む指定（-F - / --body-file - / --input - / key=@-）の有無を判定する。"""
    values = _option_values(command, ("-F", "--file", "--body-file", "--input", "--field"))
    return any(v == "-" or v.endswith("=@-") for v in values)


def _shell_effective_dir(command: str, cwd: Path) -> Path:
    """対象コマンドより前の `cd <path> &&` / `cd <path>;` を反映した作業ディレクトリを返す。"""
    target = re.search(r"\b(?:git|gh)\b", command)
    prefix = command[: target.start()] if target else command
    effective = cwd
    for m in re.finditer(r"(?:^|[;&|(]\s*)cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", prefix):
        try:
            raw = shlex.split(m.group(1))[0]
        except (ValueError, IndexError):
            continue
        path = Path(os.path.expanduser(raw))
        effective = path if path.is_absolute() else effective / path
    return effective


def _git_effective_dir(command: str, cwd: Path) -> Path:
    """git commit の -C <path> 指定を反映した実効ディレクトリを返す（複数指定は累積適用）。"""
    m = re.search(r"\bgit\b([^\n|;&]*?)\scommit\b", command)
    if not m:
        return cwd
    try:
        tokens = shlex.split(m.group(1))
    except ValueError:
        return cwd
    effective = cwd
    for i, token in enumerate(tokens):
        if token == "-C" and i + 1 < len(tokens):
            target = Path(os.path.expanduser(tokens[i + 1]))
            effective = target if target.is_absolute() else effective / target
    return effective


def _option_values(command: str, flags: tuple[str, ...]) -> list[str]:
    """コマンド全体をシェル規則で分割し、指定オプションの値を列挙する（`-F x` / `-Fx` / `--file=x` 形式）。

    引数の一部のみを引用符で囲む記法（例: body=@"a b.md"）も正しく解釈する。
    """
    try:
        tokens = shlex.split(command, comments=False, posix=True)
    except ValueError:
        return []
    values = []
    for i, token in enumerate(tokens):
        for flag in flags:
            if token == flag and i + 1 < len(tokens):
                values.append(tokens[i + 1])
            elif flag.startswith("--") and token.startswith(flag + "="):
                values.append(token[len(flag) + 1:])
            elif len(flag) == 2 and token.startswith(flag) and len(token) > 2 and token[1] != "-":
                # 短縮オプションの値連結記法（-Fmsg.txt / -m最新版）
                values.append(token[2:])
    return values


def _resolve_files(raws: list[str], cwd: Path) -> list[Path]:
    paths = []
    for raw in raws:
        if not raw or raw == "-":
            continue
        candidate = Path(os.path.expanduser(raw))
        if not candidate.is_absolute():
            candidate = cwd / candidate
        if candidate.is_file():
            paths.append(candidate)
    return paths


def _message_files(command: str, cwd: Path) -> list[Path]:
    """git commit -F / gh pr・issue --body-file で指定したメッセージファイルを列挙する。"""
    if COMMIT_CMD_RE.search(command):
        cwd = _git_effective_dir(command, cwd)
    return _resolve_files(_option_values(command, ("-F", "--file", "--body-file")), cwd)


def _api_field_files(command: str, cwd: Path) -> list[Path]:
    """gh api の -F/--field key=@path と --input path で指定したファイルを列挙する（標準入力は対象外）。"""
    raws = [v.partition("=@")[2] for v in _option_values(command, ("-F", "--field")) if "=@" in v]
    raws += _option_values(command, ("--input",))
    return _resolve_files(raws, cwd)


def _apply_edits(original: str, edits: list[dict]) -> str | None:
    """Edit/MultiEdit の適用後テキストを生成する。old_string 不一致時は None を返す。"""
    text = original
    for edit in edits:
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or not old or old not in text:
            return None
        text = text.replace(old, new) if edit.get("replace_all") else text.replace(old, new, 1)
    return text


def _new_findings(before: str, after: str, markdown: bool, label: str) -> list[str]:
    """編集前後の全文を検査し、編集で新規に発生した違反のみを返す。

    コードブロック・抑止マーカー等の周辺コンテキストを考慮したうえで判定するため、
    new_string 単体の検査より誤検知が少ない。既存の違反は編集をブロックしない。
    違反の同一性は表示用スニペットではなく（該当語, 指摘内容）の件数で判定し、
    増加分は編集範囲に近い違反から優先して報告する。
    """
    def key(text: str, f: Finding) -> tuple[str, str]:
        return text[f.start:f.end], f.advice

    previous = Counter(key(before, f) for f in find_violations(before, markdown))
    current = find_violations(after, markdown)
    counts = Counter(key(after, f) for f in current)

    # 編集範囲（共通接頭辞・共通接尾辞を除いた区間）
    prefix = 0
    limit = min(len(before), len(after))
    while prefix < limit and before[prefix] == after[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit - prefix and before[-1 - suffix] == after[-1 - suffix]:
        suffix += 1
    edit_start, edit_end = prefix, len(after) - suffix

    def distance(f: Finding) -> int:
        if f.end >= edit_start and f.start <= edit_end:
            return 0
        return edit_start - f.end if f.end < edit_start else f.start - edit_end

    reported: list[Finding] = []
    for k, count in counts.items():
        excess = count - previous[k]
        if excess <= 0:
            continue
        candidates = sorted((f for f in current if key(after, f) == k), key=distance)
        reported.extend(candidates[:excess])
    reported.sort(key=lambda f: f.start)
    return list(dict.fromkeys(_format_all(after, reported, label)))


def _edit_errors(tool_name: str, tool_input: dict, file_path: str, markdown: bool, label: str) -> list[str]:
    edits = tool_input.get("edits") if tool_name == "MultiEdit" else [tool_input]
    edits = [e for e in (edits or []) if isinstance(e, dict)]
    path = Path(file_path)
    try:
        original = path.read_text(encoding="utf-8") if path.is_file() else None
    except OSError:
        original = None
    if original is not None:
        updated = _apply_edits(original, edits)
        if updated is not None:
            return _new_findings(original, updated, markdown, label)
    # 既存ファイルを参照できない場合は new_string 単体で検査する
    errors: list[str] = []
    for edit in edits:
        if isinstance(edit.get("new_string"), str):
            errors.extend(check_text(edit["new_string"], markdown, label))
    return errors


def _json_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _json_strings(v)]
    if isinstance(value, list):
        return [t for v in value for t in _json_strings(v)]
    return []


def _decoded_texts(content: str) -> list[str]:
    """ファイル内容を検査用テキストへ変換する。JSON の場合は文字列値をデコードして返す（\\uXXXX エスケープ対策）。"""
    stripped = content.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            return _json_strings(json.loads(content))
        except ValueError:
            pass
    return [content]


def collect_hook_errors(payload: dict) -> list[str]:
    """Hookペイロードから違反メッセージを列挙する。"""
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = Path(payload.get("cwd") or os.getcwd())
    errors: list[str] = []

    if tool_name in ("Write", "Edit", "MultiEdit"):
        file_path = tool_input.get("file_path", "")
        if not file_path.lower().endswith(TARGET_EXTENSIONS):
            return []
        markdown = _is_markdown_path(file_path)
        label = os.path.basename(file_path)
        if tool_name == "Write":
            if isinstance(tool_input.get("content"), str):
                errors.extend(check_text(tool_input["content"], markdown, label))
        else:
            errors.extend(_edit_errors(tool_name, tool_input, file_path, markdown, label))

    elif tool_name == "Bash":
        # 行継続（バックスラッシュ＋改行）を空白へ正規化し、複数行表記のコマンドも同一に判定する
        command = re.sub(r"\\\r?\n", " ", tool_input.get("command", ""))
        is_commit = bool(COMMIT_CMD_RE.search(command))
        is_gh_text = bool(GH_TEXT_CMD_RE.search(command))
        is_gh_api = bool(GH_API_TEXT_RE.search(command))
        if is_commit or is_gh_text or is_gh_api:
            # メッセージ引数を抽出し、その Markdown 内容を検査する。
            # 抽出できない場合（ヒアドキュメント・標準入力等）はコマンド全体を検査する。
            messages = _message_args(command, is_gh_api)
            # ヒアドキュメント本文（標準入力経由の本文）は引数抽出の成否と独立して検査する
            heredocs = _heredoc_bodies(command)
            for body in heredocs:
                # gh api --input - 等の JSON 本文はエスケープを復元した文字列値も検査する
                messages.extend(_decoded_texts(body) if is_gh_api else [body])
            if not messages or (_reads_stdin(command) and not heredocs):
                messages.append(command)
            for text in messages:
                errors.extend(check_text(text, True, "command"))
        cwd = _shell_effective_dir(command, cwd)
        files: list[Path] = []
        if is_commit or is_gh_text:
            files.extend(_message_files(command, cwd))
        if is_gh_api:
            files.extend(_api_field_files(command, cwd))
        for path in files:
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for text in _decoded_texts(content):
                errors.extend(check_text(text, True, path.name))

    return list(dict.fromkeys(errors))


def run_hook() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    if not isinstance(payload, dict):
        return 0

    errors = collect_hook_errors(payload)
    if not errors:
        return 0

    shown = errors[:MAX_REPORTED]
    rest = len(errors) - len(shown)
    sys.stderr.write(
        "【ja-editorial-guard 日本語校正エラー】\n"
        "品質基準に違反する直訳漢語・和語・冗長表現が検出されました。\n"
        "以下の指摘に従って文章をリライトしてから、再度ツールを実行してください。\n"
        "禁止表現の解説・引用が目的の場合は、該当語をインラインコードで囲んでください。\n\n"
        + "\n".join(shown)
        + (f"\n- ほか {rest} 件" if rest > 0 else "")
        + "\n"
    )
    return 2


def run_cli(paths: list[str]) -> int:
    has_error = False
    for raw in paths:
        path = Path(raw)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"{raw}: 読込失敗 ({exc})", file=sys.stderr)
            has_error = True
            continue
        messages = check_text(text, _is_markdown_path(raw) or not raw.lower().endswith(CODE_EXTENSIONS), path.name)
        for message in messages:
            print(message)
        has_error = has_error or bool(messages)
    return 1 if has_error else 0


def main(argv: list[str]) -> int:
    if os.environ.get(DISABLE_ENV, "").strip().lower() in DISABLE_VALUES:
        return 0
    if argv:
        return run_cli(argv)
    return run_hook()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
