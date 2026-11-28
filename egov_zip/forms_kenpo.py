"""健康保険・厚生年金保険（単記用）様式データXMLの生成。

資格取得届（495013521044030857）・資格喪失届（495013521047030859）は、
公式アプリが書き出す空の様式XML（構造デフォルトのみで個人情報を
含まない）の構造を雛形として保持し、従業員データと会社設定で
各項目を埋める方式を取る（forms.py の取得届と同じ方式）。

年金系様式の日付の約束（空様式・check.xml・XSL で確認したもの）:
- 様式バージョンは "1"（雇用保険系の "0001" とは異なる）。
- 提出年月日は元号タグを持たないが、年は check.xml 上 1〜99 の
  2桁までで、西暦4桁は入らない。和暦年（現在の提出は令和）で埋める。
- 生年月日・取得該当年月日・喪失年月日・退職年月日などは
  元号コード＋和暦年で埋める。元号コードは XSL の表示分岐から
  明治=1 / 大正=3 / 昭和=5 / 平成=7 / 令和=9（空様式の生年月日の
  デフォルト "5" は昭和）。
- 項目名は様式自身のタグ名（P1_ プレフィックス付き）を使う。

設定ファイル (config) から取る事業所情報のキー（company 配下）:
- office_name: 事業所名称 / employer_address: 事業所所在地
- employer_name: 事業主氏名
- phone_area / phone_city / phone_subscriber: 電話番号（市外局番/局番/番号）
- office_postal_code: 事業所所在地の郵便番号（任意。親/子番号に分割）
- kenpo_symbol_prefecture / kenpo_symbol_municipality /
  kenpo_symbol_office: 事業所整理記号（都道府県コード/郡市区記号/事業所記号）
- kenpo_office_number: 事業所番号
いずれも未設定なら dig() で空のまま（未入力）になる。
"""

from __future__ import annotations

import datetime

from .config import dig
from .forms import _fill, _g, _section
from .kousei import normalize_digits, split_postal_code
from .wareki import to_wareki

# 元号名 → 年金系様式の元号コード（XSL の表示分岐で確認）
_ERA_CODES = {"明治": "1", "大正": "3", "昭和": "5", "平成": "7", "令和": "9"}


def _fill_wareki_date(
    xml: str, section_tag: str, iso_date: str | None, *, with_era: bool = True
) -> str:
    """日付セクション（P1_元号/P1_年/P1_月/P1_日）を和暦で埋める。"""
    if not iso_date:
        return xml
    era, y, mo, d = to_wareki(iso_date)

    def fix(block: str) -> str:
        if with_era:
            block = _fill(block, "P1_元号", _ERA_CODES[era])
        block = _fill(block, "P1_年", y)
        block = _fill(block, "P1_月", mo)
        block = _fill(block, "P1_日", d)
        return block

    return _section(xml, section_tag, fix)


