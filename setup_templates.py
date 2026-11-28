#!/usr/bin/env python3
"""自分の申請データZIPから政府側ファイルを取り込むセットアップ補助。

公式アプリで対象手続きを空のまま開き、「申請データを保存」で書き出した
ZIPを指定すると、様式の描画・検証に必要な政府側ファイル
（*.xsl / *check.xml / *tagmapping.xml）だけをテンプレートストア
（templates/<手続きキー>/<フォルダ>/）へ展開する。

kousei.xml（申請者情報が入る）と様式データXML（*_01.xml、入力値）は
取り込まない。前者は設定ファイルから、後者は本ツールが生成する。

使い方:
    python setup_templates.py 自分の書き出し.zip [--store templates]
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from egov_zip.procedures import PROCEDURES, find_procedure_by_folder  # noqa: E402

GOV_SUFFIXES = (".xsl", ".xsd")
GOV_NAME_PATTERNS = ("check.xml", "tagmapping.xml")


def is_government_file(filename: str) -> bool:
    if filename.endswith(GOV_SUFFIXES):
        return True
    return any(filename.endswith(p) for p in GOV_NAME_PATTERNS)


def detect_layout(names: list[str]) -> list[tuple[str, str]]:
    """ZIP内エントリから (フォルダ, ファイル名) の一覧を返す。

    現行形式: {ランダムID}/{フォルダ}/{ファイル}
    旧形式（フラット）: {ファイル} のみ → tagmapping 名からフォルダを推定
    """
    pairs: list[tuple[str, str]] = []
    for n in names:
        if n.endswith("/"):
            continue
        parts = [p for p in n.split("/") if p]
        if len(parts) >= 3:
            pairs.append((parts[1], parts[-1]))
        elif len(parts) == 2:
            # {フォルダ}/{ファイル}（ルートフォルダ無し）
            pairs.append((parts[0], parts[1]))
        elif len(parts) == 1:
            fname = parts[0]
            if fname.endswith("tagmapping.xml"):
                folder = fname[: -len("tagmapping.xml")]
                pairs.append((folder, fname))
            elif fname[0].isdigit():
                # 様式IDから始まるファイルは様式フォルダ所属とみなす
                pairs.append(("", fname))
    return pairs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="申請データZIPから政府側ファイルを取り込む")
    ap.add_argument("zip_path", help="公式アプリで書き出した申請データZIP")
    ap.add_argument("--store", default="templates", help="テンプレートストアの場所")
    ap.add_argument(
        "--procedure",
        default=None,
        help="手続きキーを明示する（自動判定できない場合）",
    )
    args = ap.parse_args(argv)

    with zipfile.ZipFile(args.zip_path) as zf:
        names = zf.namelist()
        pairs = detect_layout(names)

        # 手続きの判定: フォルダIDから逆引き
        proc = None
        if args.procedure:
            proc = PROCEDURES[args.procedure]
        else:
            for folder, _ in pairs:
                proc = find_procedure_by_folder(folder)
                if proc:
                    break
        if proc is None:
            print(
                "手続きを自動判定できませんでした。--procedure でキーを指定してください。",
                file=sys.stderr,
            )
            print("登録済み: " + ", ".join(sorted(PROCEDURES)), file=sys.stderr)
            return 1

        known_folders = set(proc.folders)
        extracted: list[str] = []
        skipped: list[str] = []
        for folder, fname in pairs:
            if folder and known_folders and folder not in known_folders:
                skipped.append(f"{folder}/{fname}")
                continue
            if not is_government_file(fname):
                skipped.append(f"{folder}/{fname}")
                continue
            target_folder = folder or proc.main_part.folder
            dest = os.path.join(args.store, proc.key, target_folder, fname)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            # ZIP内の実パスを再構成して読み出す
            src = next(
                n for n in names if n.endswith("/" + fname) or n == fname
            )
            with open(dest, "wb") as f:
                f.write(zf.read(src))
            extracted.append(f"{target_folder}/{fname}")

    manifest = {
        "procedure": proc.key,
        "source_zip": os.path.basename(args.zip_path),
        "imported_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "files": sorted(extracted),
        "skipped": sorted(skipped),
    }
    manifest_path = os.path.join(args.store, proc.key, "manifest.json")
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"手続き: {proc.name} ({proc.key})")
    print(f"取り込み: {len(extracted)} 件")
    for e in sorted(extracted):
        print(f"  + {e}")
    if skipped:
        print(f"対象外（kousei/様式データ等）: {len(skipped)} 件")
    print(f"マニフェスト: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
