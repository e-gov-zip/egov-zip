"""様式データXMLの生成: 雇用保険の給付系申請（高年齢雇用継続・育児休業等）。

公式アプリが書き出す空の様式XML（構造デフォルトのみで個人情報を
含まない）の構造を雛形として保持し、従業員データ（emp）と会社設定
（cfg）で各項目を埋める。

共通の従業員キー（forms.build_shutoku_xml と同じ英語キー）:
  name / name_kana       被保険者氏名 / フリガナ
  insured_number_4 / insured_number_6 / insured_number_cd  被保険者番号
  hire_date              資格取得年月日 (ISO)

高年齢雇用継続給付（korei_keizoku）固有キー:
  benefit_type           給付金の種類（空様式のデフォルトは "1"）
  jurisdiction           管轄区分
  eligibility_date       要件該当日 (ISO。年号欄が無い様式のため
                         年は和暦の年数だけを入れる)
  wage_monthly_75 / wage_monthly_61  賃金月額の75 / 61
  payment_periods        支給対象期間のリスト（最大3件）。各要素は
                         {"year_month": "2026-04", "wage_amount": ...,
                          "reduced_days": ..., "deemed_wage": ...}
  next_application_date  次回支給申請年月日 (ISO)
  wage_notes             その他賃金に関する特記事項（最初の欄）
  remarks                備考欄の備考

育児休業等給付（ikuji_kyugyo）固有キー:
  application_start / application_end  支給申請期間の初日・末日 (ISO)
  childbirth_date        出産年月日 (ISO)
  leave_start_date       育児休業開始年月日 (ISO)
  benefit_end_date       支給終了年月日 (ISO)
  unit_periods           支給単位期間のリスト（最大3件）。各要素は
                         {"start": ISO, "end": ISO, "work_days": ...,
                          "work_hours": ..., "wage_amount": ...}
                         （3件目は最終支給単位期間に入る。末日は
                         様式に年・年号欄が無いため月・日だけを入れる）
  return_date            職場復帰年月日_申請 (ISO)
  wage_notes             その他賃金に関する特記事項1
  remarks                備考欄の備考

どちらの空様式にも生年月日欄は無いため、生年月日は埋めない。
事業所番号は cfg の company から、事業主証明欄・申請欄は cfg の
company / applicant から埋める。
"""

from __future__ import annotations

import ast
import datetime
import re

from .config import dig
from .forms import _fill, _fill_date, _g, _section
from .kousei import normalize_digits
from .wareki import to_wareki