def _fill_office(xml: str, cfg: dict, filing_date: datetime.date) -> str:
    """事業所情報と提出年月日（両様式共通の並び）を設定から埋める。"""
    xml = _fill_wareki_date(xml, "P1_提出年月日", filing_date.isoformat(), with_era=False)
    # 都道府県コードは数字のみ（check.xml で確認）。一方、郡市区記号・
    # 事業所記号は文字種の指定が無く（文字数チェックのみ）数字以外を
    # 含み得るため、正規化せずそのまま書く。
    xml = _fill(
        xml,
        "P1_事業所整理記号x都道府県コード",
        normalize_digits(
            dig(cfg, "company", "kenpo_symbol_prefecture")
            or dig(cfg, "company", "office_symbol_prefecture")
        ),
    )
    xml = _fill(
        xml,
        "P1_事業所整理記号x郡市区記号",
        dig(cfg, "company", "kenpo_symbol_municipality")
        or dig(cfg, "company", "office_symbol_municipality"),
    )
    xml = _fill(
        xml,
        "P1_事業所整理記号x事業所記号",
        dig(cfg, "company", "kenpo_symbol_office")
        or dig(cfg, "company", "office_symbol_office"),
    )
    xml = _fill(
        xml,
        "P1_事業所番号",
        normalize_digits(
            dig(cfg, "company", "kenpo_office_number")
            or dig(cfg, "company", "pension_office_number")
        ),
    )
    postal_head, postal_tail = split_postal_code(
        dig(cfg, "company", "office_postal_code") or dig(cfg, "company", "postal_code")
    )
    xml = _fill(xml, "P1_事業所所在地x郵便番号x親番号", postal_head)
    xml = _fill(xml, "P1_事業所所在地x郵便番号x子番号", postal_tail)
    xml = _fill(
        xml,
        "P1_事業所所在地",
        dig(cfg, "company", "office_address") or dig(cfg, "company", "employer_address"),
    )
    xml = _fill(xml, "P1_事業所名称", dig(cfg, "company", "office_name"))
    xml = _fill(xml, "P1_事業主氏名", dig(cfg, "company", "employer_name"))
    xml = _section(
        xml,
        "P1_電話番号",
        lambda b: _fill(
            _fill(
                _fill(
                    b,
                    "P1_市外局番",
                    normalize_digits(dig(cfg, "company", "phone_area")),
                ),
                "P1_局番",
                normalize_digits(dig(cfg, "company", "phone_city")),
            ),
            "P1_番号",
            normalize_digits(dig(cfg, "company", "phone_subscriber")),
        ),
    )
    return xml


def _personal_number(emp: dict) -> str:
    """個人番号（マイナンバー）または基礎年金番号。

    様式の check.xml では半角数字のみ許可されるため、ハイフン付き
    （例: "1234-567890"）や全角数字は正規化してから書く。
    """
    return normalize_digits(_g(emp, "my_number") or _g(emp, "basic_pension_number"))


