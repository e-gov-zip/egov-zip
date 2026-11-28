"""様式データXMLの生成。

取得届は、公式アプリが書き出す空の様式XML（構造デフォルトのみで
個人情報を含まない）の構造を雛形として保持し、従業員データと
会社設定で各項目を埋める方式を取る。
項目のコード値（取得区分・性別など）は各様式の check.xml の定義に
従う。値は入力のまま書き込むため、コードの意味は README を参照。
"""

from __future__ import annotations

import datetime
import re
from xml.sax.saxutils import escape

from .config import dig
from .kousei import normalize_digits
from .wareki import to_wareki

# ---------------------------------------------------------------------------
# 取得届（495008680033800330）の空様式XML構造
# 公式アプリ v3.1.0 が書き出した空の申請データから構造だけを転記したもの。
# 含まれるのは様式ID・帳票種別・元号デフォルト等の構造情報のみ。
# ---------------------------------------------------------------------------
SHUTOKU_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<DataRoot>\n"
    "\t<様式ID>495008680033800330</様式ID>\n"
    "\t<様式バージョン>0001</様式バージョン>\n"
    "\t<STYLESHEET>495008680033800330.xsl</STYLESHEET>\n"
    "\t<様式コピー情報>0</様式コピー情報>\n"
    "\t<Doctype>1</Doctype>\n"
    "<G00005-A-250045-001_1>\n"
    "\t<帳票種別>19101</帳票種別>\n"
    "\t<個人番号/>\n"
    "\t<被保険者番号>\n"
    "\t\t<被保険者番号4桁/>\n"
    "\t\t<被保険者番号6桁/>\n"
    "\t\t<被保険者番号CD/>\n"
    "\t</被保険者番号>\n"
    "\t<取得/>\n"
    "\t<被保険者氏名/>\n"
    "\t<被保険者氏名フリガナ/>\n"
    "\t<変更後の氏名/>\n"
    "\t<変更後の氏名フリガナ/>\n"
    "\t<性別/>\n"
    "\t<生年月日>\n"
    "\t\t<年号>平成</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</生年月日>\n"
    "\t<事業所番号>\n"
    "\t\t<事業所番号4桁/>\n"
    "\t\t<事業所番号6桁/>\n"
    "\t\t<事業所番号CD/>\n"
    "\t</事業所番号>\n"
    "\t<被保険者となったことの原因/>\n"
    "\t<賃金>\n"
    "\t\t<支払の態様/>\n"
    "\t\t<賃金月額/>\n"
    "\t</賃金>\n"
    "\t<資格取得年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</資格取得年月日>\n"
    "\t<雇用形態/>\n"
    "\t<職種/>\n"
    "\t<就職経路/>\n"
    "\t<一週間の所定労働時間>\n"
    "\t\t<時間/>\n"
    "\t\t<分/>\n"
    "\t</一週間の所定労働時間>\n"
    "\t<契約期間の定め/>\n"
    "\t<契約期間の定めの有無>\n"
    "\t\t<契約期間の定め有>\n"
    "\t\t\t<契約期間開始>\n"
    "\t\t\t\t<年号>令和</年号>\n"
    "\t\t\t\t<年/>\n"
    "\t\t\t\t<月/>\n"
    "\t\t\t\t<日/>\n"
    "\t\t\t</契約期間開始>\n"
    "\t\t\t<契約期間終了>\n"
    "\t\t\t\t<年号>令和</年号>\n"
    "\t\t\t\t<年/>\n"
    "\t\t\t\t<月/>\n"
    "\t\t\t\t<日/>\n"
    "\t\t\t</契約期間終了>\n"
    "\t\t\t<契約更新条項有無/>\n"
    "\t\t</契約期間の定め有>\n"
    "\t</契約期間の定めの有無>\n"
    "\t<事業所名称/>\n"
    "\t<備考/>\n"
    "\t<被保険者氏名ローマ字/>\n"
    "\t<在留カード番号/>\n"
    "\t<在留期間>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</在留期間>\n"
    "\t<資格外活動許可の有無/>\n"
    "\t<派遣_請負就労区分/>\n"
    "\t<国籍_地域/>\n"
    "\t<在留資格/>\n"
    "\t<在留資格_不明理由/>\n"
    "\t<取得時被保険者種類区分/>\n"
    "\t<番号複数取得チェック不要/>\n"
    "\t<事業主>\n"
    "\t\t<住所/>\n"
    "\t\t<氏名/>\n"
    "\t\t<電話番号>\n"
    "\t\t\t<市外局番/>\n"
    "\t\t\t<市内局番/>\n"
    "\t\t\t<加入者番号/>\n"
    "\t\t</電話番号>\n"
    "\t</事業主>\n"
    "\t<届出年月日>\n"
    "\t\t<年号>令和</年号>\n"
    "\t\t<年/>\n"
    "\t\t<月/>\n"
    "\t\t<日/>\n"
    "\t</届出年月日>\n"
    "\t<あて先/>\n"
    "\t<社会保険労務士記載欄>\n"
    "\t\t<作成年月日>\n"
    "\t\t\t<年号>令和</年号>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</作成年月日>\n"
    "\t\t<提出代行者事務代理者の表示/>\n"
    "\t\t<氏名/>\n"
    "\t\t<電話番号>\n"
    "\t\t\t<市外局番/>\n"
    "\t\t\t<市内局番/>\n"
    "\t\t\t<加入者番号/>\n"
    "\t\t</電話番号>\n"
    "\t\t<付記欄/>\n"
    "\t</社会保険労務士記載欄>\n"
    "\t<備考欄_職員>\n"
    "\t\t<備考/>\n"
    "\t\t<確認通知年月日>\n"
    "\t\t\t<年号>令和</年号>\n"
    "\t\t\t<年/>\n"
    "\t\t\t<月/>\n"
    "\t\t\t<日/>\n"
    "\t\t</確認通知年月日>\n"
    "\t</備考欄_職員>\n"
    "\t<公文書XML返戻希望の有無/>\n"
    "\t<申請者用自由入力欄/>\n"
    "\t<Xmit>0</Xmit>\n"
    "</G00005-A-250045-001_1>\n"
    "</DataRoot>\n"
)


