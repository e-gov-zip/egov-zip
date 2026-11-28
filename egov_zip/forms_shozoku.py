"""健康保険・厚生年金保険被保険者所属選択・二以上事業所勤務届の様式XML生成。

様式 495013505555005230（様式コード A-360001-001）は、単記用
（forms_kenpo）とは別系統の日本年金機構様式で、約束が異なる
（2026-11-29 に公式アプリから収集した空様式・check.xml・XSL で確認）:

- タグに P1_ プレフィックスが付かない。様式バージョンは "6"。
- 日付の元号は数字コードではなく元号名そのもの（昭和/平成/令和）を
  書く。XSL が元号テキストと元号名を突き合わせて表示する。
- 提出年月日は元号タグを持たず、和暦年（1〜99）で埋める。
- 事業所ブロックは3つあり、1=選択事業所、2・3=非選択事業所
  （日本年金機構の公式記入例で確認）。
- 数字のみ項目（個人番号・都道府県コード・被保険者整理番号・
  報酬月額・厚生年金基金番号）は check.xml で数字のみが指定されて
  いるため正規化する。郡市区記号・事業所記号は文字種の指定が
  無いためそのまま書く。

従業員データのキー（事業所ブロックは接頭辞ごとに同じ接尾辞を使う）:
- 接頭辞: selected_office（選択事業所）/ unselected_office1 /
  unselected_office2（非選択事業所）
- {接頭辞}_symbol_prefecture / _symbol_municipality / _symbol_office:
  事業所整理記号（都道府県コード/郡市区記号/事業所記号）
- {接頭辞}_insured_number: 被保険者整理番号
- {接頭辞}_name / {接頭辞}_address: 事業所名称・所在地
- {接頭辞}_fund_name / {接頭辞}_fund_ki / {接頭辞}_fund_go:
  厚生年金基金の名称・番号（基・号）
- {接頭辞}_acquisition_date / {接頭辞}_loss_date: 資格取得・喪失年月日
- {接頭辞}_remuneration_currency / _in_kind / _total: 報酬月額

selected_office にはフォールバックがある: 整理記号は設定の
kenpo_symbol_*、名称・所在地は office_name / office_address、
被保険者整理番号は insured_sort_number、資格取得年月日は
kenpo_shutoku_date / hire_date、報酬月額は remuneration_* を使う。

その他のキー:
- standard_remuneration_kenpo / standard_remuneration_kousei:
  標準報酬月額（健/厚）。通常は年金機構が決定するため空欄にする。
- 被保険者住所は postal_code / address、電話番号は phone
  （ハイフン区切りで3分割）または phone_area / phone_city /
  phone_subscriber を使う。
"""

from __future__ import annotations

import datetime

from .config import dig
from .forms import _fill, _g, _section
from .kousei import normalize_digits, split_postal_code
from .wareki import to_wareki


def _fill_era_name_date(xml: str, section_tag: str, iso_date: str | None) -> str:
    """日付セクション（元号/年/月/日）を元号名＋和暦で埋める。"""
    if not iso_date:
        return xml
    era, y, mo, d = to_wareki(iso_date)

    def fix(block: str) -> str:
        block = _fill(block, "元号", era)
        block = _fill(block, "年", y)
        block = _fill(block, "月", mo)
        block = _fill(block, "日", d)
        return block

    return _section(xml, section_tag, fix)


def _fill_filing_date(xml: str, filing_date: datetime.date) -> str:
    """提出年月日（元号タグなし・和暦年）を埋める。"""
    _era, y, mo, d = to_wareki(filing_date)

    def fix(block: str) -> str:
        block = _fill(block, "年", y)
        block = _fill(block, "月", mo)
        block = _fill(block, "日", d)
        return block

    return _section(xml, "提出年月日", fix)


