"""申請データZIP生成のオーケストレーション。"""

from __future__ import annotations

import datetime
import importlib
import os

from . import forms
from .attachments import manifest_entries, normalize_attachments
from .kousei import build_kousei_xml, build_part_kousei_xml, part_kousei_filename
from .procedures import FormPart, Procedure, get_procedure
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


def resolve_builder(name: str):
    """ビルダー名を関数に解決する。

    "forms_x.build_..." 形式なら egov_zip.forms_x モジュールから、
    プレーンな名前なら egov_zip.forms モジュールから探す。
    未実装モジュールは NotImplementedError に変換する。
    """
    try:
        if "." in name:
            mod_name, func_name = name.rsplit(".", 1)
            mod = importlib.import_module(f".{mod_name}", __package__)
            return getattr(mod, func_name)
        return getattr(forms, name)
    except (ImportError, AttributeError) as e:
        raise NotImplementedError(
            f"様式XMLビルダー「{name}」はまだ実装されていません（{e}）"
        ) from e


def _part_builder(proc: Procedure, part: FormPart) -> str | None:
    if part.builder:
        return part.builder
    if part.role == "main":
        return proc.builder
    return None


def generate_zip(
    procedure_key: str,
    employee: dict | list[dict],
    cfg: dict,
    out_path: str,
    templates_dir: str = DEFAULT_TEMPLATES_DIR,
    filing_date: datetime.date | None = None,
    random_id: str | None = None,
    attachments: list[dict] | None = None,
) -> str:
    """申請データZIPを生成して out_path に書く。

    単独手続き（multi_person=False）では employee は1名分の dict。
    連記式・CSV方式（multi_person=True）では list[dict]（1件でも可）で、
    ビルダーはリストを受け取る。
    attachments は添付書類のリスト（attachments.normalize_attachments の
    入力形式）。本体 kousei.xml と同じフォルダに同梱され、アプリの
    読込で添付書類として復元される。

    Raises:
        NotImplementedError: 手続きの生成が未実装の場合
        TemplateStoreError: 政府側ファイルがテンプレートストアに無い場合
    """
    proc = get_procedure(procedure_key)
    if not proc.implemented:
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

    if proc.multi_person:
        employees: list[dict] = (
            employee if isinstance(employee, list) else [employee]
        )
        builder_arg: dict | list[dict] = employees
    else:
        if isinstance(employee, list):
            if len(employee) != 1:
                raise ValueError(
                    f"手続き {proc.key} は1名分の手続きです。従業員リストは1件にしてください"
                )
            employee = employee[0]
        employees = [employee]
        builder_arg = employee

    # --- 様式XMLの生成（data_id を持つパートごと） ---
    form_xmls: dict[str, str] = {}
    for part in proc.parts:
        if not part.data_id:
            continue
        bname = _part_builder(proc, part)
        if not bname:
            raise NotImplementedError(
                f"手続き {proc.key} のフォルダ {part.folder} にビルダーが登録されていません"
            )
        builder = resolve_builder(bname)
        form_xmls[part.folder] = builder(builder_arg, cfg, filing_date=filing_date)

    # --- 追加ファイル（CSV等）の生成 ---
    extras: dict[str, list[tuple[str, bytes]]] = {}
    if proc.extra_builder:
        extra_fn = resolve_builder(proc.extra_builder)
        for folder, fname, data in extra_fn(employees, cfg):
            extras.setdefault(folder, []).append((fname, data))

    atts = normalize_attachments(attachments)
    kousei_xml = build_kousei_xml(proc, cfg, manifest_entries(atts))
    now = datetime.datetime.now()

    root = random_id or make_random_id()
    entries: list[tuple[str, bytes]] = [(f"{root}/", b"")]

    def gov(part: FormPart, fname: str) -> bytes:
        with open(template_path(templates_dir, proc, part.folder, fname), "rb") as f:
            return f.read()

    for idx, part in enumerate(proc.parts):
        base = f"{root}/{part.folder}"
        entries.append((f"{base}/", b""))
        entries.append((f"{base}/{part.tagmapping_filename}", gov(part, part.tagmapping_filename)))
        if part.data_id:
            entries.append((f"{base}/{part.data_xsl_filename}", gov(part, part.data_xsl_filename)))  # type: ignore[arg-type]
            entries.append((f"{base}/{part.data_check_filename}", gov(part, part.data_check_filename)))  # type: ignore[arg-type]
            entries.append((f"{base}/{part.data_filename}", form_xmls[part.folder].encode("utf-8")))  # type: ignore[arg-type]
            if part.has_schema:
                entries.append((f"{base}/{part.schema_filename}", gov(part, part.schema_filename)))  # type: ignore[arg-type]
        entries.append((f"{base}/{part.common_xsl_filename}", gov(part, part.common_xsl_filename)))
        entries.append((f"{base}/{part.common_check_filename}", gov(part, part.common_check_filename)))
        if part.folder == proc.kousei_part.folder:
            entries.append((f"{base}/kousei.xml", kousei_xml.encode("utf-8")))
            # 添付ファイル本体は本体 kousei.xml と同じフォルダに置く
            for att in atts:
                entries.append((f"{base}/{att['file_name']}", att["data"]))
        else:
            part_kousei = build_part_kousei_xml(proc, part, cfg)
            entries.append(
                (f"{base}/{part_kousei_filename(now, idx)}", part_kousei.encode("utf-8"))
            )
        for fname, data in extras.get(part.folder, []):
            entries.append((f"{base}/{fname}", data))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    return write_zip(entries, out_path)


def default_output_name(proc: Procedure, employee: dict, when: datetime.date | None = None) -> str:
    when = when or datetime.date.today()
    name = (employee.get("name") or "unknown").replace("　", "").replace(" ", "")
    return f"{proc.key}_{name}_{when.strftime('%Y%m%d')}.zip"


def default_output_name_multi(proc: Procedure, when: datetime.date | None = None) -> str:
    when = when or datetime.date.today()
    return f"{proc.key}_{when.strftime('%Y%m%d')}.zip"