def _fill(xml: str, tag: str, value: str | None) -> str:
    """最初の `<tag/>` または `<tag>...</tag>` を値で埋める。空値は無変更。"""
    if value is None or str(value) == "":
        return xml
    v = escape(str(value))
    pat = re.compile(
        r"<" + re.escape(tag) + r"(?:/>|>.*?</" + re.escape(tag) + r">)",
        re.DOTALL,
    )
    return pat.sub(lambda _m: f"<{tag}>{v}</{tag}>", xml, count=1)


def _section(xml: str, tag: str, fn) -> str:
    """`<tag>...</tag>` ブロックの中身に関数を適用して差し替える。"""
    pat = re.compile(
        r"<" + re.escape(tag) + r">.*?</" + re.escape(tag) + r">", re.DOTALL
    )
    m = pat.search(xml)
    if not m:
        return xml
    return xml[: m.start()] + fn(m.group(0)) + xml[m.end() :]


def _fill_date(xml: str, section_tag: str, iso_date: str | None) -> str:
    """日付セクション（年号/年/月/日）を和暦で埋める。"""
    if not iso_date:
        return xml
    era, y, mo, d = to_wareki(iso_date)

    def fix(block: str) -> str:
        block = _fill(block, "年号", era)
        block = _fill(block, "年", y)
        block = _fill(block, "月", mo)
        block = _fill(block, "日", d)
        return block

    return _section(xml, section_tag, fix)


def _g(emp: dict, key: str) -> str:
    v = emp.get(key, "")
    return "" if v is None else str(v)


