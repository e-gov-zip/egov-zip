"""年金（健保・厚年）CSV方式の個人別CSV生成。

出典: 日本年金機構『届書作成仕様書（年金事務所・健康保険組合または
厚生年金基金への提出用）』第17.0版 第4章。ファイル名は SHFD0006.CSV
固定、項目行（ヘッダ）は無く、媒体管理レコード → [kanri] →
事業所数情報 → 事業所情報 → [data] → データレコードの並び。
日付は 元号コード（明治=1, 大正=3, 昭和=5, 平成=7, 令和=9）+
和暦6桁（YYMMDD）で設定する。

CSVは申請データZIPには入れず、総括票相当の様式ZIP（殻）と並べて
出力する（電子添付書類としてアプリで添付するのが仕様の方式）。
"""

from __future__ import annotations

import datetime

from .csv_common import (
    cfg_phone_parts,
    cfg_postal,
    cfg_value,
    digits,
    encode_rows,
    serial_option,
    split_basic_pension_number,
    split_postal_code,
    to_halfwidth_kana,
    value_of,
    wareki_code_parts,
    wareki_code_year_month,
)

CSV_FILENAME = "SHFD0006.CSV"

SANTEI_FIELDS = [
    "様式コード", "都道府県コード", "郡市区符号", "事業所記号",
    "被保険者整理番号", "被保険者氏名（カナ）", "被保険者氏名（漢字）",
    "元号（生年月日）", "年月日（生年月日）", "元号（適用年月）",
    "年（適用年月）", "月（適用年月）", "従前の標準報酬月額（健保）",
    "従前の標準報酬月額（厚年）", "元号（従前の改定月）", "年（従前の改定月）",
    "月（従前の改定月）", "昇（降）給月", "昇（降）給区分", "遡及支払月",
    "遡及支払額", "給与支給月（４月）", "給与支給月（５月）", "給与支給月（６月）",
    "給与計算の基礎日数（４月）", "給与計算の基礎日数（５月）",
    "給与計算の基礎日数（６月）", "通貨によるものの額（４月）",
    "通貨によるものの額（５月）", "通貨によるものの額（６月）",
    "現物によるものの額（４月）", "現物によるものの額（５月）",
    "現物によるものの額（６月）", "合計（４月）", "合計（５月）", "合計（６月）",
    "総計", "平均額", "修正平均額", "個人番号", "課所符号（年番）",
    "一連番号（年番）", "備考欄項目１", "70歳算定基礎月", "備考欄項目２",
    "備考欄項目３", "備考欄項目４", "備考欄項目５", "備考欄項目６",
    "備考欄項目７", "備考欄項目８", "備考欄", "70歳以上被用者届のみ提出",
]

GEKKAN_FIELDS = [
    "様式コード", "都道府県コード", "郡市区符号", "事業所記号",
    "被保険者整理番号", "被保険者氏名（カナ）", "被保険者氏名（漢字）",
    "元号（生年月日）", "年月日（生年月日）", "元号（改定年月）",
    "年（改定年月）", "月（改定年月）", "従前の標準報酬月額（健保）",
    "従前の標準報酬月額（厚年）", "元号（従前の改定月）", "年（従前の改定月）",
    "月（従前の改定月）", "昇（降）給月", "昇（降）給区分", "遡及支払月",
    "遡及支払額", "給与支給月（前三ヶ月）", "給与支給月（前二ヶ月）",
    "給与支給月（前一ヶ月）", "給与計算の基礎日数（前三ヶ月）",
    "給与計算の基礎日数（前二ヶ月）", "給与計算の基礎日数（前一ヶ月）",
    "通貨によるものの額（前三ヶ月）", "通貨によるものの額（前二ヶ月）",
    "通貨によるものの額（前一ヶ月）", "現物によるものの額（前三ヶ月）",
    "現物によるものの額（前二ヶ月）", "現物によるものの額（前一ヶ月）",
    "合計（前三ヶ月）", "合計（前二ヶ月）", "合計（前一ヶ月）",
    "総計", "平均額", "修正平均額", "個人番号", "課所符号（年番）",
    "一連番号（年番）", "備考欄項目１", "備考欄項目２", "備考欄項目３",
    "備考欄項目４", "備考欄項目５", "備考欄", "70歳以上被用者届のみ提出",
]

