"""kousei.xml（構成情報）の生成。

構造は公式の「データ仕様（共通）」および実物の申請データZIPから
確認したタグ構成に従う。値はすべて設定ファイルから取る。
空の項目は途中保存形式に合わせて自己閉じタグ `<タグ/>` で出す。
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .config import dig
from .procedures import Procedure

# 共通部様式（kousei.xml 自身の様式情報）
KOUSEI_FORM_ID = "999000000000000001"
KOUSEI_FORM_VERSION = "0001"
KOUSEI_STYLESHEET = "999000000000000001.xsl"
# 厚生労働省の受付行政機関ID
RECEIVING_AGENCY_ID = "100495"

_FW_DIGITS_TO_HW = str.maketrans("０１２３４５６７８９", "0123456789")
_HW_TO_FW = str.maketrans("0123456789-", "０１２３４５６７８９－")


def normalize_digits(value: str | None) -> str:
    """数字のみで構成される項目の値を正規化する。

    個人番号・基礎年金番号・被保険者番号・事業所番号・電話番号の各部・
    法人番号・金額（賃金月額・報酬月額・賃金額など）など、公式の
    文字種チェック（様式の check.xml）が半角数字のみを許す項目向け。
    全角数字は半角化し、ハイフン（半角/全角）と空白（半角/全角）を
    取り除く。ハイフン付きのまま書くと文字種エラーになる（実アプリ
    往復テストで個人番号 "1234-567890" が弾かれたことを確認済み）。
    桁区切りカンマ（半角 "," / 全角 "，"）も取り除く: 金額を CSV に
    "200,000" のように書いても、数字のみ項目へカンマが漏れて
    アプリ側エラーにならないようにするため（数字のみ項目にカンマが
    正当な内容として入ることはない）。
    """
    return (
        str(value or "")
        .translate(_FW_DIGITS_TO_HW)
        .replace("-", "")
        .replace("－", "")
        .replace(" ", "")
        .replace("　", "")
        .replace(",", "")
        .replace("，", "")
        .strip()
    )


def split_postal_code(value: str | None) -> tuple[str, str]:
    """郵便番号を (前半3桁, 後半4桁) に分割する。

    公式アプリは kousei.xml の郵便番号を先頭3桁＋残りで表示・検証する。
    ハイフン付き（例: "100-0001"）のまま書くと、後半に '-' が漏れて
    （例: "-0001"）文字種・文字数エラーになる。アプリ自身の書き出しでも
    郵便番号はハイフンなし7桁であることを確認済み。
    """
    digits = normalize_digits(value)
    return digits[:3], digits[3:]


def normalize_postal_code(value: str | None) -> str:
    """郵便番号をハイフンなしの数字列（通常7桁）へ正規化する。"""
    head, tail = split_postal_code(value)
    return head + tail


def to_fullwidth_address(value: str | None) -> str:
    """住所を全角へ寄せる（半角の数字・ハイフンはアプリが受理しない）。"""
    return str(value or "").translate(_HW_TO_FW)


def _el(tag: str, value: str | None, indent: int) -> str:
    pad = "\t" * indent
    if value is None or value == "":
        return f"{pad}<{tag}/>"
    return f"{pad}<{tag}>{escape(str(value))}</{tag}>"


def _person_block(tag: str, person: dict, indent: int) -> list[str]:
    """申請者情報 / 連絡先情報 の13項目ブロック。"""
    pad = "\t" * indent
    fields = [
        ("氏名", person.get("name", "")),
        ("氏名フリガナ", person.get("name_kana", "")),
        ("役職", person.get("title", "")),
        ("法人団体名", person.get("organization", "")),
        ("法人団体名フリガナ", person.get("organization_kana", "")),
        ("部門名", person.get("department", "")),
        ("部門名フリガナ", person.get("department_kana", "")),
        ("郵便番号", normalize_postal_code(person.get("postal_code", ""))),
        ("住所", to_fullwidth_address(person.get("address", ""))),
        ("住所フリガナ", person.get("address_kana", "")),
        ("電話番号", person.get("phone", "")),
        ("FAX番号", person.get("fax", "")),
        ("電子メールアドレス", person.get("email", "")),
    ]
    lines = [f"{pad}<{tag}>"]
    lines += [_el(t, v, indent + 1) for t, v in fields]
    lines.append(f"{pad}</{tag}>")
    return lines


def _section(cfg: dict, name: str) -> dict:
    v = cfg.get(name)
    return v if isinstance(v, dict) else {}


def _attachment_lines(attachments: list[dict] | None) -> list[str]:
    """添付書類属性情報ブロック（構成情報内、提出先情報の直後）。

    公式アプリ自身の書き出しと同一のタブ字下げ・要素順で出す。
    attachments の各要素は attachments.manifest_entries() の形式
    （name / file_name / submit / kind）。
    """
    lines: list[str] = []
    for att in attachments or []:
        lines.append("\t\t<添付書類属性情報>")
        lines.append(_el("添付種別", att.get("kind") or "添付", 3))
        lines.append(_el("添付書類名称", att.get("name", ""), 3))
        lines.append(_el("添付書類ファイル名称", att.get("file_name", ""), 3))
        lines.append(_el("提出情報", "1" if att.get("submit", True) else "0", 3))
        lines.append("\t\t</添付書類属性情報>")
    return lines


def _is_multi_part(procedure: Procedure) -> bool:
    return any(p.role == "kousei" for p in procedure.parts)


def build_kousei_xml(
    procedure: Procedure, cfg: dict, attachments: list[dict] | None = None
) -> str:
    """kousei.xml（本体）を設定から組み立てる。

    単一様式: 申請書属性情報を含む従来形式。
    複数様式: 構成部フォルダに置く本体で、申請書属性情報を持たず
    （各様式フォルダの kousei<タイムスタンプ>.xml が様式ごとに持つ）、
    先頭に stylesheet 処理命令が付く（公式アプリの書き出し形式）。
    attachments は添付書類のマニフェスト（attachments.manifest_entries 形式）。
    """
    if _is_multi_part(procedure):
        return _build_main_kousei_multi(procedure, cfg, attachments)
    part = procedure.parts[0]
    applicant = _section(cfg, "applicant")
    contact = _section(cfg, "contact") or applicant
    company = _section(cfg, "company")
    submission = _section(cfg, "submission")

    lines: list[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append("<DataRoot>")
    lines.append(_el("様式ID", KOUSEI_FORM_ID, 1))
    lines.append(_el("様式バージョン", KOUSEI_FORM_VERSION, 1))
    lines.append(_el("STYLESHEET", KOUSEI_STYLESHEET, 1))
    lines.append("\t<構成情報>")
    # --- 管理情報 ---
    lines.append("\t\t<管理情報>")
    lines.append("\t\t\t<手続番号>")
    lines.append(_el("受付行政機関ID", RECEIVING_AGENCY_ID, 4))
    lines.append(_el("手続ID", part.folder, 4))
    lines.append("\t\t\t</手続番号>")
    lines.append(_el("手続名称", procedure.procedure_name_for_kousei, 3))
    lines.append(_el("初回受付番号", "", 3))
    lines.append(_el("申請種別", "新規申請", 3))
    lines.append("\t\t\t<申請者連絡先情報>")
    lines += _person_block("申請者情報", applicant, 4)
    lines += _person_block("連絡先情報", contact, 4)
    lines.append("\t\t\t\t<委任登録票添付情報>")
    lines.append(_el("発行番号", "", 5))
    lines.append(_el("委任登録票名称", "", 5))
    lines.append(_el("委任登録票ファイル名称", "", 5))
    lines.append("\t\t\t\t</委任登録票添付情報>")
    lines.append("\t\t\t</申請者連絡先情報>")
    lines.append("\t\t</管理情報>")
    # --- 手数料情報（雇用保険の届出は手数料なし = 全て空） ---
    lines.append("\t\t<手数料情報>")
    for i in range(1, 7):
        lines.append(f"\t\t\t<手数料{i}>")
        for t in ("手数料識別子", "略科目コード", "略科目名", "振込金額"):
            lines.append(_el(t, "", 4))
        lines.append(f"\t\t\t</手数料{i}>")
    lines.append("\t\t</手数料情報>")
    lines.append(_el("通信欄", "", 2))
    # --- 府省照会情報（全て空） ---
    lines.append("\t\t<府省照会情報>")
    for i in range(1, 11):
        lines.append(f"\t\t\t<府省照会{i}>")
        lines.append(_el("府省照会情報ラベル", "", 4))
        lines.append(_el("府省照会情報", "", 4))
        lines.append(f"\t\t\t</府省照会{i}>")
    lines.append("\t\t</府省照会情報>")
    # --- 提出先情報（設定ファイルから） ---
    lines.append("\t\t<提出先情報>")
    lines.append(_el("提出先識別子", dig(cfg, "submission", "office_id"), 3))
    lines.append(_el("提出先名称", dig(cfg, "submission", "office_name"), 3))
    lines.append("\t\t</提出先情報>")
    # --- 添付書類属性情報（添付がある場合のみ） ---
    lines += _attachment_lines(attachments)
    # --- 申請書属性情報 ---
    lines.append("\t\t<申請書属性情報>")
    lines.append(_el("申請書様式ID", part.data_id or "", 3))
    lines.append(_el("申請書様式バージョン", part.form_version.zfill(4), 3))
    lines.append(_el("申請書様式名称", part.form_name, 3))
    lines.append(_el("申請書ファイル名称", part.data_filename or "", 3))
    lines.append("\t\t</申請書属性情報>")
    lines.append("\t</構成情報>")
    # --- その他 ---
    lines.append("\t<その他>")
    corporate = dig(cfg, "company", "corporate_number") or dig(
        cfg, "applicant", "corporate_number"
    )
    lines.append(_el("法人番号", normalize_digits(corporate), 2))
    lines.append("\t</その他>")
    lines.append("</DataRoot>")
    _ = company  # company 節は様式XML側で使用。kousei では applicant を使用
    return "\n".join(lines) + "\n"


def _empty_fee_and_inquiry(lines: list[str]) -> None:
    """手数料情報・通信欄・府省照会情報の空スケルトン（本体と共通）。"""
    lines.append("\t\t<手数料情報>")
    for i in range(1, 7):
        lines.append(f"\t\t\t<手数料{i}>")
        for t in ("手数料識別子", "略科目コード", "略科目名", "振込金額"):
            lines.append(_el(t, "", 4))
        lines.append(f"\t\t\t</手数料{i}>")
    lines.append("\t\t</手数料情報>")
    lines.append(_el("通信欄", "", 2))
    lines.append("\t\t<府省照会情報>")
    for i in range(1, 11):
        lines.append(f"\t\t\t<府省照会{i}>")
        lines.append(_el("府省照会情報ラベル", "", 4))
        lines.append(_el("府省照会情報", "", 4))
        lines.append(f"\t\t\t</府省照会{i}>")
    lines.append("\t\t</府省照会情報>")


def _build_main_kousei_multi(
    procedure: Procedure, cfg: dict, attachments: list[dict] | None = None
) -> str:
    """複数様式手続きの本体 kousei.xml（構成部フォルダ用）。

    公式アプリの書き出し形式: stylesheet 処理命令あり、申請書属性情報なし、
    申請者連絡先情報は設定から埋める。提出先情報も設定から埋める。
    """
    kousei_part = procedure.kousei_part
    applicant = _section(cfg, "applicant")
    contact = _section(cfg, "contact") or applicant

    lines: list[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(
        f'<?xml-stylesheet href="{KOUSEI_STYLESHEET}" type="text/xsl"?>'
    )
    lines.append("<DataRoot>")
    lines.append(_el("様式ID", KOUSEI_FORM_ID, 1))
    lines.append(_el("様式バージョン", KOUSEI_FORM_VERSION, 1))
    lines.append(_el("STYLESHEET", KOUSEI_STYLESHEET, 1))
    lines.append("\t<構成情報>")
    lines.append("\t\t<管理情報>")
    lines.append("\t\t\t<手続番号>")
    lines.append(_el("受付行政機関ID", RECEIVING_AGENCY_ID, 4))
    lines.append(_el("手続ID", kousei_part.folder, 4))
    lines.append("\t\t\t</手続番号>")
    lines.append(_el("手続名称", procedure.procedure_name_for_kousei, 3))
    lines.append(_el("初回受付番号", "", 3))
    lines.append(_el("申請種別", "新規申請", 3))
    lines.append("\t\t\t<申請者連絡先情報>")
    lines += _person_block("申請者情報", applicant, 4)
    lines += _person_block("連絡先情報", contact, 4)
    lines.append("\t\t\t\t<委任登録票添付情報>")
    lines.append(_el("発行番号", "", 5))
    lines.append(_el("委任登録票名称", "", 5))
    lines.append(_el("委任登録票ファイル名称", "", 5))
    lines.append("\t\t\t\t</委任登録票添付情報>")
    lines.append("\t\t\t</申請者連絡先情報>")
    lines.append("\t\t</管理情報>")
    _empty_fee_and_inquiry(lines)
    lines.append("\t\t<提出先情報>")
    lines.append(_el("提出先識別子", dig(cfg, "submission", "office_id"), 3))
    lines.append(_el("提出先名称", dig(cfg, "submission", "office_name"), 3))
    lines.append("\t\t</提出先情報>")
    # --- 添付書類属性情報（添付がある場合のみ） ---
    lines += _attachment_lines(attachments)
    lines.append("\t</構成情報>")
    lines.append("\t<その他>")
    corporate = dig(cfg, "company", "corporate_number") or dig(
        cfg, "applicant", "corporate_number"
    )
    lines.append(_el("法人番号", normalize_digits(corporate), 2))
    lines.append("\t</その他>")
    lines.append("</DataRoot>")
    return "\n".join(lines) + "\n"


def build_part_kousei_xml(procedure: Procedure, part, cfg: dict) -> str:
    """様式/添付フォルダに入る kousei<タイムスタンプ>.xml を組み立てる。

    公式アプリの書き出し形式: 様式ID・STYLESHEET はフォルダの共通部ID、
    手続ID はフォルダ名、申請種別は「申請書作成」、申請者情報等は空。
    様式フォルダ（data_id あり）のみ申請書属性情報を持つ。
    """
    lines: list[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append("<DataRoot>")
    lines.append(_el("様式ID", part.common_id, 1))
    lines.append(_el("様式バージョン", KOUSEI_FORM_VERSION, 1))
    lines.append(_el("STYLESHEET", f"{part.common_id}.xsl", 1))
    lines.append("\t<構成情報>")
    lines.append("\t\t<管理情報>")
    lines.append("\t\t\t<手続番号>")
    lines.append(_el("受付行政機関ID", RECEIVING_AGENCY_ID, 4))
    lines.append(_el("手続ID", part.folder, 4))
    lines.append("\t\t\t</手続番号>")
    lines.append(_el("手続名称", procedure.procedure_name_for_kousei, 3))
    lines.append(_el("初回受付番号", "", 3))
    lines.append(_el("申請種別", "申請書作成", 3))
    lines.append("\t\t\t<申請者連絡先情報>")
    lines += _person_block("申請者情報", {}, 4)
    lines += _person_block("連絡先情報", {}, 4)
    lines.append("\t\t\t\t<委任登録票添付情報>")
    lines.append(_el("発行番号", "", 5))
    lines.append(_el("委任登録票名称", "", 5))
    lines.append(_el("委任登録票ファイル名称", "", 5))
    lines.append("\t\t\t\t</委任登録票添付情報>")
    lines.append("\t\t\t</申請者連絡先情報>")
    lines.append("\t\t</管理情報>")
    _empty_fee_and_inquiry(lines)
    lines.append("\t\t<提出先情報>")
    lines.append(_el("提出先識別子", "", 3))
    lines.append(_el("提出先名称", "", 3))
    lines.append("\t\t</提出先情報>")
    if part.data_id:
        lines.append("\t\t<申請書属性情報>")
        lines.append(_el("申請書様式ID", part.data_id, 3))
        lines.append(_el("申請書様式バージョン", part.form_version.zfill(4), 3))
        lines.append(_el("申請書様式名称", part.form_name, 3))
        lines.append(_el("申請書ファイル名称", part.data_filename or "", 3))
        lines.append("\t\t</申請書属性情報>")
    lines.append("\t</構成情報>")
    lines.append("\t<その他>")
    lines.append(_el("法人番号", "", 2))
    lines.append("\t</その他>")
    lines.append("</DataRoot>")
    return "\n".join(lines) + "\n"


def part_kousei_filename(when, index: int) -> str:
    """kousei<タイムスタンプ>.xml のファイル名（実物はフォルダごとに数msずつずれる）。"""
    import datetime as _dt

    t = when + _dt.timedelta(milliseconds=4 * index)
    return f"kousei{t.strftime('%Y%m%d%H%M%S')}{t.microsecond // 1000:03d}.xml"
