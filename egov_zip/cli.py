"""コマンドライン入口: python -m egov_zip {list,generate,validate}"""

from __future__ import annotations

import argparse
import datetime
import os
import sys

from .config import load_config
from .generate import (
    TemplateStoreError,
    default_output_name,
    default_output_name_multi,
    generate_application,
    generate_zip,
)
from .privacy import MY_NUMBER_WARNING, load_with_vault, merge_files, split_file, strip_my_numbers
from .procedures import PROCEDURES
from .validate import validate_zip


def _cmd_list(_args) -> int:
    for p in PROCEDURES.values():
        status = "生成対応" if p.implemented else "未実装"
        ids = "ID確認済み" if p.ids_verified else "ID未確認"
        print(f"{p.key:16s} {p.name} [{status} / {ids}]")
        if p.notes:
            print(f"{'':16s} 備考: {p.notes}")
    return 0


def _attachments_from_args(args) -> list[dict]:
    files = getattr(args, "attach", None) or []
    names = getattr(args, "attach_name", None) or []
    if len(files) != len(names):
        raise SystemExit(
            "--attach と --attach-name は同数をペアで指定してください"
            f"（--attach {len(files)} 件 / --attach-name {len(names)} 件）"
        )
    return [{"path": f, "name": n} for f, n in zip(files, names)]


def _cmd_generate(args) -> int:
    cfg = load_config(args.config)
    attachments = _attachments_from_args(args)
    # プライバシーモード: マスク済みファイル + ローカルボールトを
    # 生成直前にこのマシン上でのみマージする（docs/privacy.md 参照）
    employees = load_with_vault(args.employees, getattr(args, "vault", None))
    # マイナンバーはデフォルトOFF: --include-my-number の明示時のみ流す
    if not getattr(args, "include_my_number", False):
        employees, stripped = strip_my_numbers(employees)
        if stripped:
            print(
                f"マイナンバー（{', '.join(stripped)}）はデフォルトOFFのため"
                "生成ZIPに入れません。公式アプリへ読み込んだ後に申請画面で"
                "入力してください。含める場合は --include-my-number を"
                "指定してください（利用者の責任で法令適合を確認すること）。"
            )
    else:
        print(f"警告: マイナンバーを含めて生成します。{MY_NUMBER_WARNING}")
    if not employees:
        print("従業員データが空です", file=sys.stderr)
        return 1
    filing = (
        datetime.date.fromisoformat(args.filing_date) if args.filing_date else None
    )
    proc = PROCEDURES[args.procedure]
    if proc.multi_person:
        # 連記式・CSV方式: 全員分を1つのZIPにまとめる
        if args.out and args.out.endswith(".zip"):
            out_path = args.out
        else:
            out_dir = args.out or "output"
            out_path = os.path.join(out_dir, default_output_name_multi(proc, filing))
        csv_options = {}
        if getattr(args, "fd_serial", None):
            csv_options["fd_serial"] = args.fd_serial
        if getattr(args, "media_serial", None):
            csv_options["media_serial"] = args.media_serial
        if getattr(args, "xml_return", None):
            csv_options["xml_return"] = args.xml_return
        if getattr(args, "csv_variant", None):
            csv_options["csv_variant"] = args.csv_variant
        try:
            result = generate_application(
                args.procedure,
                employees,
                cfg,
                out_path,
                templates_dir=args.templates,
                filing_date=filing,
                attachments=attachments,
                csv_options=csv_options or None,
            )
        except (NotImplementedError, TemplateStoreError, ValueError, FileNotFoundError) as e:
            print(str(e), file=sys.stderr)
            return 1
        print(f"生成しました: {result['zip_path']}")
        for csv_path in result["csv_paths"]:
            print(f"生成しました: {csv_path}（ZIPには含まれません。アプリで添付してください）")
        return 0
    outputs = []
    for emp in employees:
        if args.out and len(employees) == 1 and args.out.endswith(".zip"):
            out_path = args.out
        else:
            out_dir = args.out or "output"
            out_path = os.path.join(out_dir, default_output_name(proc, emp, filing))
        try:
            outputs.append(
                generate_zip(
                    args.procedure,
                    emp,
                    cfg,
                    out_path,
                    templates_dir=args.templates,
                    filing_date=filing,
                    attachments=attachments,
                )
            )
        except (NotImplementedError, TemplateStoreError, ValueError, FileNotFoundError) as e:
            print(str(e), file=sys.stderr)
            return 1
    for o in outputs:
        print(f"生成しました: {o}")
    return 0


