"""日本年金機構 CSV添付方式（届書総括票シェル）の様式データXML生成。

対象は4手続き。いずれも様式 A-330545-001_1 の共通テンプレートで、
様式XML自体は事業所情報と届書数だけを持つ「シェル」であり、
個人別データは本来CSVファイル側に乗る:
- 報酬月額算定基礎届（CSV添付方式） data_id 495013521051030860
- 報酬月額変更届（CSV添付方式） data_id 495013521052030860
- 賞与支払届（CSV添付方式） data_id 495013521053030860
- 被扶養者（異動）届・第3号関係届（CSV添付方式） data_id 495013521054030860

4様式の空様式XMLは、様式ID/STYLESHEET を除いてバイト単位で同一
（2026-11-28 収集の実ZIP4件で照合済み）。値が入っているのは
様式ID・様式バージョン・様式コピー情報・Doctype・Xmit の
構造デフォルトのみで、個人情報・会社情報は一切含まれていない。

CSVの配置・レイアウトについての調査結果（2026-11-28 収集資料）:
- 空の書き出しZIPにはCSVファイル自体が含まれておらず、添付用
  フォルダも無い（各手続きとも単一フォルダ構成）。
- 様式の XSL（約214KB）・check.xml・schema.xsd・tagmapping.xml・
  共通部ファイル・kousei.xml のいずれにも "CSV" / "csv" / ".csv"
  の文字列は1件も無い。XSL にある「添付」への言及は、シェルの
  添付書類フラグ（郵送/電子/なし）の描画だけである。
- check.xml の項目はシェルの様式項目だけで、CSVのファイル名・
  配置先・レイアウトを定義する情報は無い。
【CSVの仕様・配置（公式仕様書で確定）】
CSVの公式レイアウトは日本年金機構『届書作成仕様書』第17.0版 第4章
にあり、csv_nenkin.py がその転記実装である（ファイル名 SHFD0006.CSV
固定・ヘッダ行なし）。配置は仕様のとおり申請データZIPには入れず、
シェルZIPと並べて出力し、電子添付書類としてアプリで添付する。
上の2026-11-28調査で様式側資料にCSVの痕跡が無かったのは、CSVが
様式XMLの外側の成果物であるためと整合する。

日付の年について: シェルの作成年月日・提出年月日には年号タグが
無い。以前は西暦下2桁を入れていたが、公式仕様の日付表現
（元号＋和暦）と forms_kenpo で確認した規約（元号タグの無い年は
和暦年）に合わせ、和暦年で埋めるよう改めた。check.xml の
「年は整数部2桁以内・1〜99」制約にも和暦年は収まる。
アプリでの往復確認は未実施（モジュール利用上の未確定点）。
"""

from __future__ import annotations

import datetime

from .config import dig
from .forms import _fill, _section
from .kousei import normalize_digits, split_postal_code
from .wareki import to_wareki

# 個人別CSV（SHFD0006.CSV）の公式レイアウト実装は csv_nenkin.py が正本。
# 本モジュールの様式XMLは「殻」であり、実データはCSV側に乗る。
from .csv_nenkin import (  # noqa: E402,F401
    CSV_FILENAME as NENKIN_CSV_FILENAME,
    GEKKAN_FIELDS,
    HIFUYOSHA_FIELDS,
    SANTEI_FIELDS,
    SHOYO_FIELDS,
    build_gekkan_csv,
    build_hifuyosha_csv,
    build_nenkin_csv_file,
    build_santei_csv,
    build_shoyo_csv,
)

# ---------------------------------------------------------------------------
# CSV添付方式シェル（A-330545-001_1）の空様式XML構造
# 公式アプリ v3.1.0 が書き出した空の申請データから構造だけを転記したもの。
# 4手続きで共通であり、異なるのは様式ID（= STYLESHEET名）だけ。
# ---------------------------------------------------------------------------


