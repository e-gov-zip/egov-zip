"""申請データZIPの検証。

構造・必須ファイル・kousei.xml の必須タグ・様式XMLの様式IDを照合する。
check.xml の XPath による全項目検証は未実装（TODO: 将来対応）。
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
import zipfile

from .procedures import PROCEDURES, Procedure, find_procedure_by_folder
from .zipwriter import UTF8_FLAG


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.procedure: Procedure | None = None
        self.root_folder: str | None = None

    @property
    def ok(self) -> bool:
        return not self.errors

    def __str__(self) -> str:
        lines = []
        if self.procedure:
            lines.append(f"手続き: {self.procedure.name} ({self.procedure.key})")
        if self.root_folder:
            lines.append(f"ルートフォルダ: {self.root_folder}")
        lines += [f"ERROR: {e}" for e in self.errors]
        lines += [f"WARN: {w}" for w in self.warnings]
        lines.append("結果: OK" if self.ok else "結果: NG")
        return "\n".join(lines)


def _parse_xml(data: bytes):
    return ET.fromstring(data.decode("utf-8"))


def _find_text(root: ET.Element, tag: str) -> str | None:
    el = root.find(f".//{tag}")
    if el is None:
        return None
    return (el.text or "").strip()


def validate_zip(path: str) -> Report:
    rep = Report()
    if not os.path.isfile(path):
        rep.errors.append(f"ファイルが存在しません: {path}")
        return rep
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        rep.errors.append("ZIPとして読み込めません")
        return rep

    infos = zf.infolist()
    names = [i.filename for i in infos]
    if not names:
        rep.errors.append("エントリが空です")
        return rep

    # --- ルートフォルダ ---
    roots = {n.split("/")[0] for n in names if n}
    if len(roots) != 1:
        rep.errors.append(f"ルートフォルダが1つではありません: {sorted(roots)}")
        return rep
    root = next(iter(roots))
    rep.root_folder = root
    if f"{root}/" not in names:
        rep.errors.append("ルートフォルダのディレクトリエントリがありません")

    # --- UTF-8 フラグ ---
    for i in infos:
        if not (i.flag_bits & UTF8_FLAG):
            rep.warnings.append(f"UTF-8フラグが立っていません: {i.filename}")

    # --- 手続きの特定 ---
    folders = sorted(
        {n.split("/")[1] for n in names if len(n.split("/")) >= 2 and n.split("/")[1]}
    )
    proc = None
    for f in folders:
        proc = find_procedure_by_folder(f)
        if proc:
            break
    if proc is None:
        rep.errors.append(
            f"登録済み手続きのフォルダが見つかりません（検出フォルダ: {folders}）"
        )
        return rep
    rep.procedure = proc

    name_set = set(names)
    for part in proc.parts:
        base = f"{root}/{part.folder}"
        if f"{base}/" not in name_set:
            rep.errors.append(f"フォルダのディレクトリエントリがありません: {part.folder}/")
        for fname in part.government_files():
            if f"{base}/{fname}" not in name_set:
                rep.errors.append(f"必須ファイルがありません: {part.folder}/{fname}")
        if part.data_filename and f"{base}/{part.data_filename}" not in name_set:
            rep.errors.append(f"様式データXMLがありません: {part.folder}/{part.data_filename}")

    # --- kousei.xml ---
    kousei_folder = None
    for part in proc.parts:
        if part.role in ("main", "kousei"):
            kousei_folder = part.folder
            break
    kousei_name = f"{root}/{kousei_folder}/kousei.xml"
    if kousei_name not in name_set:
        rep.errors.append(f"kousei.xml がありません: {kousei_folder}/kousei.xml")
        return rep
    try:
        kroot = _parse_xml(zf.read(kousei_name))
    except Exception as e:  # noqa: BLE001
        rep.errors.append(f"kousei.xml がXMLとして読めません: {e}")
        return rep
    kousei_holder = proc.kousei_part
    required_tags = ["構成情報", "管理情報", "手続ID", "提出先情報"]
    if kousei_holder.data_id:
        # 単一様式: 本体 kousei.xml が申請書属性情報を持つ。
        # 複数様式: 本体には無く、各様式フォルダの kousei<ts>.xml が持つ。
        required_tags.append("申請書属性情報")
    for tag in required_tags:
        if kroot.find(f".//{tag}") is None:
            rep.errors.append(f"kousei.xml に必須タグがありません: {tag}")
    main = proc.main_part
    proc_id = _find_text(kroot, "手続ID")
    if proc_id and proc_id not in proc.folders:
        rep.errors.append(
            f"kousei.xml の手続ID ({proc_id}) がフォルダ構成と一致しません"
        )
    form_id = _find_text(kroot, "申請書様式ID")
    if main.data_id and form_id and form_id != main.data_id:
        rep.errors.append(
            f"kousei.xml の申請書様式ID ({form_id}) が様式 ({main.data_id}) と一致しません"
        )

    # --- 複数様式: フォルダごとの kousei<タイムスタンプ>.xml ---
    for part in proc.parts:
        if part.folder == kousei_holder.folder:
            continue
        prefix = f"{root}/{part.folder}/kousei"
        part_kousei = [n for n in names if n.startswith(prefix) and n.endswith(".xml")]
        if not part_kousei:
            rep.errors.append(
                f"フォルダごとの kousei<タイムスタンプ>.xml がありません: {part.folder}/"
            )
            continue
        if part.data_id:
            try:
                proot = _parse_xml(zf.read(part_kousei[0]))
                pfid = _find_text(proot, "申請書様式ID")
                if pfid and pfid != part.data_id:
                    rep.errors.append(
                        f"{part.folder} の kousei の申請書様式ID ({pfid}) が様式 ({part.data_id}) と一致しません"
                    )
            except Exception as e:  # noqa: BLE001
                rep.errors.append(f"{part.folder} の kousei がXMLとして読めません: {e}")
    office_id = _find_text(kroot, "提出先識別子")
    if not office_id or office_id == "DUMMYCODE":
        rep.warnings.append(
            "提出先識別子が未設定（DUMMYCODE/空）です。設定ファイルで管轄の提出先を指定してください"
        )

    # --- 添付書類（本体 kousei.xml のマニフェスト ⇔ 同フォルダのファイル） ---
    # 読込で復元される形式は「本体 kousei.xml の構成情報に
    # 添付書類属性情報があり、ファイル本体が同じフォルダにある」ものだけ。
    from .attachments import ALLOWED_EXTENSIONS

    manifest_files: list[str] = []
    for block in kroot.findall(".//添付書類属性情報"):
        fn_el = block.find("添付書類ファイル名称")
        if fn_el is not None and (fn_el.text or "").strip():
            manifest_files.append((fn_el.text or "").strip())
    for fn in manifest_files:
        if f"{root}/{kousei_folder}/{fn}" not in name_set:
            rep.errors.append(
                f"添付書類のマニフェストはあるがファイル本体がありません: {kousei_folder}/{fn}"
            )
    kprefix = f"{root}/{kousei_folder}/"
    for n in names:
        if n.startswith(kprefix) and n.count("/") == 2:
            base = n[len(kprefix):]
            ext = base.rsplit(".", 1)[-1].lower() if "." in base else ""
            if ext in ALLOWED_EXTENSIONS and base not in manifest_files:
                rep.warnings.append(
                    f"添付ファイルにマニフェストがありません（読込で復元されません）: {kousei_folder}/{base}"
                )
    for part in proc.parts:
        if part.folder == kousei_holder.folder:
            continue
        pprefix = f"{root}/{part.folder}/kousei"
        for n in names:
            if n.startswith(pprefix) and n.endswith(".xml"):
                try:
                    proot2 = _parse_xml(zf.read(n))
                except Exception:  # noqa: BLE001
                    continue
                if proot2.find(".//添付書類属性情報") is not None:
                    rep.warnings.append(
                        f"{part.folder} 側の kousei に添付書類属性情報がありますが、"
                        "読込では復元されません（本体 kousei.xml 側に置いてください）"
                    )

    # --- 様式データXML（data_id を持つ全パート） ---
    for part in proc.parts:
        if not part.data_filename:
            continue
        data_name = f"{root}/{part.folder}/{part.data_filename}"
        if data_name in name_set:
            try:
                droot = _parse_xml(zf.read(data_name))
                did = _find_text(droot, "様式ID")
                if did and part.data_id and did != part.data_id:
                    rep.errors.append(
                        f"様式データXMLの様式ID ({did}) が想定 ({part.data_id}) と一致しません: {part.folder}"
                    )
                body = zf.read(data_name).decode("utf-8")
                if "xml-stylesheet" in body:
                    rep.warnings.append(
                        "様式データXMLに xml-stylesheet 宣言があります（申請データ形式では付けないのが実物の形式です）"
                    )
            except Exception as e:  # noqa: BLE001
                rep.errors.append(f"様式データXMLがXMLとして読めません: {e}")
    return rep


def known_procedures() -> dict[str, Procedure]:
    return PROCEDURES