def _cmd_privacy_split(args) -> int:
    n, _ = split_file(args.input, args.masked_out, args.vault_out)
    print(f"分割しました（{n} 件）")
    print(f"  マスク済み（AI共有用）: {args.masked_out}")
    print(f"  ボールト（ローカル専用・共有禁止）: {args.vault_out}")
    return 0


def _cmd_privacy_merge(args) -> int:
    n = merge_files(args.masked, args.vault, args.out)
    print(f"マージしました（{n} 件）: {args.out}")
    print("マージ済みファイルには個人情報が含まれます。共有しないでください。")
    return 0


def _cmd_validate(args) -> int:
    rep = validate_zip(args.zip_path)
    print(rep)
    return 0 if rep.ok else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="egov-zip",
        description="e-Gov 申請データZIPの生成・検証",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="対応手続きの一覧").set_defaults(func=_cmd_list)

    g = sub.add_parser("generate", help="申請データZIPを生成")
    g.add_argument("--procedure", required=True, help="手続きキー（list で確認）")
    g.add_argument("--employees", required=True, help="従業員データ (CSV/JSON)")
    g.add_argument("--config", required=True, help="設定ファイル (YAML)")
    g.add_argument("--templates", default="templates", help="テンプレートストアの場所")
    g.add_argument("--out", default=None, help="出力先（1名ならZIPパス、複数ならフォルダ）")
    g.add_argument("--filing-date", default=None, help="届出年月日 (YYYY-MM-DD)")
    g.add_argument(
        "--include-my-number",
        action="store_true",
        help="マイナンバー（個人番号）も生成ZIPに含める（デフォルトは含めない）。"
        "特定個人情報のため、利用者の責任で法令上扱ってよい経路か確認すること"
        "（docs/privacy.md 参照）",
    )
    g.add_argument(
        "--vault",
        default=None,
        help="プライバシーモード用ボールトファイル。--employees にマスク済み"
        "ファイルを指定したとき、生成直前にローカルでマージする",
    )
    g.add_argument(
        "--attach",
        action="append",
        default=[],
        metavar="FILE",
        help="添付書類のファイル（複数指定可）。--attach-name と同数をペアで指定",
    )
    g.add_argument(
        "--attach-name",
        action="append",
        default=[],
        metavar="NAME",
        help="添付書類の書類名（例: 賃金台帳）。--attach と同数をペアで指定",
    )
    g.add_argument(
        "--fd-serial",
        default=None,
        help="雇用保険CSVのＦＤ通番（利用者が連番管理する。省略時 001）",
    )
    g.add_argument(
        "--media-serial",
        default=None,
        help="年金CSVの媒体通番（利用者が連番管理する。省略時 001）",
    )
    g.add_argument(
        "--xml-return",
        default=None,
        choices=["有", "無"],
        help="雇用保険CSVのXML返戻希望の有無（省略時 無）",
    )
    g.add_argument(
        "--csv-variant",
        default=None,
        choices=["soshitsu_ari", "soshitsu_nashi"],
        help="喪失（連記式）のCSVバリアント（省略時は従業員の separation_ticket から判定）",
    )
    g.set_defaults(func=_cmd_generate)

    pv = sub.add_parser("privacy", help="プライバシーモード（分割/マージ）")
    pv_sub = pv.add_subparsers(dest="privacy_command", required=True)
    ps = pv_sub.add_parser(
        "split", help="従業員データをマスク済み（AI共有用）とボールト（ローカル専用）に分割"
    )
    ps.add_argument("--input", required=True, help="元の従業員データ (CSV/JSON)")
    ps.add_argument("--masked-out", required=True, help="マスク済みファイルの出力先")
    ps.add_argument("--vault-out", required=True, help="ボールトファイルの出力先")
    ps.set_defaults(func=_cmd_privacy_split)
    pm = pv_sub.add_parser("merge", help="マスク済みとボールトをローカルでマージ")
    pm.add_argument("--masked", required=True, help="マスク済みファイル")
    pm.add_argument("--vault", required=True, help="ボールトファイル")
    pm.add_argument("--out", required=True, help="マージ結果の出力先")
    pm.set_defaults(func=_cmd_privacy_merge)

    v = sub.add_parser("validate", help="申請データZIPを検証")
    v.add_argument("zip_path")
    v.set_defaults(func=_cmd_validate)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
