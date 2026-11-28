"""連記式（CSV形式届書総括票）の様式データXML生成。

対象は2手続きの総括票F01:
  - 雇用保険被保険者資格取得届（連記式）       data_id 495008680070800700
  - 雇用保険被保険者資格喪失届（連記式・離職票あり） data_id 495008680072800720

総括票は事業所情報と届出件数だけを持つ様式で、個人別データは
本来CSV側に乗る。空様式XML（構造デフォルトのみで個人情報を含まない）
の構造を雛形として保持し、設定ファイルと人数で各項目を埋める。

【CSVの配置・レイアウトは収集資料からは未確定（2026-11-28 調査）】
  - 空の書き出しZIPにはCSVファイル自体が含まれていない。
  - F01の XSL / check.xml を精査しても、CSVのファイル名・添付先・
    拡張子への言及は無い（"CSV" の出現は様式名
    「CSV形式届書総括票」とルート要素名のみ。check.xml の項目は
    総括票の様式項目だけ）。
  - T01/T02（添付フォルダ）の kousei<タイムスタンプ>.xml には
    添付書類属性情報のセクション自体が存在せず、添付ファイル名の
    メタデータも無い（F01側にある申請書属性情報に相当するものが無い）。
  - 共通部 check.xml にある「添付書類の名称」は kousei 共通仕様の
    汎用項目で、CSVの配置を示すものではない。
よって本モジュールは総括票のみをZIP生成に組み込み、CSVの配置は
推測でZIPに入れない（レジストリの extra_builder は未設定）。
build_shutoku_renki_csv / build_soshitsu_renki_csv は、個人別データを
単票様式の項目に倣った列でCSV化する参考実装であり、公式の
CSVレイアウトではない。公式レイアウトが実物で確認できたら、
配置先フォルダ・ファイル名とあわせて extra_builder に配線すること。
"""

from __future__ import annotations

import csv
import datetime
import io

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
# 個人別CSV（参考実装 — 公式レイアウトではない。モジュール冒頭の注記参照）
# 列は単票様式（取得届 / 喪失届F01）の項目に倣う。ZIPには組み込まない。
# ---------------------------------------------------------------------------

SHUTOKU_CSV_COLUMNS = [
    ("個人番号", ("my_number",)),
    ("被保険者番号4桁", ("insured_number_4",)),
    ("被保険者番号6桁", ("insured_number_6",)),
    ("被保険者番号CD", ("insured_number_cd",)),
    ("取得区分", ("acquisition_type",)),
    ("被保険者氏名", ("name",)),
    ("被保険者氏名フリガナ", ("name_kana",)),
    ("性別", ("sex",)),
    ("生年月日", ("birth_date",)),
    ("被保険者となったことの原因", ("cause",)),
    ("賃金支払態様", ("wage_type",)),
    ("賃金月額", ("wage_monthly",)),
    ("資格取得年月日", ("hire_date",)),
    ("雇用形態", ("employment_type",)),
    ("職種", ("occupation",)),
    ("就職経路", ("route",)),
    ("一週間の所定労働時間_時間", ("work_hours_h",)),
    ("一週間の所定労働時間_分", ("work_hours_m",)),
    ("契約期間の定め", ("contract_fixed",)),
    ("契約期間開始", ("contract_start",)),
    ("契約期間終了", ("contract_end",)),
    ("契約更新条項有無", ("contract_renewal",)),
    ("備考", ("remarks",)),
    ("被保険者氏名ローマ字", ("name_romaji",)),
    ("在留カード番号", ("residence_card_number",)),
    ("在留期間", ("residence_expiry",)),
    ("国籍_地域", ("nationality",)),
    ("在留資格", ("residence_status",)),
    ("資格外活動許可の有無", ("qualified_activity",)),
    ("派遣_請負就労区分", ("dispatch_type",)),
]

SOSHITSU_CSV_COLUMNS = [
    ("個人番号", ("my_number",)),
    ("被保険者番号4桁", ("insured_number_4",)),
    ("被保険者番号6桁", ("insured_number_6",)),
    ("被保険者番号CD", ("insured_number_cd",)),
    ("被保険者氏名", ("name",)),
    ("被保険者氏名フリガナ", ("name_kana",)),
    ("性別", ("sex",)),
    ("生年月日", ("birth_date",)),
    ("資格取得年月日", ("hire_date", "acquisition_date")),
    ("離職年月日", ("separation_date", "leave_date", "離職年月日")),
    ("喪失原因", ("loss_cause", "soshitsu_cause", "喪失原因")),
    ("離職票交付希望", ("rishoku_request", "離職票交付希望")),
    ("所定労働時間_時間", ("work_hours_h",)),
    ("所定労働時間_分", ("work_hours_m",)),
    ("補充採用予定の有無", ("replacement_plan", "補充採用予定の有無")),
    ("雇用形態", ("employment_type",)),
    ("住所又は居所", ("address",)),
    ("被保険者でなくなったことの原因", ("cause_detail", "被保険者でなくなったことの原因")),
    ("備考", ("remarks",)),
    ("被保険者氏名ローマ字", ("name_romaji",)),
    ("在留カード番号", ("residence_card_number",)),
    ("在留期間", ("residence_expiry",)),
    ("国籍_地域", ("nationality",)),
    ("在留資格", ("residence_status",)),
    ("派遣_請負就労区分", ("dispatch_type",)),
]


def build_renki_csv(employees, cfg, columns):
    """個人別データをCSVバイト列にする（参考実装。cfg は将来の拡張用に受ける）。

    公式CSVレイアウトが未確定のため、ZIP生成には組み込まれていない。
    """
    _ = cfg
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow([h for h, _ in columns])
    for emp in employees:
        row = []
        for _header, keys in columns:
            value = ""
            for k in keys:
                v = emp.get(k, "")
                if v is not None and str(v) != "":
                    value = str(v)
                    break
            row.append(value)
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def build_shutoku_renki_csv(employees, cfg):
    """取得届（連記式）の個人別CSV（参考実装・公式レイアウトではない）。"""
    return build_renki_csv(employees, cfg, SHUTOKU_CSV_COLUMNS)


def build_soshitsu_renki_csv(employees, cfg):
    """喪失届（連記式）の個人別CSV（参考実装・公式レイアウトではない）。"""
    return build_renki_csv(employees, cfg, SOSHITSU_CSV_COLUMNS)