SHOYO_FIELDS = [
    "様式コード", "都道府県コード", "郡市区符号", "事業所記号",
    "被保険者整理番号", "被保険者氏名（カナ）", "被保険者氏名（漢字）",
    "元号（生年月日）", "年月日（生年月日）", "元号（賞与支払年月日）",
    "年月日（賞与支払年月日）", "通貨によるものの額", "現物によるものの額",
    "合計（賞与額）", "個人番号", "課所符号（年番）", "一連番号（年番）",
    "備考欄項目１", "備考欄項目２", "備考欄項目３", "70歳以上被用者届のみ提出",
]

HIFUYOSHA_FIELDS = [
    # 被保険者パート（20）
    "様式コード", "都道府県コード", "郡市区符号", "事業所記号",
    "事業主確認欄", "元号（事業主等受付年月日）", "年月日（事業主等受付年月日）",
    "被保険者整理番号", "被保険者氏名（カナ）", "被保険者氏名（漢字）",
    "元号（被保険者生年月日）", "年月日（被保険者生年月日）", "被保険者の性別",
    "被保険者の個人番号", "課所符号（被保険者の年番）",
    "一連番号（被保険者の年番）", "被保険者の収入",
    "親番号（被保険者の郵便番号）", "子番号（被保険者の郵便番号）",
    "被保険者住所（漢字）",
    # 異動の別（1）
    "異動の別",
    # 配偶者である被扶養者パート（48）
    "届出日（元号）", "届出日（年月日）", "配偶者氏名（カナ）",
    "配偶者氏名（漢字）", "配偶者生年月日（元号）", "配偶者生年月日（年月日）",
    "配偶者の性別（続柄）", "配偶者の個人番号", "課所符号（配偶者の年番）",
    "一連番号（配偶者の年番）", "配偶者の外国籍", "配偶者外国人通称名（カナ）",
    "配偶者外国人通称名（漢字）", "配偶者の同居・別居の別", "配偶者の住所地",
    "配偶者郵便番号（親番号）", "配偶者郵便番号（子番号）", "配偶者住所（漢字）",
    "配偶者電話番号（種別）", "配偶者電話番号（局番１）",
    "配偶者電話番号（局番２）", "配偶者電話番号（局番３）",
    "配偶者が被扶養者になった日（元号）", "配偶者が被扶養者になった日（年月日）",
    "配偶者が被扶養者になった理由（選択）", "配偶者が被扶養者になった理由（その他の理由）",
    "配偶者の職業", "配偶者の収入",
    "配偶者が被扶養者でなくなった日（元号）", "配偶者が被扶養者でなくなった日（年月日）",
    "配偶者が被扶養者でなくなった理由（選択）", "配偶者が被扶養者でなくなった理由（その他の理由）",
    "配偶者死亡年月日（元号）", "配偶者死亡年月日（年月日）", "配偶者の備考",
    "配偶者の続柄確認", "配偶者の海外特例",
    "配偶者の海外特例要件に該当した日（元号）", "配偶者の海外特例要件に該当した日（年月日）",
    "配偶者の海外特例該当日理由（選択）", "配偶者の海外特例該当日理由（その他の理由）",
    "配偶者の海外特例要件に非該当となった日（元号）", "配偶者の海外特例要件に非該当となった日（年月日）",
    "配偶者の海外特例非該当日理由（選択）", "配偶者の海外特例非該当日理由（その他の理由）",
    "配偶者の国内転入日（元号）", "配偶者の国内転入日（年月日）", "配偶者の年間収入",
    # その他の被扶養者１パート（33）
    "被扶養者番号", "被扶養者氏名（カナ）", "被扶養者氏名（漢字）",
    "被扶養者生年月日（元号）", "被扶養者生年月日（年月日）", "被扶養者の性別",
    "被扶養者の続柄コード", "被扶養者の続柄コードその他補足", "被扶養者の個人番号",
    "被扶養者の同居・別居の別", "被扶養者郵便番号（親番号）",
    "被扶養者郵便番号（子番号）", "被扶養者住所（漢字）", "被扶養者の海外特例",
    "被扶養者の海外特例該当理由（選択）", "被扶養者の海外特例該当理由（その他の理由）",
    "被扶養者の海外特例非該当理由（選択）", "被扶養者の海外特例非該当理由（その他の理由）",
    "被扶養者の国内転入日（元号）", "被扶養者の国内転入日（年月日）",
    "被扶養者になった日（元号）", "被扶養者になった日（年月日）",
    "被扶養者の職業", "被扶養者の住所地", "被扶養者の収入",
    "被扶養者になった理由（選択）", "被扶養者になった理由（その他の理由）",
    "被扶養者でなくなった日（元号）", "被扶養者でなくなった日（年月日）",
    "被扶養者でなくなった理由（選択）", "被扶養者でなくなった理由（その他の理由）",
    "被扶養者の備考", "被扶養者の続柄確認",
    # 末尾（4）
    "届出意思確認済", "資格確認書発行要否（配偶者である被扶養者）",
    "資格確認書発行要否（その他の被扶養者１）", "資格確認書発行要否（その他の被扶養者２）",
]