# ---------------------------------------------------------------------------
# 高年齢雇用継続給付（495008680046800460）の空様式XML構造
# ---------------------------------------------------------------------------
KOREI_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<DataRoot>\n'
    '\t<様式ID>495008680046800460</様式ID>\n'
    '\t<様式バージョン>0001</様式バージョン>\n'
    '\t<STYLESHEET>495008680046800460.xsl</STYLESHEET>\n'
    '\t<様式コピー情報>0</様式コピー情報>\n'
    '\t<Doctype>1</Doctype>\n'
    '<A-250073-001_1>\n'
    '\t<帳票種別>14301</帳票種別>\n'
    '\t<氏名/>\n'
    '\t<給付金の種類>1</給付金の種類>\n'
    '\t<事業所番号>\n'
    '\t\t<事業所番号4桁/>\n'
    '\t\t<事業所番号6桁/>\n'
    '\t\t<事業所番号CD/>\n'
    '\t</事業所番号>\n'
    '\t<管轄区分/>\n'
    '\t<被保険者番号>\n'
    '\t\t<被保険者番号4桁/>\n'
    '\t\t<被保険者番号6桁/>\n'
    '\t\t<被保険者番号CD/>\n'
    '\t</被保険者番号>\n'
    '\t<資格取得年月日>\n'
    '\t\t<年号/>\n'
    '\t\t<年/>\n'
    '\t\t<月/>\n'
    '\t\t<日/>\n'
    '\t</資格取得年月日>\n'
    '\t<要件該当日>\n'
    '\t\t<年/>\n'
    '\t\t<月/>\n'
    '\t\t<日/>\n'
    '\t</要件該当日>\n'
    '\t<前回処理年月日>\n'
    '\t\t<年/>\n'
    '\t\t<月/>\n'
    '\t\t<日/>\n'
    '\t</前回処理年月日>\n'
    '\t<賃金月額の75/>\n'
    '\t<賃金月額の61/>\n'
    '\t<被保険者氏名/>\n'
    '\t<被保険者氏名フリガナ/>\n'
    '\t<賃金支払状況>\n'
    '\t\t<賃金支払状況_支給対象年月>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t</賃金支払状況_支給対象年月>\n'
    '\t\t<支給対象年月に支払われた賃金額/>\n'
    '\t\t<賃金の減額のあった日数/>\n'
    '\t\t<みなし賃金額/>\n'
    '\t</賃金支払状況>\n'
    '\t<賃金支払状況>\n'
    '\t\t<賃金支払状況_支給対象年月>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t</賃金支払状況_支給対象年月>\n'
    '\t\t<支給対象年月に支払われた賃金額/>\n'
    '\t\t<賃金の減額のあった日数/>\n'
    '\t\t<みなし賃金額/>\n'
    '\t</賃金支払状況>\n'
    '\t<賃金支払状況>\n'
    '\t\t<賃金支払状況_支給対象年月>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t</賃金支払状況_支給対象年月>\n'
    '\t\t<支給対象年月に支払われた賃金額/>\n'
    '\t\t<賃金の減額のあった日数/>\n'
    '\t\t<みなし賃金額/>\n'
    '\t</賃金支払状況>\n'
    '\t<未支給区分/>\n'
    '\t<出力区分/>\n'
    '\t<次回支給申請年月日>\n'
    '\t\t<年号>令和</年号>\n'
    '\t\t<年/>\n'
    '\t\t<月/>\n'
    '\t\t<日/>\n'
    '\t</次回支給申請年月日>\n'
    '\t<その他賃金に関する特記事項/>\n'
    '\t<その他賃金に関する特記事項/>\n'
    '\t<その他賃金に関する特記事項/>\n'
    '\t<事業主証明欄>\n'
    '\t\t<事業主証明年月日>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</事業主証明年月日>\n'
    '\t\t<事業所名_所在地/>\n'
    '\t\t<事業所_電話番号>\n'
    '\t\t\t<市外局番/>\n'
    '\t\t\t<市内局番/>\n'
    '\t\t\t<加入者番号/>\n'
    '\t\t</事業所_電話番号>\n'
    '\t\t<事業主氏名/>\n'
    '\t</事業主証明欄>\n'
    '\t<申請欄>\n'
    '\t\t<申請年月日>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</申請年月日>\n'
    '\t\t<あて先/>\n'
    '\t\t<申請者氏名/>\n'
    '\t</申請欄>\n'
    '\t<社会保険労務士記載欄>\n'
    '\t\t<作成年月日_提出代行者_事務代理者/>\n'
    '\t\t<社会保険労務士_氏名/>\n'
    '\t\t<電話番号>\n'
    '\t\t\t<市外局番/>\n'
    '\t\t\t<市内局番/>\n'
    '\t\t\t<加入者番号/>\n'
    '\t\t</電話番号>\n'
    '\t</社会保険労務士記載欄>\n'
    '\t<備考欄>\n'
    '\t\t<賃金締切日/>\n'
    '\t\t<賃金支払日_当翌月/>\n'
    '\t\t<賃金支払日/>\n'
    '\t\t<賃金形態/>\n'
    '\t\t<賃金形態_その他/>\n'
    '\t\t<所定労働日数/>\n'
    '\t\t<所定労働日数/>\n'
    '\t\t<所定労働日数/>\n'
    '\t\t<通勤手当有無/>\n'
    '\t\t<通勤手当の期間/>\n'
    '\t\t<通勤手当の期間_その他/>\n'
    '\t\t<備考/>\n'
    '\t</備考欄>\n'
    '\t<支給決定年月日>\n'
    '\t\t<年号>令和</年号>\n'
    '\t\t<年/>\n'
    '\t\t<月/>\n'
    '\t\t<日/>\n'
    '\t</支給決定年月日>\n'
    '\t<公文書XML返戻希望の有無/>\n'
    '\t<申請者用自由入力欄/>\n'
    '\t<Xmit>0</Xmit>\n'
    '</A-250073-001_1>\n'
    '</DataRoot>\n'
)

