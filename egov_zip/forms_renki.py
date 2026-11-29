"""連記式（CSV形式届書総括票）の様式データXML生成。

対象は2手続きの総括票F01:
  - 雇用保険被保険者資格取得届（連記式）       data_id 495008680070800700
  - 雇用保険被保険者資格喪失届（連記式・離職票あり） data_id 495008680072800720

総括票は事業所情報と届出件数だけを持つ様式で、個人別データは
本来CSV側に乗る。空様式XML（構造デフォルトのみで個人情報を含まない）
の構造を雛形として保持し、設定ファイルと人数で各項目を埋める。

【CSVの配置・レイアウト（公式仕様書で確定）】
個人別CSVの公式レイアウトは厚労省『磁気媒体届書作成仕様書／
CSV形式届書作成仕様書（電子申請）』第14.00版 §4.1 にあり、
csv_renki.py がその転記実装である。配置は仕様書 §3.2 のとおり
「申請データZIPには入れず、電子添付書類として1ファイルを添付」
が正であり、本モジュールの生成では総括票ZIPと並べてCSVファイルを
出力する（アプリ側の必須添付「磁気媒体届書」として読み込む）。
2026-11-28 時点の調査（空様式ZIP・XSL・check.xml にCSVの痕跡が無い）
はこの結論と矛盾しない（CSVは書き出しZIPの外側の成果物だから）。
"""

from __future__ import annotations

import datetime

from .config import dig
from .forms import _fill, _fill_date, _section
from .kousei import normalize_digits, split_postal_code

SHUTOKU_RENKI_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<DataRoot>\n"
    "\t<様式ID>495008680070800700</様式ID>\n"
    "\t<様式バージョン>0001</様式バージョン>\n"
    "\t<STYLESHEET>495008680070800700.xsl</STYLESHEET>\n"
    "\t<様式コピー情報>0</様式コピー情報>\n"
    "\t<Doctype>1</Doctype>\n"
    "<A-CSV形式届書総括票-001>\n"
    "\t<手続名>雇用保険被保険者資格取得届（連記式）</手続名>\n"
    "\t<事業所番号><事業所番号4桁/><事業所番号6桁/><事業所番号CD/></事業所番号>\n"
    "\t<作成年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</作成年月日>\n"
    "\t<届出件数/>\n"
    "\t<雇用保険法施行規則_表示>雇用保険法施行規則第６条第１項の規定により、上記のとおり届けます。</雇用保険法施行規則_表示>\n"
    "\t<提出年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</提出年月日>\n"
    "\t<あて先/>\n"
    "\t<郵便番号><配達局番号/><町域番号/></郵便番号>\n"
    "\t<事業所所在地/>\n"
    "\t<事業所名称/>\n"
    "\t<事業主氏名/>\n"
    "\t<事業主電話番号><市外局番/><市内局番/><加入者番号/></事業主電話番号>\n"
    "\t<社会保険労務士記載欄><作成年月日>\n"
    "\t\t\t<年号>令和</年号>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</作成年月日><提出代行者_事務代理者の表示/><氏名/><電話番号><市外局番/><市内局番/><加入者番号/></電話番号></社会保険労務士記載欄>\n"
    "\t<Xmit>0</Xmit>\n"
    "</A-CSV形式届書総括票-001>\n"
    "</DataRoot>\n"
)

SOSHITSU_RENKI_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<DataRoot>\n"
    "\t<様式ID>495008680072800720</様式ID>\n"
    "\t<様式バージョン>0001</様式バージョン>\n"
    "\t<STYLESHEET>495008680072800720.xsl</STYLESHEET>\n"
    "\t<様式コピー情報>0</様式コピー情報>\n"
    "\t<Doctype>1</Doctype>\n"
    "<A-CSV形式届書総括票-001>\n"
    "\t<手続名>雇用保険被保険者資格喪失届（連記式）（離職票交付あり）</手続名>\n"
    "\t<事業所番号><事業所番号4桁/><事業所番号6桁/><事業所番号CD/></事業所番号>\n"
    "\t<作成年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</作成年月日>\n"
    "\t<届出件数/>\n"
    "\t<雇用保険法施行規則_表示>雇用保険法施行規則第７条第１項の規定により、上記のとおり届けます。</雇用保険法施行規則_表示>\n"
    "\t<提出年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</提出年月日>\n"
    "\t<あて先/>\n"
    "\t<郵便番号><配達局番号/><町域番号/></郵便番号>\n"
    "\t<事業所所在地/>\n"
    "\t<事業所名称/>\n"
    "\t<事業主氏名/>\n"
    "\t<事業主電話番号><市外局番/><市内局番/><加入者番号/></事業主電話番号>\n"
    "\t<社会保険労務士記載欄><作成年月日>\n"
    "\t\t\t<年号>令和</年号>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</作成年月日><提出代行者_事務代理者の表示/><氏名/><電話番号><市外局番/><市内局番/><加入者番号/></電話番号></社会保険労務士記載欄>\n"
    "\t<Xmit>0</Xmit>\n"
    "</A-CSV形式届書総括票-001>\n"
    "</DataRoot>\n"
)


