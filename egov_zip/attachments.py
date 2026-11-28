"""添付書類（賃金台帳・退職願など）の申請データZIPへの同梱。

公式アプリでの実機検証で確定した同梱形式（2026-11-29）:

- 添付ファイル本体は、本体 kousei.xml と同じフォルダ
  （構成部フォルダ。単一様式ではその様式フォルダ）に、
  元のファイル名のまま置く。
- 本体 kousei.xml の <構成情報> 内、</提出先情報> の直後に
  添付1件ごとの <添付書類属性情報> ブロックを置く。

この形式でない同梱（例: 添付パート T01 フォルダ側への配置）は
アプリの「作成済みの申請書を読込」では復元されない（実機確認済み）。
"""

from __future__ import annotations

import os

# 公式アプリの添付ダイアログが受け付ける拡張子（実機確認）
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "jpg", "jtd", "xls", "xlsx"}

# 添付種別の既定値（添付書類として提出するファイル）
DEFAULT_KIND = "添付"


def normalize_attachments(attachments: list[dict] | None) -> list[dict]:
    """添付指定を検証し、生成用の中間形式に揃える。

    各要素: {
        "name": 書類名（例: 賃金台帳）,
        "path": 添付ファイルのローカルパス（data とどちらか）,
        "data": 添付ファイルのバイト列（path とどちらか）,
        "file_name": ZIP内ファイル名（省略時は path のベース名）,
        "submit": 提出チェック（省略時 True）,
        "kind": 添付種別（省略時 "添付"）,
    }
    戻り値は data を必ず含む。
    """
    if not attachments:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for i, att in enumerate(attachments):
        if not isinstance(att, dict):
            raise ValueError(f"attachments[{i}] は dict で指定してください")
        name = str(att.get("name") or "").strip()
        if not name:
            raise ValueError(f"attachments[{i}] に書類名 (name) がありません")
        data = att.get("data")
        path = att.get("path")
        file_name = att.get("file_name")
        if data is None:
            if not path:
                raise ValueError(
                    f"attachments[{i}] にファイルの path か data が必要です"
                )
            with open(path, "rb") as f:
                data = f.read()
            if not file_name:
                file_name = os.path.basename(path)
        if not file_name:
            raise ValueError(
                f"attachments[{i}] に file_name が必要です（data 指定時）"
            )
        file_name = str(file_name)
        if "/" in file_name or "\\" in file_name:
            raise ValueError(
                f"添付ファイル名にパス区切りは使えません: {file_name}"
            )
        ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(
                f"添付ファイルの拡張子 .{ext} は公式アプリが受け付けません"
                f"（対応: {', '.join(sorted(ALLOWED_EXTENSIONS))}）: {file_name}"
            )
        if file_name in seen:
            raise ValueError(f"添付ファイル名が重複しています: {file_name}")
        seen.add(file_name)
        out.append(
            {
                "name": name,
                "file_name": file_name,
                "data": bytes(data),
                "submit": bool(att.get("submit", True)),
                "kind": str(att.get("kind") or DEFAULT_KIND),
            }
        )
    return out


def manifest_entries(attachments: list[dict]) -> list[dict]:
    """kousei.xml のマニフェスト用に、ファイル本体を除いたビューを返す。"""
    return [
        {
            "name": a["name"],
            "file_name": a["file_name"],
            "submit": a["submit"],
            "kind": a["kind"],
        }
        for a in attachments
    ]
