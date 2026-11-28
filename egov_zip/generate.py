"""申請データZIP生成のオーケストレーション。"""

from __future__ import annotations

import datetime
import os

from . import forms
from .kousei import build_kousei_xml
from .procedures import Procedure, get_procedure
from .zipwriter import make_random_id, write_zip

DEFAULT_TEMPLATES_DIR = "templates"


class TemplateStoreError(FileNotFoundError):
    """テンプレートストア（政府側ファイル）が不足している。"""


def template_path(templates_dir: str, proc: Procedure, folder: str, filename: str) -> str:
    return os.path.join(templates_dir, proc.key, folder, filename)


def missing_template_files(proc: Procedure, templates_dir: str) -> list[str]:
    missing = []
    for part in proc.parts:
        for fname in part.government_files():
            if not os.path.isfile(template_path(templates_dir, proc, part.folder, fname)):
                missing.append(f"{part.folder}/{fname}")
    return missing


def generate_zip(
    procedure_key: str,
    employee: dict,
    cfg: dict,
    out_path: str,
    templates_dir: str = DEFAULT_TEMPLATES_DIR,
    filing_date: datetime.date | None = None,
    random_id: str | None = None,
) -> str:
    """1名分の申請データZIPを生成して out_path に書く。

    Raises:
        NotImplementedError: 手続きの生成が未実装の場合
        TemplateStoreError: 政府側ファイルがテンプレートストアに無い場合
    """
    proc = get_procedure(procedure_key)
    if not proc.implemented or not proc.builder:
        raise NotImplementedError(
            f"手続き「{proc.name}」({proc.key}) のZIP生成はまだ実装されていません。"
            f"レジストリとフォルダ構成は登録済みです。備考: {proc.notes}"
        )
    missing = missing_template_files(proc, templates_dir)
    if missing:
        raise TemplateStoreError(
            "テンプレートストアに政府側ファイルが不足しています:\n  "
            + "\n  ".join(missing)
            + "\n公式アプリでこの手続きを空のまま開き「申請データを保存」で"
            "書き出したZIPを、setup_templates.py で取り込んでください。"
        )

    builder = getattr(forms, proc.builder)
    form_xml = builder(employee, cfg, filing_date=filing_date)
    kousei_xml = build_kousei_xml(proc, cfg)

    root = random_id or make_random_id()
    part = proc.main_part
    base = f"{root}/{part.folder}"
    entries: list[tuple[str, bytes]] = [(f"{root}/", b""), (f"{base}/", b"")]

    def gov(fname: str) -> bytes:
        with open(template_path(templates_dir, proc, part.folder, fname), "rb") as f:
            return f.read()

    # 公式アプリの書き出し順に合わせる
    entries.append((f"{base}/{part.tagmapping_filename}", gov(part.tagmapping_filename)))
    entries.append((f"{base}/{part.data_xsl_filename}", gov(part.data_xsl_filename)))  # type: ignore[arg-type]
    entries.append((f"{base}/{part.data_check_filename}", gov(part.data_check_filename)))  # type: ignore[arg-type]
    entries.append((f"{base}/{part.data_filename}", form_xml.encode("utf-8")))  # type: ignore[arg-type]
    entries.append((f"{base}/{part.common_xsl_filename}", gov(part.common_xsl_filename)))
    entries.append((f"{base}/{part.common_check_filename}", gov(part.common_check_filename)))
    entries.append((f"{base}/kousei.xml", kousei_xml.encode("utf-8")))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    return write_zip(entries, out_path)


def default_output_name(proc: Procedure, employee: dict, when: datetime.date | None = None) -> str:
    when = when or datetime.date.today()
    name = (employee.get("name") or "unknown").replace("　", "").replace(" ", "")
    return f"{proc.key}_{name}_{when.strftime('%Y%m%d')}.zip"