# ---------------------------------------------------------------------------
# 空様式XML構造（公式アプリ v3.1.0 の書き出しから構造だけを転記）
# ---------------------------------------------------------------------------
KENPO_SHUTOKU_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<DataRoot>\n'
    '\t<様式ID>495013521044030857</様式ID>\n'
    '\t<様式バージョン>1</様式バージョン>\n'
    '\t<STYLESHEET>495013521044030857.xsl</STYLESHEET>\n'
    '\t<様式コピー情報>0</様式コピー情報>\n'
    '\t<Doctype>1</Doctype>\n'
    '\t<G00005-A-330542-001_1>\n'
    '\t\t<P1_G00005-A-330542-001_1>\n'
    '\t\t\t<P1_標題x健康保険>健康保険</P1_標題x健康保険>\n'
    '\t\t\t<P1_標題x厚生年金保険>厚生年金保険</P1_標題x厚生年金保険>\n'
    '\t\t\t<P1_提出年月日>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_提出年月日>\n'
    '\t\t\t<P1_事業所整理記号x都道府県コード/>\n'
    '\t\t\t<P1_事業所整理記号x郡市区記号/>\n'
    '\t\t\t<P1_事業所整理記号x事業所記号/>\n'
    '\t\t\t<P1_事業所番号/>\n'
    '\t\t\t<P1_事業所所在地x郵便番号x親番号/>\n'
    '\t\t\t<P1_事業所所在地x郵便番号x子番号/>\n'
    '\t\t\t<P1_事業所所在地/>\n'
    '\t\t\t<P1_事業所名称/>\n'
    '\t\t\t<P1_事業主氏名/>\n'
    '\t\t\t<P1_電話番号>\n'
    '\t\t\t\t<P1_市外局番/>\n'
    '\t\t\t\t<P1_局番/>\n'
    '\t\t\t\t<P1_番号/>\n'
    '\t\t\t</P1_電話番号>\n'
    '\t\t\t<P1_社会保険労務士の提出代行者名/>\n'
    '\t\t\t<P1_氏名xカナ氏名/>\n'
    '\t\t\t<P1_氏名x漢字氏名/>\n'
    '\t\t\t<P1_生年月日>\n'
    '\t\t\t\t<P1_元号>5</P1_元号>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_生年月日>\n'
    '\t\t\t<P1_種別>1</P1_種別>\n'
    '\t\t\t<P1_取得区分>1</P1_取得区分>\n'
    '\t\t\t<P1_個人番号または基礎年金番号/>\n'
    '\t\t\t<P1_取得x該当年月日>\n'
    '\t\t\t\t<P1_元号/>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_取得x該当年月日>\n'
    '\t\t\t<P1_被扶養者区分>無</P1_被扶養者区分>\n'
    '\t\t\t<P1_報酬月額x通貨/>\n'
    '\t\t\t<P1_報酬月額x現物/>\n'
    '\t\t\t<P1_報酬月額x合計額/>\n'
    '\t\t\t<P1_備考x該当x70歳以上被用者該当/>\n'
    '\t\t\t<P1_備考x該当x二以上事業所勤務者の取得/>\n'
    '\t\t\t<P1_備考x該当x短時間労働者の取得/>\n'
    '\t\t\t<P1_備考x該当x退職後の継続再雇用者の取得/>\n'
    '\t\t\t<P1_備考x該当x特定減額特例対象者の任意取得/>\n'
    '\t\t\t<P1_備考x該当xその他/>\n'
    '\t\t\t<P1_備考xその他/>\n'
    '\t\t\t<P1_被保険者x被用者住所x郵便番号x親番号/>\n'
    '\t\t\t<P1_被保険者x被用者住所x郵便番号x子番号/>\n'
    '\t\t\t<P1_被保険者x被用者住所/>\n'
    '\t\t\t<P1_理由/>\n'
    '\t\t\t<P1_理由xその他/>\n'
    '\t\t\t<P1_資格確認書発行要否/>\n'
    '\t\t\t<P1_Xmit>0</P1_Xmit>\n'
    '\t\t</P1_G00005-A-330542-001_1>\n'
    '\t\t<P2_G00005-A-330542-001_2>\n'
    '\t\t\t<P2_通知書希望形式/>\n'
    '\t\t\t<P2_添付書類>\n'
    '\t\t\t\t<P2_区分>0</P2_区分>\n'
    '\t\t\t\t<P2_名称/>\n'
    '\t\t\t</P2_添付書類>\n'
    '\t\t\t<P2_標準報酬月額x健x船x/>\n'
    '\t\t\t<P2_標準報酬月額x年/>\n'
    '\t\t\t<P2_決定後月額WM/>\n'
    '\t\t\t<P2_届書処理区分>1</P2_届書処理区分>\n'
    '\t\t\t<P2_Xmit>0</P2_Xmit>\n'
    '\t\t</P2_G00005-A-330542-001_2>\n'
    '\t</G00005-A-330542-001_1>\n'
    '</DataRoot>\n'
)