# ---------------------------------------------------------------------------
# 育児休業等給付（495008680231802310）の空様式XML構造
# ---------------------------------------------------------------------------
IKUJI_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<DataRoot>\n'
    '  <様式ID>495008680231802310</様式ID>\n'
    '  <様式バージョン>0001</様式バージョン>\n'
    '  <STYLESHEET>495008680231802310.xsl</STYLESHEET>\n'
    '  <様式コピー情報>0</様式コピー情報>\n'
    '  <Doctype>1</Doctype>\n'
    '    <A-250075-008_1>\n'
    '      <帳票種別>12406</帳票種別>\n'
    '      <支給申請期間>\n'
    '        <支給申請期間_初日>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給申請期間_初日>\n'
    '        <支給申請期間_末日>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給申請期間_末日>\n'
    '      </支給申請期間>\n'
    '      <氏名/>\n'
    '      <被保険者番号>\n'
    '        <被保険者番号4桁/>\n'
    '        <被保険者番号6桁/>\n'
    '        <被保険者番号CD/>\n'
    '      </被保険者番号>\n'
    '      <資格取得年月日>\n'
    '        <年号>平成</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </資格取得年月日>\n'
    '      <育児休業開始年月日>\n'
    '        <年号>令和</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </育児休業開始年月日>\n'
    '      <事業所番号>\n'
    '        <事業所番号4桁/>\n'
    '        <事業所番号6桁/>\n'
    '        <事業所番号CD/>\n'
    '      </事業所番号>\n'
    '      <管轄区分/>\n'
    '      <支給終了年月日>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </支給終了年月日>\n'
    '      <出産年月日>\n'
    '        <年号>令和</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </出産年月日>\n'
    '      <前回処理年月日>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </前回処理年月日>\n'
    '      <被保険者氏名/>\n'
    '      <被保険者氏名フリガナ/>\n'
    '      <支給単位期間1>\n'
    '        <支給単位期間1_初日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間1_初日>\n'
    '        <支給単位期間1_末日>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間1_末日>\n'
    '      </支給単位期間1>\n'
    '      <就業日数1/>\n'
    '      <就業時間1/>\n'
    '      <支払われた賃金額1/>\n'
    '      <支給単位期間2>\n'
    '        <支給単位期間2_初日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間2_初日>\n'
    '        <支給単位期間2_末日>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間2_末日>\n'
    '      </支給単位期間2>\n'
    '      <就業日数2/>\n'
    '      <就業時間2/>\n'
    '      <支払われた賃金額2/>\n'
    '      <最終支給単位期間>\n'
    '        <支給単位期間3_初日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間3_初日>\n'
    '        <支給単位期間3_末日>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </支給単位期間3_末日>\n'
    '      </最終支給単位期間>\n'
    '      <就業日数3/>\n'
    '      <就業時間3/>\n'
    '      <支払われた賃金額3/>\n'
    '      <職場復帰年月日_申請>\n'
    '        <年号>令和</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </職場復帰年月日_申請>\n'
    '      <支給対象期間延長事由_期間>\n'
    '        <事由/>\n'
    '        <延長期間_初日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </延長期間_初日>\n'
    '        <延長期間_末日>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </延長期間_末日>\n'
    '      </支給対象期間延長事由_期間>\n'
    '      <パパママ育休プラス制度活用/>\n'
    '      <配偶者の被保険者番号>\n'
    '        <被保険者番号4桁/>\n'
    '        <被保険者番号6桁/>\n'
    '        <被保険者番号CD/>\n'
    '      </配偶者の被保険者番号>\n'
    '      <次回_職場復帰_給付金支給申請年月日>\n'
    '        <年号>令和</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </次回_職場復帰_給付金支給申請年月日>\n'
    '      <延長等否認/>\n'
    '      <未支給区分/>\n'
    '      <その他賃金に関する特記事項1/>\n'
    '      <その他賃金に関する特記事項2/>\n'
    '      <事業主証明欄>\n'
    '        <事業主証明年月日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </事業主証明年月日>\n'
    '        <事業所名_所在地/>\n'
    '        <事業所_電話番号>\n'
    '          <市外局番/>\n'
    '          <市内局番/>\n'
    '          <加入者番号/>\n'
    '        </事業所_電話番号>\n'
    '        <事業主氏名/>\n'
    '      </事業主証明欄>\n'
    '      <申請欄>\n'
    '        <申請年月日>\n'
    '          <年号>令和</年号>\n'
    '          <年/>\n'
    '          <月/>\n'
    '          <日/>\n'
    '        </申請年月日>\n'
    '        <あて先/>\n'
    '        <申請者氏名/>\n'
    '      </申請欄>\n'
    '      <社会保険労務士記載欄>\n'
    '        <作成年月日_提出代行者_事務代理者/>\n'
    '        <社会保険労務士_氏名/>\n'
    '        <電話番号>\n'
    '          <市外局番/>\n'
    '          <市内局番/>\n'
    '          <加入者番号/>\n'
    '        </電話番号>\n'
    '      </社会保険労務士記載欄>\n'
    '      <備考欄>\n'
    '        <賃金締切日/>\n'
    '        <賃金支払日_当翌月/>\n'
    '        <賃金支払日/>\n'
    '        <通勤手当の有無/>\n'
    '        <通勤手当の期間/>\n'
    '        <通勤手当の期間_その他/>\n'
    '        <雇用期間>\n'
    '          <雇用期間の定め/>\n'
    '          <雇用期間_終了>\n'
    '            <年号>令和</年号>\n'
    '            <年/>\n'
    '            <月/>\n'
    '            <日/>\n'
    '          </雇用期間_終了>\n'
    '        </雇用期間>\n'
    '        <備考/>\n'
    '      </備考欄>\n'
    '      <支給決定年月日>\n'
    '        <年号>令和</年号>\n'
    '        <年/>\n'
    '        <月/>\n'
    '        <日/>\n'
    '      </支給決定年月日>\n'
    '      <公文書XML返戻希望の有無/>\n'
    '      <申請者用自由入力欄/>\n'
    '      <Xmit>0</Xmit>\n'
    '    </A-250075-008_1>\n'
    '</DataRoot>\n'
)