def _build_soukatsuhyo_xml(blank, employees, cfg, filing_date):
    """総括票（送信側）に共通する項目を設定と人数で埋める。"""
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = blank
    xml = _section(
        xml,
        "事業所番号",
        lambda b: _fill(
            _fill(
                _fill(
                    b,
                    "事業所番号4桁",
                    normalize_digits(dig(cfg, "company", "insured_number_4")),
                ),
                "事業所番号6桁",
                normalize_digits(dig(cfg, "company", "insured_number_6")),
            ),
            "事業所番号CD",
            normalize_digits(dig(cfg, "company", "insured_number_cd")),
        ),
    )
    xml = _fill_date(xml, "作成年月日", filing_date.isoformat())
    xml = _fill(xml, "届出件数", str(len(employees)))
    xml = _fill_date(xml, "提出年月日", filing_date.isoformat())
    xml = _fill(xml, "あて先", dig(cfg, "company", "addressee"))
    postal = dig(cfg, "company", "postal_code") or dig(cfg, "applicant", "postal_code")
    head, tail = split_postal_code(postal)
    xml = _section(
        xml,
        "郵便番号",
        lambda b: _fill(_fill(b, "配達局番号", head), "町域番号", tail),
    )
    xml = _fill(
        xml,
        "事業所所在地",
        dig(cfg, "company", "employer_address") or dig(cfg, "applicant", "address"),
    )
    xml = _fill(xml, "事業所名称", dig(cfg, "company", "office_name"))
    xml = _fill(xml, "事業主氏名", dig(cfg, "company", "employer_name"))
    xml = _section(
        xml,
        "事業主電話番号",
        lambda b: _fill(
            _fill(
                _fill(
                    b,
                    "市外局番",
                    normalize_digits(dig(cfg, "company", "phone_area")),
                ),
                "市内局番",
                normalize_digits(dig(cfg, "company", "phone_city")),
            ),
            "加入者番号",
            normalize_digits(dig(cfg, "company", "phone_subscriber")),
        ),
    )
    # 社会保険労務士記載欄は設定に対応項目が無いため空のままにする
    # （単票の取得届ビルダーと同じ扱い）。
    return xml


def build_shutoku_renki_xml(employees, cfg, filing_date=None):
    """取得届（連記式）の総括票XMLを生成する。

    employees: 全従業員の list[dict]（届出件数 = len(employees)）
    cfg: load_config() の設定 dict
    filing_date: 作成年月日・提出年月日（省略時は今日）
    """
    return _build_soukatsuhyo_xml(SHUTOKU_RENKI_BLANK_XML, employees, cfg, filing_date)


def build_soshitsu_renki_xml(employees, cfg, filing_date=None):
    """喪失届（連記式・離職票あり）の総括票XMLを生成する。引数は取得届と同じ。"""
    return _build_soukatsuhyo_xml(SOSHITSU_RENKI_BLANK_XML, employees, cfg, filing_date)


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 個人別CSV（磁気媒体届書）— 公式レイアウトの正本は csv_renki.py
# ---------------------------------------------------------------------------

# 旧「参考実装」（単票項目の流用・公式レイアウトではない）は、仕様書
# 第14.00版 §4.1 の公式レイアウト実装（csv_renki.py）に置き換えた。
# CSVは申請データZIPには含めず、総括票ZIPと並べて出力される
# （アプリでは必須添付「磁気媒体届書」として別途添付する）。

from .csv_renki import (  # noqa: E402,F401
    CSV_FILENAMES,
    SHUTOKU_HEADER,
    SOSHITSU_ARI_HEADER,
    SOSHITSU_HEADER,
    build_shutoku_renki_csv,
    build_shutoku_renki_csv_file,
    build_soshitsu_ari_csv,
    build_soshitsu_nashi_csv,
    build_soshitsu_renki_csv,
    build_soshitsu_renki_csv_file,
    soshitsu_variant,
)