KENPO_SOUSITSU_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<DataRoot>\n'
    '\t<様式ID>495013521047030859</様式ID>\n'
    '\t<様式バージョン>1</様式バージョン>\n'
    '\t<STYLESHEET>495013521047030859.xsl</STYLESHEET>\n'
    '\t<様式コピー情報>0</様式コピー情報>\n'
    '\t<Doctype>1</Doctype>\n'
    '\t<G00006-A-330544-001_1>\n'
    '\t\t<P1_G00006-A-330544-001_1>\n'
    '\t\t\t<P1_標題x健康保険>健康保険</P1_標題x健康保険>\n'
    '\t\t\t<P1_標題x厚生年金保険>厚生年金保険</P1_標題x厚生年金保険>\n'
    '\t\t\t<P1_提出年月日>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_提出年月日>\n'
    '\t\t\t<P1_事業所整理記号x都道府県コード/>\n'
    '\t\t\t<P1_事業所整理記号x郡市区記号/>\n'
    '\t\t\t<P1_事業所整理記号x事業所記号/>\n'
    '\t\t\t<P1_事業所番号/>\n'
    '\t\t\t<P1_事業所所在地x郵便番号x親番号/>\n'
    '\t\t\t<P1_事業所所在地x郵便番号x子番号/>\n'
    '\t\t\t<P1_事業所所在地/>\n'
    '\t\t\t<P1_事業所名称/>\n'
    '\t\t\t<P1_事業主氏名/>\n'
    '\t\t\t<P1_電話番号>\n'
    '\t\t\t\t<P1_市外局番/>\n'
    '\t\t\t\t<P1_局番/>\n'
    '\t\t\t\t<P1_番号/>\n'
    '\t\t\t</P1_電話番号>\n'
    '\t\t\t<P1_社会保険労務士の提出代行者名/>\n'
    '\t\t\t<P1_被保険者整理番号/>\n'
    '\t\t\t<P1_氏名xカナ氏名/>\n'
    '\t\t\t<P1_氏名x漢字氏名/>\n'
    '\t\t\t<P1_生年月日>\n'
    '\t\t\t\t<P1_元号>5</P1_元号>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_生年月日>\n'
    '\t\t\t<P1_個人番号または基礎年金番号/>\n'
    '\t\t\t<P1_喪失年月日>\n'
    '\t\t\t\t<P1_元号/>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_喪失年月日>\n'
    '\t\t\t<P1_喪失原因>4</P1_喪失原因>\n'
    '\t\t\t<P1_退職年月日>\n'
    '\t\t\t\t<P1_元号/>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_退職年月日>\n'
    '\t\t\t<P1_死亡年月日>\n'
    '\t\t\t\t<P1_元号/>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_死亡年月日>\n'
    '\t\t\t<P1_備考x該当x二以上事業所勤務者喪失/>\n'
    '\t\t\t<P1_備考x該当x退職後継続再雇用喪失/>\n'
    '\t\t\t<P1_備考x該当xその他/>\n'
    '\t\t\t<P1_備考xその他/>\n'
    '\t\t\t<P1_資格確認書回収添付/>\n'
    '\t\t\t<P1_資格確認書回収返不能/>\n'
    '\t\t\t<P1_七十歳以上被用者不該当/>\n'
    '\t\t\t<P1_不該当年月日>\n'
    '\t\t\t\t<P1_元号/>\n'
    '\t\t\t\t<P1_年/>\n'
    '\t\t\t\t<P1_月/>\n'
    '\t\t\t\t<P1_日/>\n'
    '\t\t\t</P1_不該当年月日>\n'
    '\t\t\t<P1_通知書希望形式/>\n'
    '\t\t\t<P1_Xmit>0</P1_Xmit>\n'
    '\t\t</P1_G00006-A-330544-001_1>\n'
    '\t\t<P2_G00006-A-330544-001_2>\n'
    '\t\t\t<P2_添付書類>\n'
    '\t\t\t\t<P2_資格確認書>0</P2_資格確認書>\n'
    '\t\t\t\t<P2_非表示項目1>0</P2_非表示項目1>\n'
    '\t\t\t\t<P2_非表示項目2>0</P2_非表示項目2>\n'
    '\t\t\t\t<P2_その他>0</P2_その他>\n'
    '\t\t\t\t<P2_その他名称/>\n'
    '\t\t\t</P2_添付書類>\n'
    '\t\t\t<P2_回収区分>2</P2_回収区分>\n'
    '\t\t\t<P2_Xmit>0</P2_Xmit>\n'
    '\t\t</P2_G00006-A-330544-001_2>\n'
    '\t</G00006-A-330544-001_1>\n'
    '</DataRoot>\n'
)