def _as_dict_list(value) -> list:
    """リストを受け取る。従業員ローダーが値を文字列化した場合は戻す。"""
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip().startswith("["):
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return []
        if isinstance(parsed, list):
            return parsed
    return []


def _section_nth(xml: str, tag: str, nth: int, fn) -> str:
    """`<tag>...</tag>` の nth 番目（0始まり）のブロックだけを差し替える。"""
    pat = re.compile(
        r"<" + re.escape(tag) + r">.*?</" + re.escape(tag) + r">", re.DOTALL
    )
    matches = list(pat.finditer(xml))
    if nth >= len(matches):
        return xml
    m = matches[nth]
    return xml[: m.start()] + fn(m.group(0)) + xml[m.end() :]


def _fill_date_noera(xml: str, section_tag: str, iso_date: str | None) -> str:
    """年号欄が無い日付セクションに、和暦の年・月・日だけを入れる。"""
    if not iso_date:
        return xml
    _era, y, mo, d = to_wareki(iso_date)

    def fix(block: str) -> str:
        block = _fill(block, "年", y)
        block = _fill(block, "月", mo)
        block = _fill(block, "日", d)
        return block

    return _section(xml, section_tag, fix)


def _fill_year_month(xml: str, section_tag: str, year_month: str | None) -> str:
    """年月セクション（年号/年/月）を和暦で埋める。year_month は "YYYY-MM"。

    支給単位期間の末日のように月・日しか欄が無い場合は月だけが入る。
    """
    if not year_month:
        return xml
    parts = str(year_month).split("-")
    if len(parts) < 2:
        return xml
    era, y, mo, _d = to_wareki(f"{parts[0]}-{parts[1]}-01")

    def fix(block: str) -> str:
        block = _fill(block, "年号", era)
        block = _fill(block, "年", y)
        block = _fill(block, "月", mo)
        return block

    return _section(xml, section_tag, fix)