# ---------------------------------------------------------------------------
# 空様式XML構造（公式アプリ v3.1.0 の書き出しから構造だけを転記）
# ---------------------------------------------------------------------------
SHOZOKU_SENTAKU_BLANK_XML = (
    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
    "<DataRoot>\n"
    "\t<様式ID>495013505555005230</様式ID>\n"
    "\t<様式バージョン>6</様式バージョン>\n"
    "\t<STYLESHEET>495013505555005230.xsl</STYLESHEET>\n"
    "\t<様式コピー情報>0</様式コピー情報>\n"
    "\t<Doctype>1</Doctype>\n"
    "\t<A-360001-001_1>\n"
    "\t\t<被保険者氏名xカナ氏名/>\n"
    "\t\t<被保険者氏名x漢字氏名/>\n"
    "\t\t<生年月日>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</生年月日>\n"
    "\t\t<個人番号または基礎年金番号/>\n"
    "\t\t<事業所整理記号1x都道府県コード/>\n"
    "\t\t<事業所整理記号1x郡市区記号/>\n"
    "\t\t<事業所整理記号1x事業所記号/>\n"
    "\t\t<被保険者整理番号1/>\n"
    "\t\t<事業所名称1/>\n"
    "\t\t<事業所所在地1/>\n"
    "\t\t<厚生年金基金1x名称/>\n"
    "\t\t<厚生年金基金1x基/>\n"
    "\t\t<厚生年金基金1x号/>\n"
    "\t\t<資格取得年月日1>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格取得年月日1>\n"
    "\t\t<資格喪失年月日1>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格喪失年月日1>\n"
    "\t\t<報酬月額1x通貨による報酬/>\n"
    "\t\t<報酬月額1x現物による報酬/>\n"
    "\t\t<報酬月額1x合計/>\n"
    "\t\t<事業所整理記号2x都道府県コード/>\n"
    "\t\t<事業所整理記号2x郡市区記号/>\n"
    "\t\t<事業所整理記号2x事業所記号/>\n"
    "\t\t<被保険者整理番号2/>\n"
    "\t\t<事業所名称2/>\n"
    "\t\t<事業所所在地2/>\n"
    "\t\t<厚生年金基金2x名称/>\n"
    "\t\t<厚生年金基金2x基/>\n"
    "\t\t<厚生年金基金2x号/>\n"
    "\t\t<資格取得年月日2>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格取得年月日2>\n"
    "\t\t<資格喪失年月日2>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格喪失年月日2>\n"
    "\t\t<報酬月額2x通貨による報酬/>\n"
    "\t\t<報酬月額2x現物による報酬/>\n"
    "\t\t<報酬月額2x合計/>\n"
    "\t\t<事業所整理記号3x都道府県コード/>\n"
    "\t\t<事業所整理記号3x郡市区記号/>\n"
    "\t\t<事業所整理記号3x事業所記号/>\n"
    "\t\t<被保険者整理番号3/>\n"
    "\t\t<事業所名称3/>\n"
    "\t\t<事業所所在地3/>\n"
    "\t\t<厚生年金基金3x名称/>\n"
    "\t\t<厚生年金基金3x基/>\n"
    "\t\t<厚生年金基金3x号/>\n"
    "\t\t<資格取得年月日3>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格取得年月日3>\n"
    "\t\t<資格喪失年月日3>\n"
    "\t\t\t<元号/>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</資格喪失年月日3>\n"
    "\t\t<報酬月額3x通貨による報酬/>\n"
    "\t\t<報酬月額3x現物による報酬/>\n"
    "\t\t<報酬月額3x合計/>\n"
    "\t\t<標準報酬月額x健/>\n"
    "\t\t<標準報酬月額x厚/>\n"
    "\t\t<郵便番号x親番号/>\n"
    "\t\t<郵便番号x子番号/>\n"
    "\t\t<被保険者住所/>\n"
    "\t\t<被保険者氏名/>\n"
    "\t\t<電話番号x市外局番/>\n"
    "\t\t<電話番号x局番/>\n"
    "\t\t<電話番号x番号/>\n"
    "\t\t<提出年月日>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</提出年月日>\n"
    "\t\t<社会保険労務士の提出代行者名/>\n"
    "\t\t<Xmit>0</Xmit>\n"
    "\t</A-360001-001_1>\n"
    "</DataRoot>\n"
)

_OFFICE_PREFIXES = ("selected_office", "unselected_office1", "unselected_office2")


def _office_value(emp: dict, cfg: dict, prefix: str, suffix: str) -> str:
    """事業所ブロックの入力値を取る。選択事業所は既存設定へフォールバック。"""
    v = _g(emp, f"{prefix}_{suffix}")
    if v:
        return v
    if prefix != "selected_office":
        return ""
    if suffix == "symbol_prefecture":
        return (
            dig(cfg, "company", "kenpo_symbol_prefecture")
            or dig(cfg, "company", "office_symbol_prefecture")
            or ""
        )
    if suffix == "symbol_municipality":
        return (
            dig(cfg, "company", "kenpo_symbol_municipality")
            or dig(cfg, "company", "office_symbol_municipality")
            or ""
        )
    if suffix == "symbol_office":
        return (
            dig(cfg, "company", "kenpo_symbol_office")
            or dig(cfg, "company", "office_symbol_office")
            or ""
        )
    if suffix == "insured_number":
        return _g(emp, "insured_sort_number")
    if suffix == "name":
        return dig(cfg, "company", "office_name") or ""
    if suffix == "address":
        return (
            dig(cfg, "company", "office_address")
            or dig(cfg, "company", "employer_address")
            or ""
        )
    if suffix == "acquisition_date":
        return _g(emp, "kenpo_shutoku_date") or _g(emp, "hire_date")
    if suffix == "remuneration_currency":
        return _g(emp, "remuneration_currency")
    if suffix == "remuneration_in_kind":
        return _g(emp, "remuneration_in_kind")
    if suffix == "remuneration_total":
        return _g(emp, "remuneration_total") or _g(emp, "remuneration_monthly")
    return ""


