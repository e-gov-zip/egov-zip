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


def split_postal_code(value: str | None) -> tuple[str, str]:
    """郵便番号を (前半3桁, 後半4桁) に分割する。

    公式アプリは kousei.xml の郵便番号を先頭3桁＋残りで表示・検証する。
    ハイフン付き（例: "100-0001"）のまま書くと、後半に '-' が漏れて
    （例: "-0001"）文字種・文字数エラーになる。アプリ自身の書き出しでも
    郵便番号はハイフンなし7桁であることを確認済み。
    """
    digits = (
        str(value or "")
        .translate(_FW_DIGITS_TO_HW)
        .replace("-", "")
        .replace("－", "")
        .strip()
    )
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


def build_kousei_xml(procedure: Procedure, cfg: dict) -> str:
    """単一様式手続きの kousei.xml を設定から組み立てる。

    複数様式（喪失届・離職票交付あり等）は申請書属性情報の持ち方が
    異なるため未対応で、呼び出し側で implemented を確認すること。
    """
    if len(procedure.parts) != 1:
        raise NotImplementedError(
            f"手続き {procedure.key} の kousei.xml 生成は未実装です"
            "（複数様式の構成情報は未対応）"
        )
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
    lines.append(_el("手続名称", procedure.name, 3))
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
    # --- 申請書属性情報 ---
    lines.append("\t\t<申請書属性情報>")
    lines.append(_el("申請書様式ID", part.data_id or "", 3))
    lines.append(_el("申請書様式バージョン", "0001", 3))
    lines.append(_el("申請書様式名称", part.form_name, 3))
    lines.append(_el("申請書ファイル名称", part.data_filename or "", 3))
    lines.append("\t\t</申請書属性情報>")
    lines.append("\t</構成情報>")
    # --- その他 ---
    lines.append("\t<その他>")
    corporate = dig(cfg, "company", "corporate_number") or dig(
        cfg, "applicant", "corporate_number"
    )
    lines.append(_el("法人番号", corporate, 2))
    lines.append("\t</その他>")
    lines.append("</DataRoot>")
    _ = company  # company 節は様式XML側で使用。kousei では applicant を使用
    return "\n".join(lines) + "\n"