FORM_CODES = {
    "santei": "2225700",
    "gekkan": "2221700",
    "shoyo": "2265700",
    "hifuyosha": "2202700",
}


def _office_head(cfg: dict) -> list[str]:
    return [
        cfg_value(cfg, "company", "pension_code_pref"),
        cfg_value(cfg, "company", "pension_code_city"),
        cfg_value(cfg, "company", "pension_code_office"),
    ]


def _management_rows(
    cfg: dict, filing_date: datetime.date, options: dict | None
) -> list[list[str]]:
    pref, city, symbol = _office_head(cfg)
    postal_head, postal_tail = cfg_postal(cfg)
    area, city_no, sub = cfg_phone_parts(cfg)
    media = [
        pref, city, symbol,
        serial_option(options, "media_serial", "serial"),
        filing_date.strftime("%Y%m%d"),
        "22223",
    ]
    office = [
        pref, city, symbol,
        cfg_value(cfg, "company", "pension_office_number"),
        postal_head, postal_tail,
        cfg_value(cfg, "company", "office_address", "employer_address"),
        cfg_value(cfg, "company", "office_name"),
        cfg_value(cfg, "company", "employer_name"),
        area, city_no, sub,
    ]
    return [media, ["[kanri]"], ["", "001"], office, ["[data]"]]


def _person_head(emp: dict, cfg: dict, code: str) -> list[str]:
    pref, city, symbol = _office_head(cfg)
    birth = wareki_code_parts(value_of(emp, "birth_date"))
    return [
        code, pref, city, symbol,
        digits(value_of(emp, "pension_number", "insured_sort_number")),
        to_halfwidth_kana(value_of(emp, "name_kana")),
        value_of(emp, "name"),
        birth[0], birth[1],
    ]


def _amount(emp: dict, *keys: str) -> str:
    return digits(value_of(emp, *keys))


def _month_total(emp: dict, prefix: str) -> str:
    """合計 = 通貨 + 現物（仕様のクロスチェック）。明示値が優先。"""
    explicit = _amount(emp, f"{prefix}_total")
    if explicit:
        return explicit
    cur = _amount(emp, f"{prefix}_currency")
    kind = _amount(emp, f"{prefix}_in_kind")
    if cur or kind:
        return str(int(cur or 0) + int(kind or 0))
    return ""