def _blank_xml(data_id: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<DataRoot>\n"
        f"\t<様式ID>{data_id}</様式ID>\n"
        "\t<様式バージョン>1</様式バージョン>\n"
        f"\t<STYLESHEET>{data_id}.xsl</STYLESHEET>\n"
        "\t<様式コピー情報>0</様式コピー情報>\n"
        "\t<Doctype>1</Doctype>\n"
        "\t<A-330545-001_1>\n"
        "\t\t<識別情報x提出元ID/>\n"
        "\t\t<識別情報x通番/>\n"
        "\t\t<作成年月日>\n"
        "\t\t\t<年/>\n"
        "\t\t\t<月/>\n"
        "\t\t\t<日/>\n"
        "\t\t</作成年月日>\n"
        "\t\t<事業所整理記号x都道府県コード/>\n"
        "\t\t<事業所整理記号x郡市区記号/>\n"
        "\t\t<事業所整理記号x事業所記号/>\n"
        "\t\t<事業所番号/>\n"
        "\t\t<届書総件数x資格取得届70歳以上被用者該当届/>\n"
        "\t\t<届書数x被扶養者異動国年3号被保険者関係届/>\n"
        "\t\t<届書数x資格喪失届70歳以上被用者不該当届/>\n"
        "\t\t<届書数x月額変更届70歳以上被用者月額変更届/>\n"
        "\t\t<届書数x算定基礎届70歳以上被用者算定基礎届/>\n"
        "\t\t<届書数x賞与支払届70歳以上被用者賞与支払届/>\n"
        "\t\t<届書数x育児休業等取得者申出書終了届/>\n"
        "\t\t<届書数x産前産後休業取得者申出書変更届/>\n"
        "\t\t<届書総件数x届書合計/>\n"
        "\t\t<届書総件数x国年x国民年金第3号被保険者関係届/>\n"
        "\t\t<届書総件数x国年x届書合計/>\n"
        "\t\t<備考/>\n"
        "\t\t<事業所所在地x郵便番号x親番号/>\n"
        "\t\t<事業所所在地x郵便番号x子番号/>\n"
        "\t\t<事業所所在地/>\n"
        "\t\t<事業所名称/>\n"
        "\t\t<事業主氏名/>\n"
        "\t\t<電話番号>\n"
        "\t\t\t<市外局番/>\n"
        "\t\t\t<局番/>\n"
        "\t\t\t<番号/>\n"
        "\t\t</電話番号>\n"
        "\t\t<提出年月日>\n"
        "\t\t\t<年/>\n"
        "\t\t\t<月/>\n"
        "\t\t\t<日/>\n"
        "\t\t</提出年月日>\n"
        "\t\t<社会保険労務士の提出代行者名/>\n"
        "\t\t<通知書希望形式/>\n"
        "\t\t<添付書類>\n"
        "\t\t\t<郵送/>\n"
        "\t\t\t<電子/>\n"
        "\t\t\t<なし/>\n"
        "\t\t</添付書類>\n"
        "\t\t<Xmit>0</Xmit>\n"
        "\t</A-330545-001_1>\n"
        "</DataRoot>\n"
    )


SANTEI_BLANK_XML = _blank_xml("495013521051030860")
GEKKAN_HENKO_BLANK_XML = _blank_xml("495013521052030860")
SHOYO_BLANK_XML = _blank_xml("495013521053030860")
HIFUYOSHA_BLANK_XML = _blank_xml("495013521054030860")

# 手続きごとの「届書数」カウンタタグ（自手続き分だけを人数で埋める。
# 他手続きのカウンタ・国年総件数は空様式のまま空にしておく）
SANTEI_COUNTER_TAG = "届書数x算定基礎届70歳以上被用者算定基礎届"
GEKKAN_HENKO_COUNTER_TAG = "届書数x月額変更届70歳以上被用者月額変更届"
SHOYO_COUNTER_TAG = "届書数x賞与支払届70歳以上被用者賞与支払届"
HIFUYOSHA_COUNTER_TAG = "届書数x被扶養者異動国年3号被保険者関係届"
TOTAL_COUNTER_TAG = "届書総件数x届書合計"


def _fill_shell_date(xml: str, section_tag: str, d: datetime.date) -> str:
    """年号タグの無い日付セクションを和暦年で埋める。

    以前は西暦の下2桁を入れていたが誤り。年金CSV方式の公式仕様
    （届書作成仕様書 第17.0版）では日付は元号＋和暦で表すのが原則で、
    本リポジトリの健保・厚年単記様式（forms_kenpo）でも、元号タグの
    無い「年」は和暦年で埋める規約が check.xml / XSL から確認できて
    いる。check.xml の「年は整数部2桁以内・1〜99」制約にも和暦年は
    収まる。CSVレコード側の日付は元号コード＋和暦6桁（YYMMDD）で
    csv_nenkin.py が設定する。
    """
    _era, wareki_year, month, day = to_wareki(d.isoformat())

    def fix(block: str) -> str:
        block = _fill(block, "年", wareki_year)
        block = _fill(block, "月", month)
        block = _fill(block, "日", day)
        return block

    return _section(xml, section_tag, fix)