def _fill_office_block(xml: str, emp: dict, cfg: dict, prefix: str, n: int) -> str:
    def val(suffix: str) -> str:
        return _office_value(emp, cfg, prefix, suffix)

    xml = _fill(
        xml,
        f"事業所整理記号{n}x都道府県コード",
        normalize_digits(val("symbol_prefecture")),
    )
    xml = _fill(xml, f"事業所整理記号{n}x郡市区記号", val("symbol_municipality"))
    xml = _fill(xml, f"事業所整理記号{n}x事業所記号", val("symbol_office"))
    xml = _fill(xml, f"被保険者整理番号{n}", normalize_digits(val("insured_number")))
    xml = _fill(xml, f"事業所名称{n}", val("name"))
    xml = _fill(xml, f"事業所所在地{n}", val("address"))
    xml = _fill(xml, f"厚生年金基金{n}x名称", val("fund_name"))
    xml = _fill(xml, f"厚生年金基金{n}x基", normalize_digits(val("fund_ki")))
    xml = _fill(xml, f"厚生年金基金{n}x号", normalize_digits(val("fund_go")))
    xml = _fill_era_name_date(
        xml, f"資格取得年月日{n}", val("acquisition_date") or None
    )
    xml = _fill_era_name_date(xml, f"資格喪失年月日{n}", val("loss_date") or None)
    xml = _fill(
        xml,
        f"報酬月額{n}x通貨による報酬",
        normalize_digits(val("remuneration_currency")),
    )
    xml = _fill(
        xml,
        f"報酬月額{n}x現物による報酬",
        normalize_digits(val("remuneration_in_kind")),
    )
    xml = _fill(xml, f"報酬月額{n}x合計", normalize_digits(val("remuneration_total")))
    return xml


def _phone_parts(emp: dict) -> tuple[str, str, str]:
    """被保険者の電話番号を（市外局番/局番/番号）に分ける。"""
    area = _g(emp, "phone_area")
    city = _g(emp, "phone_city")
    sub = _g(emp, "phone_subscriber")
    if area or city or sub:
        return (normalize_digits(area), normalize_digits(city), normalize_digits(sub))
    parts = _g(emp, "phone").replace("－", "-").split("-")
    if len(parts) == 3:
        return (
            normalize_digits(parts[0]),
            normalize_digits(parts[1]),
            normalize_digits(parts[2]),
        )
    return ("", "", "")


def build_shozoku_sentaku_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """健康保険・厚生年金保険被保険者所属選択・二以上事業所勤務届の様式XML。

    emp の主なキー: name / name_kana / birth_date / my_number（または
    basic_pension_number）/ postal_code / address / phone と、
    事業所ブロック用の selected_office_* / unselected_office1_* /
    unselected_office2_*（モジュールの docstring 参照）。
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = SHOZOKU_SENTAKU_BLANK_XML

    xml = _fill_filing_date(xml, filing_date)

    # --- 被保険者 ---
    xml = _fill(xml, "被保険者氏名xカナ氏名", _g(emp, "name_kana"))
    xml = _fill(xml, "被保険者氏名x漢字氏名", _g(emp, "name"))
    xml = _fill_era_name_date(xml, "生年月日", _g(emp, "birth_date") or None)
    xml = _fill(
        xml,
        "個人番号または基礎年金番号",
        normalize_digits(_g(emp, "my_number") or _g(emp, "basic_pension_number")),
    )

    # --- 事業所ブロック（1=選択事業所、2・3=非選択事業所） ---
    for n, prefix in enumerate(_OFFICE_PREFIXES, start=1):
        xml = _fill_office_block(xml, emp, cfg, prefix, n)

    # --- 標準報酬月額（通常は年金機構が決定するため空欄） ---
    xml = _fill(
        xml, "標準報酬月額x健", normalize_digits(_g(emp, "standard_remuneration_kenpo"))
    )
    xml = _fill(
        xml, "標準報酬月額x厚", normalize_digits(_g(emp, "standard_remuneration_kousei"))
    )

    # --- 被保険者住所・氏名・電話番号 ---
    postal_head, postal_tail = split_postal_code(_g(emp, "postal_code"))
    xml = _fill(xml, "郵便番号x親番号", postal_head)
    xml = _fill(xml, "郵便番号x子番号", postal_tail)
    xml = _fill(xml, "被保険者住所", _g(emp, "address"))
    xml = _fill(xml, "被保険者氏名", _g(emp, "name"))
    area, city, sub = _phone_parts(emp)
    xml = _fill(xml, "電話番号x市外局番", area)
    xml = _fill(xml, "電話番号x局番", city)
    xml = _fill(xml, "電話番号x番号", sub)
    return xml