def _pay_record(emp: dict, cfg: dict, code: str, kind: str) -> list[str]:
    values = _person_head(emp, cfg, code)
    apply_ym = wareki_code_year_month(
        value_of(emp, "santei_apply_ym" if kind == "santei" else "gekkan_revision_ym",
                 "apply_ym", "revision_ym")
    )
    prev_ym = wareki_code_year_month(value_of(emp, "previous_revision_ym"))
    values += [
        *apply_ym,
        _amount(emp, "previous_amount_kenpo"),
        _amount(emp, "previous_amount_nenkin"),
        *prev_ym,
        value_of(emp, "raise_month"),
        value_of(emp, "raise_type"),
        value_of(emp, "retroactive_month"),
        _amount(emp, "retroactive_amount"),
    ]
    if kind == "santei":
        prefixes = ["santei_m4", "santei_m5", "santei_m6"]
        defaults = ["04", "05", "06"]
    else:
        prefixes = ["gekkan_m1", "gekkan_m2", "gekkan_m3"]
        defaults = _gekkan_pay_months(emp)
    totals: list[str] = []
    for prefix, default in zip(prefixes, defaults):
        values.append(value_of(emp, f"{prefix}_pay_month") or default)
    for prefix in prefixes:
        values.append(value_of(emp, f"{prefix}_base_days"))
    for prefix in prefixes:
        values.append(_amount(emp, f"{prefix}_currency"))
    for prefix in prefixes:
        values.append(_amount(emp, f"{prefix}_in_kind"))
    for prefix in prefixes:
        totals.append(_month_total(emp, prefix))
    values += totals
    grand = _amount(emp, "pay_total")
    if not grand and all(totals):
        grand = str(sum(int(t) for t in totals))
    values += [
        grand,
        _amount(emp, "pay_average"),
        _amount(emp, "pay_average_adjusted"),
        digits(value_of(emp, "my_number")),
    ]
    kasho, serial = split_basic_pension_number(
        value_of(emp, "basic_pension_number")
    )
    values += [kasho, serial]
    if kind == "santei":
        values.append(value_of(emp, "santei_remarks_item_1", "remarks_item_1"))
        values.append(value_of(emp, "santei_month_70"))
        for i in range(2, 9):
            values.append(value_of(emp, f"santei_remarks_item_{i}", f"remarks_item_{i}"))
    else:
        for i in range(1, 6):
            values.append(value_of(emp, f"gekkan_remarks_item_{i}", f"remarks_item_{i}"))
    values.append(value_of(emp, "remarks"))
    values.append(value_of(emp, "over70_only"))
    return values


def _gekkan_pay_months(emp: dict) -> list[str]:
    """月額変更の給与支給月 = 改定月の前3・前2・前1ヶ月（仕様の例示）。"""
    ym = value_of(emp, "gekkan_revision_ym", "revision_ym", "apply_ym")
    if not ym:
        return ["", "", ""]
    try:
        year, month = int(ym[:4]), int(ym[5:7])
    except (ValueError, IndexError):
        return ["", "", ""]
    out = []
    for back in (3, 2, 1):
        m = month - back
        y = year
        while m <= 0:
            m += 12
            y -= 1
        out.append(f"{m:02d}")
    return out


def _shoyo_record(emp: dict, cfg: dict) -> list[str]:
    values = _person_head(emp, cfg, FORM_CODES["shoyo"])
    pay = wareki_code_parts(value_of(emp, "bonus_date"))
    values += [*pay]
    total = _month_total(emp, "bonus")
    values += [
        _amount(emp, "bonus_currency"),
        _amount(emp, "bonus_in_kind"),
        total,
        digits(value_of(emp, "my_number")),
    ]
    kasho, serial = split_basic_pension_number(
        value_of(emp, "basic_pension_number")
    )
    values += [kasho, serial]
    for i in range(1, 4):
        values.append(value_of(emp, f"shoyo_remarks_item_{i}", f"remarks_item_{i}"))
    values.append(value_of(emp, "over70_only"))
    return values


def _date2(emp: dict, *keys: str) -> tuple[str, str]:
    return wareki_code_parts(value_of(emp, *keys))