def _build_shell_xml(
    blank: str,
    counter_tag: str,
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None,
) -> str:
    """CSV添付方式シェルに共通する項目を設定と人数で埋める。

    事業所整理記号・事業所番号は年金専用の設定キー（company 節の
    pension_code_pref / pension_code_city / pension_code_office /
    pension_office_number）から読む。未設定なら空のままにする。
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = blank

    # --- 作成年月日・提出年月日 ---
    xml = _fill_shell_date(xml, "作成年月日", filing_date)
    xml = _fill_shell_date(xml, "提出年月日", filing_date)

    # --- 事業所整理記号・事業所番号（年金専用キー、未設定なら空） ---
    # 都道府県コードと事業所番号は数字のみの項目として正規化する。
    # 郡市区記号・事業所記号は数字以外を含み得るためそのまま書く
    # （forms_kenpo と同じ判断）。
    xml = _fill(
        xml,
        "事業所整理記号x都道府県コード",
        normalize_digits(dig(cfg, "company", "pension_code_pref")),
    )
    xml = _fill(
        xml,
        "事業所整理記号x郡市区記号",
        dig(cfg, "company", "pension_code_city"),
    )
    xml = _fill(
        xml,
        "事業所整理記号x事業所記号",
        dig(cfg, "company", "pension_code_office"),
    )
    xml = _fill(
        xml,
        "事業所番号",
        normalize_digits(dig(cfg, "company", "pension_office_number")),
    )

    # --- 届書数（自手続き分と合計のみ。他は空様式のまま） ---
    count = str(len(employees))
    xml = _fill(xml, counter_tag, count)
    xml = _fill(xml, TOTAL_COUNTER_TAG, count)

    # --- 事業所所在地・名称・事業主・電話番号（設定から） ---
    postal = (
        dig(cfg, "company", "office_postal_code")
        or dig(cfg, "company", "postal_code")
        or dig(cfg, "applicant", "postal_code")
    )
    head, tail = split_postal_code(postal)
    xml = _fill(xml, "事業所所在地x郵便番号x親番号", head)
    xml = _fill(xml, "事業所所在地x郵便番号x子番号", tail)
    xml = _fill(
        xml,
        "事業所所在地",
        dig(cfg, "company", "office_address")
        or dig(cfg, "company", "employer_address")
        or dig(cfg, "applicant", "address"),
    )
    xml = _fill(xml, "事業所名称", dig(cfg, "company", "office_name"))
    xml = _fill(xml, "事業主氏名", dig(cfg, "company", "employer_name"))
    xml = _section(
        xml,
        "電話番号",
        lambda b: _fill(
            _fill(
                _fill(
                    b, "市外局番", normalize_digits(dig(cfg, "company", "phone_area"))
                ),
                "局番",
                normalize_digits(dig(cfg, "company", "phone_city")),
            ),
            "番号",
            normalize_digits(dig(cfg, "company", "phone_subscriber")),
        ),
    )
    # 添付書類フラグ・社会保険労務士名・通知書希望形式は、CSVの配置が
    # 未確定で設定にも対応項目が無いため、空様式のまま空にしておく。
    return xml


def build_santei_xml(
    employees: list[dict], cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """報酬月額算定基礎届（CSV添付方式）のシェルXMLを生成する。

    employees: 全従業員の list[dict]（届書数 = len(employees)）
    cfg: load_config() の設定 dict
    filing_date: 作成年月日・提出年月日（省略時は今日）
    """
    return _build_shell_xml(
        SANTEI_BLANK_XML, SANTEI_COUNTER_TAG, employees, cfg, filing_date
    )


def build_gekkan_henko_xml(
    employees: list[dict], cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """報酬月額変更届（CSV添付方式）のシェルXMLを生成する。引数は算定基礎届と同じ。"""
    return _build_shell_xml(
        GEKKAN_HENKO_BLANK_XML,
        GEKKAN_HENKO_COUNTER_TAG,
        employees,
        cfg,
        filing_date,
    )


def build_shoyo_xml(
    employees: list[dict], cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """賞与支払届（CSV添付方式）のシェルXMLを生成する。引数は算定基礎届と同じ。"""
    return _build_shell_xml(
        SHOYO_BLANK_XML, SHOYO_COUNTER_TAG, employees, cfg, filing_date
    )


def build_hifuyosha_xml(
    employees: list[dict], cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """被扶養者（異動）届・第3号関係届（CSV添付方式）のシェルXMLを生成する。

    引数は算定基礎届と同じ。国年の総件数タグ
    （届書総件数x国年x国民年金第3号被保険者関係届／同x届書合計）は
    健保分との内訳が資料から確定できないため、空様式のまま空にする。
    """
    return _build_shell_xml(
        HIFUYOSHA_BLANK_XML, HIFUYOSHA_COUNTER_TAG, employees, cfg, filing_date
    )