def build_kenpo_shutoku_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """健康保険・厚生年金保険被保険者資格取得届（単記用）の様式XMLを生成する。

    emp: employees.py のキー（英語）に正規化された従業員データ。
    任意項目: kenpo_type（種別。未指定なら sex を流用。種別のコードは
    1=男 / 2=女 / 3=坑内員、基金加入は 5/6/7）、
    kenpo_acquisition_type（取得区分）、
    remuneration_currency / remuneration_in_kind / remuneration_total
    （報酬月額の通貨/現物/合計額）。
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = KENPO_SHUTOKU_BLANK_XML

    xml = _fill_office(xml, cfg, filing_date)

    # --- 被保険者 ---
    xml = _fill(xml, "P1_氏名xカナ氏名", _g(emp, "name_kana"))
    xml = _fill(xml, "P1_氏名x漢字氏名", _g(emp, "name"))
    xml = _fill_wareki_date(xml, "P1_生年月日", _g(emp, "birth_date") or None)
    # 種別は性別コード（1=男/2=女）と共通の並びのため sex を流用できる
    xml = _fill(xml, "P1_種別", _g(emp, "kenpo_type") or _g(emp, "sex"))
    xml = _fill(xml, "P1_取得区分", _g(emp, "kenpo_acquisition_type"))
    xml = _fill(xml, "P1_個人番号または基礎年金番号", _personal_number(emp))
    xml = _fill_wareki_date(
        xml,
        "P1_取得x該当年月日",
        _g(emp, "kenpo_shutoku_date") or _g(emp, "hire_date") or None,
    )

    # --- 報酬月額 ---
    xml = _fill(
        xml, "P1_報酬月額x通貨", normalize_digits(_g(emp, "remuneration_currency"))
    )
    xml = _fill(
        xml, "P1_報酬月額x現物", normalize_digits(_g(emp, "remuneration_in_kind"))
    )
    xml = _fill(
        xml,
        "P1_報酬月額x合計額",
        normalize_digits(
            _g(emp, "remuneration_total") or _g(emp, "remuneration_monthly")
        ),
    )

    # --- 被保険者（被用者）住所 ---
    postal_head, postal_tail = split_postal_code(_g(emp, "postal_code"))
    xml = _fill(xml, "P1_被保険者x被用者住所x郵便番号x親番号", postal_head)
    xml = _fill(xml, "P1_被保険者x被用者住所x郵便番号x子番号", postal_tail)
    xml = _fill(xml, "P1_被保険者x被用者住所", _g(emp, "address"))
    return xml


def build_kenpo_sousitsu_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """健康保険・厚生年金保険被保険者資格喪失届（単記用）の様式XMLを生成する。

    emp の主なキー: name / name_kana / birth_date / my_number（または
    basic_pension_number）/ loss_date（資格喪失年月日）/
    loss_cause（喪失原因コード。そのまま書き込む）/
    retirement_date（退職年月日。任意）/ death_date（死亡年月日。任意）/
    insured_sort_number（被保険者整理番号。任意）。
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = KENPO_SOUSITSU_BLANK_XML

    xml = _fill_office(xml, cfg, filing_date)

    # --- 被保険者 ---
    xml = _fill(
        xml, "P1_被保険者整理番号", normalize_digits(_g(emp, "insured_sort_number"))
    )
    xml = _fill(xml, "P1_氏名xカナ氏名", _g(emp, "name_kana"))
    xml = _fill(xml, "P1_氏名x漢字氏名", _g(emp, "name"))
    xml = _fill_wareki_date(xml, "P1_生年月日", _g(emp, "birth_date") or None)
    xml = _fill(xml, "P1_個人番号または基礎年金番号", _personal_number(emp))

    # --- 喪失 ---
    xml = _fill_wareki_date(
        xml,
        "P1_喪失年月日",
        _g(emp, "loss_date") or _g(emp, "kenpo_loss_date") or None,
    )
    xml = _fill(xml, "P1_喪失原因", _g(emp, "loss_cause"))
    xml = _fill_wareki_date(xml, "P1_退職年月日", _g(emp, "retirement_date") or None)
    xml = _fill_wareki_date(xml, "P1_死亡年月日", _g(emp, "death_date") or None)
    xml = _fill_wareki_date(
        xml, "P1_不該当年月日", _g(emp, "not_applicable_date") or None
    )
    return xml