def _hifuyosha_record(
    emp: dict, cfg: dict, filing_date: datetime.date, options: dict | None
) -> list[str]:
    pref, city, symbol = _office_head(cfg)
    reception = wareki_code_parts(
        value_of(options or {}, "reception_date") or filing_date.isoformat()
    )
    birth = wareki_code_parts(value_of(emp, "birth_date"))
    kasho, serial = split_basic_pension_number(
        value_of(emp, "basic_pension_number")
    )
    postal_head, postal_tail = split_postal_code(value_of(emp, "postal_code"))
    values = [
        FORM_CODES["hifuyosha"], pref, city, symbol,
        value_of(emp, "employer_confirmation")
        or cfg_value(cfg, "company", "hifuyosha_employer_confirmation"),
        *reception,
        digits(value_of(emp, "pension_number", "insured_sort_number")),
        to_halfwidth_kana(value_of(emp, "name_kana")),
        value_of(emp, "name"),
        *birth,
        value_of(emp, "sex"),
        digits(value_of(emp, "my_number")),
        kasho, serial,
        _amount(emp, "income"),
        postal_head, postal_tail,
        value_of(emp, "address"),
        value_of(emp, "change_type"),
    ]
    # 配偶者パート（spouse_ 接頭辞）
    s = "spouse_"
    s_kasho, s_serial = split_basic_pension_number(
        value_of(emp, s + "basic_pension_number")
    )
    s_postal_head, s_postal_tail = split_postal_code(value_of(emp, s + "postal_code"))
    values += [
        *_date2(emp, s + "filing_date"),
        to_halfwidth_kana(value_of(emp, s + "name_kana")),
        value_of(emp, s + "name"),
        *_date2(emp, s + "birth_date"),
        value_of(emp, s + "sex_relation"),
        digits(value_of(emp, s + "my_number")),
        s_kasho, s_serial,
        value_of(emp, s + "foreign_nationality"),
        to_halfwidth_kana(value_of(emp, s + "foreign_alias_kana")),
        value_of(emp, s + "foreign_alias"),
        value_of(emp, s + "living_together"),
        value_of(emp, s + "address_area"),
        s_postal_head, s_postal_tail,
        value_of(emp, s + "address"),
        value_of(emp, s + "phone_type"),
        value_of(emp, s + "phone_area"),
        value_of(emp, s + "phone_city"),
        value_of(emp, s + "phone_subscriber"),
        *_date2(emp, s + "became_dependent_date"),
        value_of(emp, s + "became_reason_code"),
        value_of(emp, s + "became_reason_other"),
        value_of(emp, s + "occupation"),
        _amount(emp, s + "income"),
        *_date2(emp, s + "ceased_dependent_date"),
        value_of(emp, s + "ceased_reason_code"),
        value_of(emp, s + "ceased_reason_other"),
        *_date2(emp, s + "death_date"),
        value_of(emp, s + "remarks"),
        value_of(emp, s + "relation_confirmed"),
        value_of(emp, s + "overseas_special"),
        *_date2(emp, s + "overseas_qualified_date"),
        value_of(emp, s + "overseas_qualified_reason_code"),
        value_of(emp, s + "overseas_qualified_reason_other"),
        *_date2(emp, s + "overseas_disqualified_date"),
        value_of(emp, s + "overseas_disqualified_reason_code"),
        value_of(emp, s + "overseas_disqualified_reason_other"),
        *_date2(emp, s + "moved_in_date"),
        _amount(emp, s + "annual_income"),
    ]
    # その他の被扶養者１パート（dependent1_ 接頭辞）
    d = "dependent1_"
    d_kasho, d_serial = split_basic_pension_number(
        value_of(emp, d + "basic_pension_number")
    )
    _ = (d_kasho, d_serial)  # 年番は本パートの項目に無い（仕様書の項目構成）
    d_postal_head, d_postal_tail = split_postal_code(
        value_of(emp, d + "postal_code")
    )
    values += [
        value_of(emp, d + "number"),
        to_halfwidth_kana(value_of(emp, d + "name_kana")),
        value_of(emp, d + "name"),
        *_date2(emp, d + "birth_date"),
        value_of(emp, d + "sex"),
        value_of(emp, d + "relation_code"),
        value_of(emp, d + "relation_other"),
        digits(value_of(emp, d + "my_number")),
        value_of(emp, d + "living_together"),
        d_postal_head, d_postal_tail,
        value_of(emp, d + "address"),
        value_of(emp, d + "overseas_special"),
        value_of(emp, d + "overseas_qualified_reason_code"),
        value_of(emp, d + "overseas_qualified_reason_other"),
        value_of(emp, d + "overseas_disqualified_reason_code"),
        value_of(emp, d + "overseas_disqualified_reason_other"),
        *_date2(emp, d + "moved_in_date"),
        *_date2(emp, d + "became_dependent_date"),
        value_of(emp, d + "occupation"),
        value_of(emp, d + "address_area"),
        _amount(emp, d + "income"),
        value_of(emp, d + "became_reason_code"),
        value_of(emp, d + "became_reason_other"),
        *_date2(emp, d + "ceased_dependent_date"),
        value_of(emp, d + "ceased_reason_code"),
        value_of(emp, d + "ceased_reason_other"),
        value_of(emp, d + "remarks"),
        value_of(emp, d + "relation_confirmed"),
    ]
    values += [
        value_of(emp, "intent_confirmed"),
        value_of(emp, "issue_card_spouse"),
        value_of(emp, "issue_card_dependent1"),
        value_of(emp, "issue_card_dependent2"),
    ]
    return values


