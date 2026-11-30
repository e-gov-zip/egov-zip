#!/usr/bin/env python3
"""egov-zip MCP サーバー（stdio / 依存ライブラリなし）。

MCP (Model Context Protocol) の JSON-RPC over stdio を最小実装し、
AIエージェントから egov_zip の機能をツールとして呼べるようにする。
公式 `mcp` SDK は使わず標準ライブラリだけで動くため、どの環境でも
そのまま起動できる。

起動:
    python egov_zip_mcp.py [--templates templates]

公開ツール:
    list_procedures       対応手続きの一覧（実装状況つき）
    get_procedure_recipe  手続きごとの必要項目（レシピ）
    generate_zip          申請データZIPの生成
    validate_zip          申請データZIPの検証
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from egov_zip.config import load_config  # noqa: E402
from egov_zip.employees import normalize_employee  # noqa: E402
from egov_zip.generate import generate_application as _generate_app  # noqa: E402
from egov_zip.procedures import PROCEDURES, get_procedure  # noqa: E402
from egov_zip.recipes import all_recipes, get_recipe  # noqa: E402
from egov_zip.validate import validate_zip as _validate  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "egov-zip", "version": "0.1.0"}

TOOLS = [
    {
        "name": "list_procedures",
        "description": "生成・検証に対応する手続きの一覧を返す（実装状況つき）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_procedure_recipe",
        "description": (
            "レシピ（設計思想 docs/design-philosophy.md）: 手続きごとに"
            "generate_zip へ渡すべき項目の定義を返す。項目ごとにキー・"
            "日本語ラベル・定義・型・必須かどうか・値の形式・取得のヒント"
            "（給与台帳/労働者名簿等のどの欄に相当するか）を含む。"
            "実データは返さない/保持しない。procedure を省略すると"
            "実装済み手続きすべてのレシピを返す。まずこれで必要項目を"
            "確認し、元システムから材料を集めてから generate_zip を呼ぶこと。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "procedure": {
                    "type": "string",
                    "description": "手続きキー（list_procedures で確認。例: shutoku）。省略時は実装済み全手続き",
                }
            },
        },
    },
    {
        "name": "generate_zip",
        "description": (
            "従業員データ（JSON配列）と会社設定ファイルから、e-Gov公式アプリの"
            "「作成済みの申請書を読込」で読み込める申請データZIPを生成する。"
            "単票形式の手続きは従業員1件、連記式・CSV方式の手続き"
            "（multi_person）は複数件まとめて指定する。CSV方式の手続きでは"
            "個人別CSVがZIPと並べて出力され、パスが csv_paths に返る"
            "（CSVはZIPには入らない。アプリで電子添付書類として添付する）。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "procedure": {
                    "type": "string",
                    "description": "手続きキー（list_procedures で確認。例: shutoku）",
                },
                "employees": {
                    "type": "array",
                    "description": "従業員オブジェクトの配列。単票形式は1件、連記式・CSV方式は複数件可。キーは英語キー（name, name_kana, sex, birth_date, hire_date, ...）または日本語見出し",
                    "items": {"type": "object"},
                },
                "include_my_number": {
                    "type": "boolean",
                    "description": (
                        "マイナンバー（個人番号）の取扱いモード。デフォルト false: "
                        "従業員データに個人番号が含まれていても生成前に取り除き、"
                        "生成ZIPには入れない（公式アプリへ読み込んだ後に申請画面で"
                        "入力する想定）。true にすると利用者の責任で個人番号も"
                        "生成ZIPに含める。特定個人情報のため、法令上扱ってよい"
                        "経路かどうかを利用者自身が確認すること"
                        "（docs/privacy.md「マイナンバーの扱い」参照）"
                    ),
                },
                "csv_options": {
                    "type": "object",
                    "description": (
                        "個人別CSVの任意指定。fd_serial / media_serial（通番、"
                        "利用者が連番管理する。省略時 001）、xml_return"
                        "（有/無、雇用保険のみ）、csv_variant（喪失連記式の"
                        "交付あり/なし切替: soshitsu_ari / soshitsu_nashi）"
                    ),
                },
                "company_config_path": {
                    "type": "string",
                    "description": "会社設定ファイル (YAML) のパス",
                },
                "output_path": {
                    "type": "string",
                    "description": "出力ZIPのパス",
                },
                "templates_dir": {
                    "type": "string",
                    "description": "テンプレートストアの場所（省略時 templates）",
                },
                "filing_date": {
                    "type": "string",
                    "description": "届出年月日 YYYY-MM-DD（省略時は今日）",
                },
                "attachments": {
                    "type": "array",
                    "description": (
                        "添付書類（賃金台帳・退職願など）。file_path はこのマシン上の"
                        "ファイルパス、name は書類名（例: 賃金台帳）。"
                        "本体 kousei.xml と同じフォルダに同梱され、公式アプリの"
                        "読込で添付書類として復元される。対応拡張子: pdf/doc/docx/jpg/jtd/xls/xlsx"
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "file_path": {"type": "string"},
                            "name": {"type": "string"},
                            "submit": {
                                "type": "boolean",
                                "description": "提出チェック（省略時 true）",
                            },
                        },
                        "required": ["file_path", "name"],
                    },
                },
            },
            "required": ["procedure", "employees", "company_config_path", "output_path"],
        },
    },
    {
        "name": "mask_employees",
        "description": (
            "プライバシーモード用: 従業員データを、AI共有用のマスク済みデータ"
            "（従業員ID + 非個人属性のみ）と、ローカル専用のボールト"
            "（従業員ID -> 氏名・生年月日・個人番号などの個人情報）に分割する。"
            "ボールトは利用者のローカル環境から外へ出してはいけない。"
            "個人情報フィールドの定義は egov_zip.privacy.PERSONAL_FIELDS を参照。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "employees": {
                    "type": "array",
                    "description": "従業員オブジェクトの配列",
                    "items": {"type": "object"},
                }
            },
            "required": ["employees"],
        },
    },
    {
        "name": "merge_employees",
        "description": (
            "プライバシーモード用: マスク済みデータとボールトを従業員IDで"
            "マージし、完全な従業員データに戻す。生成直前にローカルでのみ使うこと。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "masked": {"type": "array", "items": {"type": "object"}},
                "vault": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["masked", "vault"],
        },
    },
    {
        "name": "validate_zip",
        "description": "申請データZIPの構造・必須ファイル・kousei.xml を検証し、問題点の一覧を返す。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "zip_path": {"type": "string", "description": "検証するZIPのパス"}
            },
            "required": ["zip_path"],
        },
    },
]


def tool_list_procedures(_args: dict) -> str:
    rows = []
    for p in PROCEDURES.values():
        rows.append(
            {
                "key": p.key,
                "name": p.name,
                "implemented": p.implemented,
                "ids_verified": p.ids_verified,
                "multi_person": p.multi_person,
                "has_csv": p.csv_builder is not None,
                "folders": p.folders,
                "notes": p.notes,
            }
        )
    return json.dumps(rows, ensure_ascii=False, indent=2)


def tool_get_procedure_recipe(args: dict) -> str:
    key = (args or {}).get("procedure")
    data = get_recipe(key) if key else all_recipes()
    return json.dumps(data, ensure_ascii=False, indent=2)


def tool_generate_zip(args: dict) -> str:
    proc = get_procedure(args["procedure"])
    raw = args.get("employees") or []
    employees = [normalize_employee(e) for e in raw]
    # マイナンバーはデフォルトOFF: 明示オプトイン時のみ生成に流す
    from egov_zip.privacy import MY_NUMBER_WARNING, strip_my_numbers

    include_my_number = bool(args.get("include_my_number", False))
    stripped_my_number_fields: list[str] = []
    if not include_my_number:
        employees, stripped_my_number_fields = strip_my_numbers(employees)
    if not employees:
        raise ValueError("employees が空です")
    if proc.multi_person:
        builder_arg: dict | list[dict] = employees
    else:
        if len(employees) != 1:
            raise ValueError(
                "employees は1件だけ指定してください（単票形式のため）"
            )
        builder_arg = employees[0]
    cfg = load_config(args["company_config_path"])
    filing = (
        datetime.date.fromisoformat(args["filing_date"])
        if args.get("filing_date")
        else None
    )
    attachments = [
        {
            "path": a["file_path"],
            "name": a["name"],
            "submit": a.get("submit", True),
        }
        for a in (args.get("attachments") or [])
    ]
    result = _generate_app(
        args["procedure"],
        builder_arg,
        cfg,
        args["output_path"],
        templates_dir=args.get("templates_dir", "templates"),
        filing_date=filing,
        attachments=attachments,
        csv_options=args.get("csv_options") or None,
    )
    out = result["zip_path"]
    rep = _validate(out)
    return json.dumps(
        {
            "output_path": out,
            "csv_paths": result["csv_paths"],
            "validation_ok": rep.ok,
            "validation": str(rep),
            "include_my_number": include_my_number,
            "my_number_stripped_fields": stripped_my_number_fields,
            "my_number_note": (
                MY_NUMBER_WARNING
                if include_my_number or stripped_my_number_fields
                else "マイナンバーはデフォルトOFFです（含まれていれば生成前に取り除きます）"
            ),
        },
        ensure_ascii=False,
        indent=2,
    )


def tool_mask_employees(args: dict) -> str:
    from egov_zip.privacy import assert_no_personal_data, split_employees

    masked, vault = split_employees(args.get("employees") or [])
    assert_no_personal_data(masked)
    return json.dumps(
        {"masked": masked, "vault": vault},
        ensure_ascii=False,
        indent=2,
    )


def tool_merge_employees(args: dict) -> str:
    from egov_zip.privacy import merge_employees

    merged = merge_employees(args.get("masked") or [], args.get("vault") or [])
    return json.dumps(merged, ensure_ascii=False, indent=2)


def tool_validate_zip(args: dict) -> str:
    rep = _validate(args["zip_path"])
    return json.dumps(
        {
            "ok": rep.ok,
            "procedure": rep.procedure.key if rep.procedure else None,
            "errors": rep.errors,
            "warnings": rep.warnings,
        },
        ensure_ascii=False,
        indent=2,
    )


TOOL_FUNCS = {
    "list_procedures": tool_list_procedures,
    "get_procedure_recipe": tool_get_procedure_recipe,
    "generate_zip": tool_generate_zip,
    "validate_zip": tool_validate_zip,
    "mask_employees": tool_mask_employees,
    "merge_employees": tool_merge_employees,
}


def handle(msg: dict) -> dict | None:
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name", "")
        fn = TOOL_FUNCS.get(name)
        if fn is None:
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": f"未知のツールです: {name}"}],
                    "isError": True,
                },
            }
        try:
            text = fn(params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": text}]},
            }
        except Exception as e:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}],
                    "isError": True,
                },
            }
    if mid is None:
        return None  # notification
    return {
        "jsonrpc": "2.0",
        "id": mid,
        "error": {"code": -32601, "message": f"未対応のメソッドです: {method}"},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="egov-zip MCP サーバー (stdio)")
    ap.add_argument("--templates", default="templates")
    args = ap.parse_args()
    # --templates は既定値として環境変数経由で参照する（将来拡張用）
    os.environ.setdefault("EGOV_ZIP_TEMPLATES", args.templates)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