def _fill_month_day(xml: str, section_tag: str, iso_date: str | None) -> str:
    """月・日だけのセクション（支給単位期間の末日など）を埋める。"""
    if not iso_date:
        return xml
    _era, _y, mo, d = to_wareki(iso_date)

    def fix(block: str) -> str:
        block = _fill(block, "月", mo)
        block = _fill(block, "日", d)
        return block

    return _section(xml, section_tag, fix)


def _fill_insured_number(xml: str, emp: dict) -> str:
    return _section(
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


def _fill_office_number(xml: str, cfg: dict) -> str:
    return _section(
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


def _fill_proof_and_application(xml: str, emp: dict, cfg: dict, filing_date) -> str:
    """事業主証明欄と申請欄（高年齢・育児で共通の構造）を埋める。"""

    def fix_proof(block: str) -> str:
        block = _fill_date(block, "事業主証明年月日", filing_date.isoformat())
        office = dig(cfg, "company", "office_name")
        address = dig(cfg, "company", "employer_address")
        block = _fill(
            block, "事業所名_所在地", f"{office}　{address}" if office else address
        )
        block = _section(
            block,
            "事業所_電話番号",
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
        block = _fill(block, "事業主氏名", dig(cfg, "company", "employer_name"))
        return block

    xml = _section(xml, "事業主証明欄", fix_proof)

    def fix_application(block: str) -> str:
        block = _fill_date(block, "申請年月日", filing_date.isoformat())
        block = _fill(block, "申請者氏名", _g(emp, "name"))
        return block

    xml = _section(xml, "申請欄", fix_application)
    xml = _fill(xml, "あて先", dig(cfg, "company", "addressee"))
    return xml


def build_korei_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """高年齢雇用継続給付支給申請書の様式データXMLを生成する。"""
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = KOREI_BLANK_XML

    xml = _fill(xml, "給付金の種類", _g(emp, "benefit_type"))
    xml = _fill_office_number(xml, cfg)
    xml = _fill(xml, "管轄区分", _g(emp, "jurisdiction"))
    xml = _fill_insured_number(xml, emp)
    xml = _fill_date(xml, "資格取得年月日", _g(emp, "hire_date") or None)
    xml = _fill_date_noera(xml, "要件該当日", _g(emp, "eligibility_date") or None)
    xml = _fill(xml, "賃金月額の75", normalize_digits(_g(emp, "wage_monthly_75")))
    xml = _fill(xml, "賃金月額の61", normalize_digits(_g(emp, "wage_monthly_61")))
    xml = _fill(xml, "被保険者氏名", _g(emp, "name"))
    xml = _fill(xml, "被保険者氏名フリガナ", _g(emp, "name_kana"))

    periods = _as_dict_list(emp.get("payment_periods"))
    if periods:
        for i, period in enumerate(periods[:3]):
            if not isinstance(period, dict):
                continue

            def fix_period(block: str, period=period) -> str:
                block = _fill_year_month(
                    block,
                    "賃金支払状況_支給対象年月",
                    str(period.get("year_month") or "") or None,
                )
                block = _fill(
                    block,
                    "支給対象年月に支払われた賃金額",
                    normalize_digits(str(period.get("wage_amount") or "")),
                )
                block = _fill(
                    block,
                    "賃金の減額のあった日数",
                    normalize_digits(str(period.get("reduced_days") or "")),
                )
                block = _fill(
                    block,
                    "みなし賃金額",
                    normalize_digits(str(period.get("deemed_wage") or "")),
                )
                return block

            xml = _section_nth(xml, "賃金支払状況", i, fix_period)

    xml = _fill_date(
        xml, "次回支給申請年月日", _g(emp, "next_application_date") or None
    )
    xml = _fill(xml, "その他賃金に関する特記事項", _g(emp, "wage_notes"))
    xml = _fill_proof_and_application(xml, emp, cfg, filing_date)
    # 備考欄の中の備考だけを対象にする（同名タグが他に無い様式）
    xml = _section(
        xml, "備考欄", lambda b: _fill(b, "備考", _g(emp, "remarks"))
    )
    return xml


def build_ikuji_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """育児休業給付金／出生後休業支援給付金支給申請書の様式XMLを生成する。"""
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = IKUJI_BLANK_XML

    def fix_application_period(block: str) -> str:
        block = _fill_date_noera(
            block, "支給申請期間_初日", _g(emp, "application_start") or None
        )
        block = _fill_date_noera(
            block, "支給申請期間_末日", _g(emp, "application_end") or None
        )
        return block

    xml = _section(xml, "支給申請期間", fix_application_period)
    xml = _fill_insured_number(xml, emp)
    xml = _fill_date(xml, "資格取得年月日", _g(emp, "hire_date") or None)
    xml = _fill_date(xml, "育児休業開始年月日", _g(emp, "leave_start_date") or None)
    xml = _fill_office_number(xml, cfg)
    xml = _fill(xml, "管轄区分", _g(emp, "jurisdiction"))
    xml = _fill_date_noera(xml, "支給終了年月日", _g(emp, "benefit_end_date") or None)
    xml = _fill_date(xml, "出産年月日", _g(emp, "childbirth_date") or None)
    xml = _fill(xml, "被保険者氏名", _g(emp, "name"))
    xml = _fill(xml, "被保険者氏名フリガナ", _g(emp, "name_kana"))

    units = _as_dict_list(emp.get("unit_periods"))
    if units:
        for i, unit in enumerate(units[:3]):
            if not isinstance(unit, dict):
                continue
            start = str(unit.get("start") or "") or None
            end = str(unit.get("end") or "") or None
            if i < 2:
                section_tag = f"支給単位期間{i + 1}"
                first_tag = f"支給単位期間{i + 1}_初日"
                last_tag = f"支給単位期間{i + 1}_末日"
            else:
                section_tag = "最終支給単位期間"
                first_tag = "支給単位期間3_初日"
                last_tag = "支給単位期間3_末日"

            def fix_unit(block: str, first_tag=first_tag, last_tag=last_tag,
                         start=start, end=end) -> str:
                block = _fill_date(block, first_tag, start)
                block = _fill_month_day(block, last_tag, end)
                return block

            xml = _section(xml, section_tag, fix_unit)
            xml = _fill(xml, f"就業日数{i + 1}", str(unit.get("work_days") or ""))
            xml = _fill(xml, f"就業時間{i + 1}", str(unit.get("work_hours") or ""))
            xml = _fill(
                xml,
                f"支払われた賃金額{i + 1}",
                normalize_digits(str(unit.get("wage_amount") or "")),
            )

    xml = _fill_date(xml, "職場復帰年月日_申請", _g(emp, "return_date") or None)
    xml = _fill(xml, "その他賃金に関する特記事項1", _g(emp, "wage_notes"))
    xml = _fill_proof_and_application(xml, emp, cfg, filing_date)
    xml = _section(
        xml, "備考欄", lambda b: _fill(b, "備考", _g(emp, "remarks"))
    )
    return xml