def _build(
    kind: str,
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None,
    options: dict | None,
) -> bytes:
    if filing_date is None:
        filing_date = datetime.date.today()
    rows = _management_rows(cfg, filing_date, options)
    if kind in ("santei", "gekkan"):
        rows += [
            _pay_record(e, cfg, FORM_CODES[kind], kind) for e in employees
        ]
    elif kind == "shoyo":
        rows += [_shoyo_record(e, cfg) for e in employees]
    else:
        rows += [
            _hifuyosha_record(e, cfg, filing_date, options) for e in employees
        ]
    return encode_rows(rows)


def build_santei_csv(employees, cfg, filing_date=None, options=None) -> bytes:
    """算定基礎届CSV方式（SHFD0006.CSV の中身）。"""
    return _build("santei", employees, cfg, filing_date, options)


def build_gekkan_csv(employees, cfg, filing_date=None, options=None) -> bytes:
    """月額変更届CSV方式（SHFD0006.CSV の中身）。"""
    return _build("gekkan", employees, cfg, filing_date, options)


def build_shoyo_csv(employees, cfg, filing_date=None, options=None) -> bytes:
    """賞与支払届CSV方式（SHFD0006.CSV の中身）。"""
    return _build("shoyo", employees, cfg, filing_date, options)


def build_hifuyosha_csv(employees, cfg, filing_date=None, options=None) -> bytes:
    """被扶養者（異動）届CSV方式（SHFD0006.CSV の中身）。"""
    return _build("hifuyosha", employees, cfg, filing_date, options)


_BUILDERS = {
    "santei": build_santei_csv,
    "gekkan": build_gekkan_csv,
    "shoyo": build_shoyo_csv,
    "hifuyosha": build_hifuyosha_csv,
}


def build_nenkin_csv_file(kind, employees, cfg, filing_date=None, options=None):
    return CSV_FILENAME, _BUILDERS[kind](employees, cfg, filing_date, options)


def build_santei_csv_file(employees, cfg, filing_date=None, options=None):
    return build_nenkin_csv_file("santei", employees, cfg, filing_date, options)


def build_gekkan_csv_file(employees, cfg, filing_date=None, options=None):
    return build_nenkin_csv_file("gekkan", employees, cfg, filing_date, options)


def build_shoyo_csv_file(employees, cfg, filing_date=None, options=None):
    return build_nenkin_csv_file("shoyo", employees, cfg, filing_date, options)


def build_hifuyosha_csv_file(employees, cfg, filing_date=None, options=None):
    return build_nenkin_csv_file("hifuyosha", employees, cfg, filing_date, options)
