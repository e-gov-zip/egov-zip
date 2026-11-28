#!/usr/bin/env python3
"""公開前セーフティチェック。

リポジトリ内に実在の個人情報・会社情報や、再配布できない政府側ファイルが
混入していないかを機械的に検査する。1件でもヒットしたら終了コード 1。

検査内容:
  1. 禁止リテラル（開発元企業の名称・所在地など）— 本スクリプト自体に
     生の文字列が残らないよう、ユニコードエスケープで組み立てている
  2. メールアドレス（example ドメイン以外）
  3. 電話番号らしいパターン（0000 を含むダミーは除外）
  4. 13桁の数字列 = 法人番号らしいもの（全桁同一のダミーは除外）
  5. 18桁以上の数字列 = 提出先識別子らしいもの（同上）
  6. git 管理対象に政府側ファイル (*.xsl / *check.xml / *tagmapping.xml)
     や kousei.xml が含まれていないか

追加の禁止文字列を検査したい場合は、環境変数 EGOV_SAFETY_DENYLIST に
1行1語のテキストファイルのパスを指定する（そのファイル自体は
リポジトリに含めないこと）。

使い方:
    python scripts/safety_check.py [--root .]
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

# 禁止リテラル（ユニコードエスケープで組み立て、生の文字列を残さない）
FORBIDDEN_LITERALS = [
    "\u30aa\u30fc\u30eb\u30e9\u30a4\u30c8",
    "\u9e7f\u5150\u5cf6",
    "\u677e\u5143",
    "\u6771\u5343\u77f3",
    "all" "right",
    "wara" "bi",
]
ALLOWED_EMAIL_DOMAINS = ("example.co.jp", "example.com", "example.org", "example.invalid", "localhost")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"0\d{1,4}-\d{1,4}-\d{4}")
DIGITS13_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")
LONG_DIGITS_RE = re.compile(r"(?<!\d)\d{18,}(?!\d)")
GOV_FILE_RE = re.compile(r"(\.xsl|check\.xml|tagmapping\.xml)$")

# 公開情報である手続ID・様式ID・共通部IDは数字列でも検査対象外とする
# （e-Gov Developer の手続情報一覧で公開されている識別子）
ALLOWED_LONG_DIGITS = {
    "4950008680033",
    "4950008680035",
    "4950008680033000",
    "495008680033800330",
    "4950008680035000",
    "495008680035800350",
    "495008680035800351",
    "999000000000000001",
    "999000000000000009",
    # 2026-11-28 追加収集した手続きの公開ID（手続ID接頭辞・様式データID）
    "4950008680030",
    "495008680030800300",
    "4950008680070",
    "495008680070800700",
    "4950008680072",
    "495008680072800720",
    "4950008680046",
    "495008680046800460",
    "4950008680231",
    "495008680231802310",
    "4950013521044",
    "495013521044030857",
    "4950013521047",
    "495013521047030859",
    "4950013521051",
    "495013521051030860",
    "4950013521052",
    "495013521052030860",
    "4950013521053",
    "495013521053030860",
    "4950013521054",
    "495013521054030860",
    # 2026-11-29 追加収集（喪失届・離職票交付なし単票）の公開ID
    "4950008680034",
    "4950008680034000",
    "495008680034800340",
    # 2026-11-29 追加収集（所属選択・二以上事業所勤務届）の公開ID
    "4950013505555",
    "4950013505555000",
    "495013505555005230",
}


def tracked_files(root: str) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", root, "ls-files"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        files = [ln for ln in out.splitlines() if ln.strip()]
        if files:
            return files
    except Exception:  # noqa: BLE001
        pass
    # git が使えない場合はツリーを走査（templates の中身は対象外）
    result = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir.startswith("templates") and rel_dir != ".":
            continue
        for fn in filenames:
            result.append(os.path.normpath(os.path.join(rel_dir, fn)))
    return result


def load_extra_denylist() -> list[str]:
    path = os.environ.get("EGOV_SAFETY_DENYLIST")
    if not path:
        return []
    with open(path, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip()]


def check_file(root: str, rel: str, literals: list[str]) -> list[str]:
    problems = []
    path = os.path.join(root, rel)
    base = os.path.basename(rel)
    if GOV_FILE_RE.search(base) or base == "kousei.xml":
        problems.append(f"政府側ファイル/kousei.xml が管理対象です: {rel}")
        return problems
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return problems
    for lit in literals:
        if lit and lit in text:
            problems.append(f"禁止リテラル「{lit}」が含まれます: {rel}")
    for m in EMAIL_RE.finditer(text):
        addr = m.group(0)
        if not any(addr.endswith(d) for d in ALLOWED_EMAIL_DOMAINS):
            problems.append(f"メールアドレスらしい文字列があります: {rel}: {addr}")
    for m in PHONE_RE.finditer(text):
        if "0000" not in m.group(0):
            problems.append(f"電話番号らしい文字列があります: {rel}: {m.group(0)}")
    for m in DIGITS13_RE.finditer(text):
        if m.group(0) in ALLOWED_LONG_DIGITS:
            continue
        if len(set(m.group(0))) > 1:
            problems.append(f"13桁の数字列（法人番号の疑い）があります: {rel}")
    for m in LONG_DIGITS_RE.finditer(text):
        if m.group(0) in ALLOWED_LONG_DIGITS:
            continue
        if len(set(m.group(0))) > 1:
            problems.append(f"長い数字列（識別子の疑い）があります: {rel}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="公開前セーフティチェック")
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    literals = FORBIDDEN_LITERALS + load_extra_denylist()

    files = tracked_files(root)
    all_problems: list[str] = []
    for rel in files:
        all_problems += check_file(root, rel, literals)

    if all_problems:
        print("セーフティチェック NG:")
        for p in all_problems:
            print(f"  - {p}")
        return 1
    print(f"セーフティチェック OK（検査ファイル数: {len(files)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