def build_shutoku_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """雇用保険被保険者資格取得届の様式データXMLを生成する。

    emp: employees.py のキー（英語）に正規化された従業員データ
    cfg: load_config() の設定 dict
    filing_date: 届出年月日（省略時は今日）
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = SHUTOKU_BLANK_XML

    # --- 被保険者 ---
    xml = _fill(xml, "個人番号", normalize_digits(_g(emp, "my_number")))
    xml = _section(
        xml,
        "被保険者番号",
        lambda b: _fill(
            _fill(
                _fill(
                    b, "被保険者番号4桁", normalize_digits(_g(emp, "insured_number_4"))
                ),
                "被保険者番号6桁",
                normalize_digits(_g(emp, "insured_number_6")),
            ),
            "被保険者番号CD",
            normalize_digits(_g(emp, "insured_number_cd")),
        ),
    )
    xml = _fill(xml, "取得", _g(emp, "acquisition_type"))
    xml = _fill(xml, "被保険者氏名", _g(emp, "name"))
    xml = _fill(xml, "被保険者氏名フリガナ", _g(emp, "name_kana"))
    xml = _fill(xml, "性別", _g(emp, "sex"))
    xml = _fill_date(xml, "生年月日", _g(emp, "birth_date") or None)
    xml = _fill(xml, "被保険者となったことの原因", _g(emp, "cause"))

    # --- 賃金・資格取得 ---
    xml = _section(
        xml,
        "賃金",
        lambda b: _fill(
            _fill(b, "支払の態様", _g(emp, "wage_type")),
            "賃金月額",
            normalize_digits(_g(emp, "wage_monthly")),
        ),
    )
    xml = _fill_date(xml, "資格取得年月日", _g(emp, "hire_date") or None)
    xml = _fill(xml, "雇用形態", _g(emp, "employment_type"))
    xml = _fill(xml, "職種", _g(emp, "occupation"))
    xml = _fill(xml, "就職経路", _g(emp, "route"))
    xml = _section(
        xml,
        "一週間の所定労働時間",
        lambda b: _fill(
            _fill(b, "時間", _g(emp, "work_hours_h")), "分", _g(emp, "work_hours_m")
        ),
    )

    # --- 契約期間 ---
    contract = _g(emp, "contract_fixed")
    xml = _fill(xml, "契約期間の定め", contract)
    if contract in ("1", "有"):
        def fix_contract(block: str) -> str:
            block = _fill_date(block, "契約期間開始", _g(emp, "contract_start") or None)
            block = _fill_date(block, "契約期間終了", _g(emp, "contract_end") or None)
            block = _fill(block, "契約更新条項有無", _g(emp, "contract_renewal"))
            return block

        xml = _section(xml, "契約期間の定め有", fix_contract)

    # --- 外国人関連（任意） ---
    xml = _fill(xml, "被保険者氏名ローマ字", _g(emp, "name_romaji"))
    xml = _fill(xml, "在留カード番号", _g(emp, "residence_card_number"))
    expiry = _g(emp, "residence_expiry")
    if expiry:
        d = datetime.date.fromisoformat(expiry)

        def fix_res(block: str) -> str:
            block = _fill(block, "年", str(d.year))
            block = _fill(block, "月", str(d.month))
            block = _fill(block, "日", str(d.day))
            return block

        xml = _section(xml, "在留期間", fix_res)
    xml = _fill(xml, "資格外活動許可の有無", _g(emp, "qualified_activity"))
    xml = _fill(xml, "派遣_請負就労区分", _g(emp, "dispatch_type"))
    xml = _fill(xml, "国籍_地域", _g(emp, "nationality"))
    xml = _fill(xml, "在留資格", _g(emp, "residence_status"))

    xml = _fill(xml, "備考", _g(emp, "remarks"))

    # --- 事業所・事業主（設定から） ---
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
    xml = _fill(xml, "事業所名称", dig(cfg, "company", "office_name"))

    def fix_employer(block: str) -> str:
        block = _fill(block, "住所", dig(cfg, "company", "employer_address"))
        block = _fill(block, "氏名", dig(cfg, "company", "employer_name"))
        block = _section(
            block,
            "電話番号",
            lambda pb: _fill(
                _fill(
                    _fill(
                        pb,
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
        return block

    xml = _section(xml, "事業主", fix_employer)
    xml = _fill_date(xml, "届出年月日", filing_date.isoformat())
    xml = _fill(xml, "あて先", dig(cfg, "company", "addressee"))
    return xml
