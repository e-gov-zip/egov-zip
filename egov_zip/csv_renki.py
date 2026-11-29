"""雇用保険 連記式の個人別CSV（磁気媒体届書）生成。

出典: 厚生労働省職業安定局『磁気媒体届書作成仕様書／CSV形式届書
作成仕様書（電子申請）（雇用保険適用関係届書）』令和5年11月
第14.00版 §4.1。項目行（日本語ヘッダ）の文言・並びは同仕様書の
項目構成図のとおりに転記した。

ファイルは申請データZIPには入れず、総括票ZIPと並べて出力する。
アプリでは総括票の必須添付「磁気媒体届書」として別途添付する
（仕様書 §3.2: 電子申請時は電子添付書類として1ファイルのみ添付）。
"""

from __future__ import annotations

import datetime

from .config import dig
from .csv_common import (
    cfg_phone_joined,
    cfg_postal,
    cfg_value,
    digits,
    encode_rows,
    phone_parts,
    serial_option,
    split_postal_code,
    to_halfwidth_kana,
    value_of,
    wareki_parts,
    western_parts,
)
from .kousei import normalize_digits

FD_HEADER = [
    "郡市区符号", "事業所記号", "ＦＤ通番", "作成年月日", "代表届書コード",
    "連記式項目バージョン", "XML返戻希望の有無",
]
OFFICE_COUNT_HEADER = ["社会保険労務士氏名", "事業所情報数"]
OFFICE_HEADER = [
    "郡市区符号", "事業所記号", "事業所番号", "親番号（郵便番号）",
    "子番号（郵便番号）", "事業所所在地", "事業所名称", "事業主氏名",
    "電話番号", "雇用保険適用事業所番号（安定所番号）",
    "雇用保険適用事業所番号（一連番号）", "雇用保険適用事業所番号（CD）",
]

SHUTOKU_HEADER = [
    "帳票種別", "安定所番号", "個人番号", "被保険者番号4桁", "被保険者番号6桁",
    "被保険者番号CD", "取得区分", "被保険者氏名",
    "被保険者氏名フリガナ（カタカナ）", "変更後の氏名",
    "変更後の氏名フリガナ（カタカナ）", "性別", "生年月日（元号）",
    "生年月日（年）", "生年月日（月）", "生年月日（日）",
    "事業所番号（安定所番号）", "事業所番号（一連番号）", "事業所番号（CD）",
    "資格取得年月日（元号）", "資格取得年月日（年）", "資格取得年月日（月）",
    "資格取得年月日（日）", "被保険者となったことの原因", "賃金（支払の態様）",
    "賃金（賃金月額）", "雇用形態", "職種", "就職経路", "取得時被保険者種類",
    "番号複数取得チェック不要", "１週間の所定労働時間（時間）",
    "１週間の所定労働時間（分）", "契約期間の定め", "契約期間開始(元号)",
    "契約期間開始（年）", "契約期間開始（月）", "契約期間開始（日）",
    "契約期間終了（元号）", "契約期間終了（年）", "契約期間終了（月）",
    "契約期間終了（日）", "契約更新条項の有無", "事業所名",
    "被保険者氏名（ローマ字）", "国籍・地域", "国籍地域コード", "在留資格",
    "在留資格コード", "在留期間（年）", "在留期間（月）", "在留期間（日）",
    "資格外活動許可の有無", "在留カード番号", "派遣・請負就労区分", "備考",
    "あて先", "備考欄（備考）", "確認通知年月日（元号）", "確認通知年月日（年）",
    "確認通知年月日（月）", "確認通知年月日（日）", "申請者用自由入力欄",
]

SOSHITSU_HEADER = [
    "帳票種別", "安定所番号", "個人番号", "被保険者番号4桁", "被保険者番号6桁",
    "被保険者番号CD", "事業所番号（安定所番号）", "事業所番号（一連番号）",
    "事業所番号（CD）", "資格取得年月日（元号）", "資格取得年月日（年）",
    "資格取得年月日（月）", "資格取得年月日（日）", "離職等年月日（元号）",
    "離職等年月日（年）", "離職等年月日（月）", "離職等年月日（日）",
    "喪失原因", "離職票交付希望", "喪失時被保険者種類",
    "新氏名フリガナ（カタカナ）", "新氏名", "補充採用予定の有無",
    "被保険者氏名フリガナ（カタカナ）", "被保険者氏名", "性別",
    "生年月日（元号）", "生年月日（年）", "生年月日（月）", "生年月日（日）",
    "被保険者の住所又は居所", "事業所名称", "氏名変更年月日（元号）",
    "氏名変更年月日（年）", "氏名変更年月日（月）", "氏名変更年月日（日）",
    "被保険者でなくなったことの原因", "１週間の所定労働時間（時間）",
    "１週間の所定労働時間（分）", "あて先", "被保険者氏名（ローマ字）",
    "国籍・地域", "国籍地域コード", "在留資格", "在留資格コード",
    "在留期間（年）", "在留期間（月）", "在留期間（日）", "在留カード番号",
    "派遣・請負就労区分", "備考欄（審査者）", "確認通知年月日（元号）",
    "確認通知年月日（年）", "確認通知年月日（月）", "確認通知年月日（日）",
    "申請者用自由入力欄",
]

_CERT_INTRO_HEADER = [
    "被保険者番号4桁（離職証明書）", "被保険者番号6桁（離職証明書）",
    "被保険者番号CD（離職証明書）", "事業所番号（安定所番号）（離職証明書）",
    "事業所番号（一連番号）（離職証明書）", "事業所番号（CD）（離職証明書）",
    "離職者氏名フリガナ（カタカナ）", "離職者氏名", "離職年月日（元号）",
    "離職年月日（年）", "離職年月日（月）", "離職年月日（日）",
    "事業所名称（離職証明書）", "事業所所在地（離職証明書）",
    "事業所電話番号（市外局番）", "事業所電話番号（市内局番）",
    "事業所電話番号（加入者番号）", "離職者郵便番号（配達局番号）",
    "離職者郵便番号（町域番号）", "離職者の住所又は居所",
    "離職者電話番号（市外局番）", "離職者電話番号（市内局番）",
    "離職者電話番号（加入者番号）", "事業主住所", "事業主氏名（上段）",
    "事業主氏名（下段）", "離職日の翌日（月）", "離職日の翌日（日）",
]


def _wage_block_header(n: int) -> list[str]:
    s = f"{n:02d}"
    if n == 1:
        names = [
            "被保険者期間算定対象期間開始（月）", "被保険者期間算定対象期間開始（日）",
            "賃金支払基礎日数", "賃金支払対象期間開始（月）",
            "賃金支払対象期間開始（日）", "賃金支払対象期間基礎日数",
            "賃金額Ａ", "賃金額Ｂ", "賃金額計", "賃金支払備考",
        ]
    else:
        names = [
            "被保険者期間算定対象期間開始（月）", "被保険者期間算定対象期間開始（日）",
            "被保険者期間算定対象期間終了（月）", "被保険者期間算定対象期間終了（日）",
            "短期雇用特例被保険者（月）", "賃金支払基礎日数",
            "賃金支払対象期間開始（月）", "賃金支払対象期間開始（日）",
            "賃金支払対象期間終了（月）", "賃金支払対象期間終了（日）",
            "賃金支払対象期間基礎日数", "賃金額Ａ", "賃金額Ｂ", "賃金額計",
            "賃金支払備考",
        ]
    return [name + s for name in names]


# 離職理由の選択群（選択項目20 + 詳細項目33 = 53項目）。
# (項目行の文言, 従業員データのキー)
REASON_FIELDS: list[tuple[str, str]] = [
    ("選択１－１", "separation_reason_select_1_1"),
    ("選択１－２", "separation_reason_select_1_2"),
    ("選択２", "separation_reason_select_2"),
    ("選択３－１", "separation_reason_select_3_1"),
    ("選択３－２", "separation_reason_select_3_2"),
    ("選択３－３", "separation_reason_select_3_3"),
    ("選択３－４", "separation_reason_select_3_4"),
    ("選択４－１", "separation_reason_select_4_1"),
    ("選択４－２", "separation_reason_select_4_2"),
    ("選択４－３－１", "separation_reason_select_4_3_1"),
    ("選択４－３－２", "separation_reason_select_4_3_2"),
    ("選択５－１－１", "separation_reason_select_5_1_1"),
    ("選択５－１－２", "separation_reason_select_5_1_2"),
    ("選択５－１－３", "separation_reason_select_5_1_3"),
    ("選択５－１－４", "separation_reason_select_5_1_4"),
    ("選択５－１－５", "separation_reason_select_5_1_5"),
    ("選択５－１－６", "separation_reason_select_5_1_6"),
    ("選択５－１－７", "separation_reason_select_5_1_7"),
    ("選択５－２", "separation_reason_select_5_2"),
    ("選択６", "separation_reason_select_6"),
    ("選択２（定年年齢）", "separation_reason_2_retirement_age"),
    ("選択２（定年後の継続雇用）", "separation_reason_2_continued_employment"),
    ("選択２（継続雇用の事由）", "separation_reason_2_continued_reason"),
    ("選択２（具体的理由）", "separation_reason_2_detail"),
    ("選択３－１（１回の契約期間）", "separation_reason_3_1_contract_period"),
    ("選択３－１（通算契約期間）", "separation_reason_3_1_total_period"),
    ("選択３－１（契約更新回数）", "separation_reason_3_1_renewal_count"),
    ("選択３－１（上限短縮による離職）", "separation_reason_3_1_limit_shortened"),
    ("選択３－１（規定上限による離職）", "separation_reason_3_1_rule_limit"),
    ("選択３－１（雇用期限による離職）", "separation_reason_3_1_employment_deadline"),
    ("選択３－１（通算契約期間の上限による離職）", "separation_reason_3_1_total_limit"),
    ("選択３－１（上限の定めの有無）", "separation_reason_3_1_limit_clause"),
    ("選択３－２（労働者種別）", "separation_reason_3_2_worker_type"),
    ("選択３－２－１（１回の契約期間）", "separation_reason_3_2_1_contract_period"),
    ("選択３－２－１（通算契約期間）", "separation_reason_3_2_1_total_period"),
    ("選択３－２－１（契約更新回数）", "separation_reason_3_2_1_renewal_count"),
    ("選択３－２－１（確約合意の有無）", "separation_reason_3_2_1_promise"),
    ("選択３－２－１（明示の有無）", "separation_reason_3_2_1_notice"),
    ("選択３－２－１（雇止め通知の有無）", "separation_reason_3_2_1_termination_notice"),
    ("選択３－２－１（不更新条項の追加の有無）", "separation_reason_3_2_1_nonrenewal_clause"),
    ("選択３－２－１（労働者からの申出）", "separation_reason_3_2_1_worker_request"),
    ("選択３－２－２（１回の契約期間）", "separation_reason_3_2_2_contract_period"),
    ("選択３－２－２（通算契約期間）", "separation_reason_3_2_2_total_period"),
    ("選択３－２－２（契約更新回数）", "separation_reason_3_2_2_renewal_count"),
    ("選択３－２－２（確約合意の有無）", "separation_reason_3_2_2_promise"),
    ("選択３－２－２（明示の有無）", "separation_reason_3_2_2_notice"),
    ("選択３－２－２（労働者からの申出）", "separation_reason_3_2_2_worker_request"),
    ("選択３－２－２（派遣就業指示の選択）", "separation_reason_3_2_2_dispatch_instruction"),
    ("選択４－３－２（具体的理由）", "separation_reason_4_3_2_detail"),
    ("選択５－１－５（教育訓練の有無）", "separation_reason_5_1_5_training"),
    ("選択５－１－６（所在地）", "separation_reason_5_1_6_location"),
    ("選択５－１－７（具体的理由）", "separation_reason_5_1_7_detail"),
    ("選択６（具体的理由）", "separation_reason_6_detail"),
]

_ARI_TAIL_HEADER = (
    [
        "賃金に関する特記事項", "賃金に関する特記事項（続紙用）",
        "離職者署名（記載内容相違）", "作成年月日（元号）", "作成年月日（年）",
        "作成年月日（月）", "作成年月日（日）", "提出代行者・事務代理者の表示",
        "社会保険労務士氏名", "社会保険労務士電話番号（市外局番）",
        "社会保険労務士電話番号（市内局番）", "社会保険労務士電話番号（加入者番号）",
        "社労士付記欄", "社労士付記欄（続紙）",
    ]
    + [h for h, _ in REASON_FIELDS]
    + ["具体的事情記載欄", "異議の有無", "離職者署名", "申請者用自由入力欄"]
)

SOSHITSU_ARI_HEADER = (
    SOSHITSU_HEADER[:55]
    + _CERT_INTRO_HEADER
    + [h for n in range(1, 26) for h in _wage_block_header(n)]
    + _ARI_TAIL_HEADER
)

CSV_FILENAMES = {
    "shutoku": "10101-shutoku.csv",
    "soshitsu_nashi": "10191-soshitsu.csv",
    "soshitsu_ari": "10191-rishoku.csv",
}
VERSIONS = {"shutoku": "07", "soshitsu_nashi": "05", "soshitsu_ari": "01"}


def _kana(emp: dict, *keys: str) -> str:
    return to_halfwidth_kana(value_of(emp, *keys))


def _activity(value: str) -> str:
    return {"有": "001", "無": "002"}.get(value, value)


def _dispatch(value: str) -> str:
    return {"該当": "001", "非該当": "002"}.get(value, value)


def _management_rows(
    cfg: dict, version: str, filing_date: datetime.date, options: dict | None
) -> list[list[str]]:
    city = cfg_value(cfg, "company", "employment_code_city")
    symbol = cfg_value(cfg, "company", "employment_code_office")
    postal_head, postal_tail = cfg_postal(cfg)
    fd = [
        city,
        symbol,
        serial_option(options, "fd_serial", "serial"),
        filing_date.strftime("%Y%m%d"),
        "22223",
        version,
        value_of(options or {}, "xml_return") or "無",
    ]
    count = [
        value_of(options or {}, "sharoushi_name")
        or cfg_value(cfg, "company", "sharoushi_name"),
        "001",
    ]
    office = [
        city,
        symbol,
        cfg_value(cfg, "company", "employment_office_number"),
        postal_head,
        postal_tail,
        cfg_value(cfg, "company", "office_address", "employer_address")
        or dig(cfg, "applicant", "address"),
        cfg_value(cfg, "company", "office_name"),
        cfg_value(cfg, "company", "employer_name"),
        cfg_phone_joined(cfg),
        digits(cfg_value(cfg, "company", "insured_number_4")),
        digits(cfg_value(cfg, "company", "insured_number_6")),
        digits(cfg_value(cfg, "company", "insured_number_cd")),
    ]
    return [FD_HEADER, fd, ["[kanri]"], OFFICE_COUNT_HEADER, count,
            OFFICE_HEADER, office, ["[data]"]]


def _office_numbers(cfg: dict) -> tuple[str, str, str]:
    return (
        digits(cfg_value(cfg, "company", "insured_number_4")),
        digits(cfg_value(cfg, "company", "insured_number_6")),
        digits(cfg_value(cfg, "company", "insured_number_cd")),
    )


def _addressee(cfg: dict) -> str:
    return cfg_value(cfg, "company", "csv_addressee", "addressee")


def _shutoku_values(emp: dict, cfg: dict) -> list[str]:
    birth = wareki_parts(value_of(emp, "birth_date"))
    hire = wareki_parts(value_of(emp, "hire_date", "acquisition_date"))
    c_start = wareki_parts(value_of(emp, "contract_start"))
    c_end = wareki_parts(value_of(emp, "contract_end"))
    expiry = western_parts(value_of(emp, "residence_expiry"))
    office = _office_numbers(cfg)
    return [
        "10101", "",
        digits(value_of(emp, "my_number")),
        digits(value_of(emp, "insured_number_4")),
        digits(value_of(emp, "insured_number_6")),
        digits(value_of(emp, "insured_number_cd")),
        value_of(emp, "acquisition_type"),
        value_of(emp, "name"),
        _kana(emp, "name_kana"),
        value_of(emp, "changed_name"),
        _kana(emp, "changed_name_kana"),
        value_of(emp, "sex"),
        *birth,
        *office,
        *hire,
        value_of(emp, "cause"),
        value_of(emp, "wage_type"),
        digits(value_of(emp, "wage_monthly")),
        value_of(emp, "employment_type"),
        value_of(emp, "occupation"),
        value_of(emp, "route"),
        "", "",
        value_of(emp, "work_hours_h").zfill(2) if value_of(emp, "work_hours_h") else "",
        value_of(emp, "work_hours_m").zfill(2) if value_of(emp, "work_hours_m") else "",
        value_of(emp, "contract_fixed"),
        *c_start,
        *c_end,
        value_of(emp, "contract_renewal"),
        cfg_value(cfg, "company", "office_name"),
        value_of(emp, "name_romaji"),
        value_of(emp, "nationality"),
        digits(value_of(emp, "nationality_code")),
        value_of(emp, "residence_status"),
        digits(value_of(emp, "residence_status_code")),
        *expiry,
        _activity(value_of(emp, "qualified_activity")),
        value_of(emp, "residence_card_number"),
        _dispatch(value_of(emp, "dispatch_type")),
        value_of(emp, "remarks"),
        _addressee(cfg),
        "", "", "", "", "",
        value_of(emp, "free_input"),
    ]


def _soshitsu_base_values(emp: dict, cfg: dict, ticket: str) -> list[str]:
    """喪失届の先頭55項目（離職票あり・なし共通）。"""
    hire = wareki_parts(value_of(emp, "hire_date", "acquisition_date"))
    loss = wareki_parts(value_of(emp, "loss_date", "separation_date"))
    birth = wareki_parts(value_of(emp, "birth_date"))
    name_change = wareki_parts(value_of(emp, "name_change_date"))
    expiry = western_parts(value_of(emp, "residence_expiry"))
    office = _office_numbers(cfg)
    return [
        "10191", "",
        digits(value_of(emp, "my_number")),
        digits(value_of(emp, "insured_number_4")),
        digits(value_of(emp, "insured_number_6")),
        digits(value_of(emp, "insured_number_cd")),
        *office,
        *hire,
        *loss,
        value_of(emp, "loss_cause"),
        ticket,
        "",
        _kana(emp, "new_name_kana"),
        value_of(emp, "new_name"),
        value_of(emp, "replacement_plan"),
        _kana(emp, "name_kana"),
        value_of(emp, "name"),
        value_of(emp, "sex"),
        *birth,
        value_of(emp, "address"),
        cfg_value(cfg, "company", "office_name"),
        *name_change,
        value_of(emp, "loss_reason"),
        value_of(emp, "work_hours_h").zfill(2) if value_of(emp, "work_hours_h") else "",
        value_of(emp, "work_hours_m").zfill(2) if value_of(emp, "work_hours_m") else "",
        _addressee(cfg),
        value_of(emp, "name_romaji"),
        value_of(emp, "nationality"),
        digits(value_of(emp, "nationality_code")),
        value_of(emp, "residence_status"),
        digits(value_of(emp, "residence_status_code")),
        *expiry,
        value_of(emp, "residence_card_number"),
        _dispatch(value_of(emp, "dispatch_type")),
        "", "", "", "", "",
    ]


def _wage_block_values(emp: dict, n: int) -> list[str]:
    p = f"rishoku_wage_{n}_"
    if n == 1:
        keys = [
            "period_start_month", "period_start_day", "base_days",
            "pay_period_start_month", "pay_period_start_day",
            "pay_period_base_days", "amount_a", "amount_b", "amount_total",
            "remarks",
        ]
        fallbacks = {
            "base_days": ("wage_base_days_1",),
            "amount_a": ("wage_amount_a_1",),
            "amount_b": ("wage_amount_b_1",),
            "amount_total": ("wage_amount_total_1",),
        }
    else:
        keys = [
            "period_start_month", "period_start_day", "period_end_month",
            "period_end_day", "short_term_month", "base_days",
            "pay_period_start_month", "pay_period_start_day",
            "pay_period_end_month", "pay_period_end_day",
            "pay_period_base_days", "amount_a", "amount_b", "amount_total",
            "remarks",
        ]
        fallbacks = {}
    out = []
    for key in keys:
        v = value_of(emp, p + key, *fallbacks.get(key, ()))
        if key.startswith("amount"):
            v = digits(v)
        out.append(v)
    return out


def _soshitsu_ari_values(
    emp: dict, cfg: dict, filing_date: datetime.date
) -> list[str]:
    values = _soshitsu_base_values(emp, cfg, "1")
    loss_text = value_of(emp, "loss_date", "separation_date")
    loss = wareki_parts(loss_text)
    postal_head, postal_tail = split_postal_code(value_of(emp, "postal_code"))
    e_area, e_city, e_sub = phone_parts(emp)
    next_day = ""
    next_month = ""
    if loss_text:
        nd = datetime.date.fromisoformat(loss_text) + datetime.timedelta(days=1)
        next_month, next_day = str(nd.month), str(nd.day)
    office = _office_numbers(cfg)
    values += [
        digits(value_of(emp, "insured_number_4")),
        digits(value_of(emp, "insured_number_6")),
        digits(value_of(emp, "insured_number_cd")),
        *office,
        _kana(emp, "name_kana"),
        value_of(emp, "name"),
        *loss,
        cfg_value(cfg, "company", "office_name"),
        cfg_value(cfg, "company", "office_address", "employer_address"),
        *phone_parts(cfg.get("company", {}) if isinstance(cfg.get("company"), dict) else {}),
        postal_head,
        postal_tail,
        value_of(emp, "address"),
        e_area, e_city, e_sub,
        cfg_value(cfg, "company", "employer_address"),
        cfg_value(cfg, "company", "employer_name"),
        value_of(emp, "employer_name_lower")
        or cfg_value(cfg, "company", "employer_name_lower"),
        next_month,
        next_day,
    ]
    for n in range(1, 26):
        values += _wage_block_values(emp, n)
    created = wareki_parts(filing_date.isoformat())
    s_area, s_city, s_sub = phone_parts(emp, "sharoushi_")
    values += [
        value_of(emp, "wage_special_notes"),
        value_of(emp, "wage_special_notes_continuation"),
        value_of(emp, "rishoku_signature_difference"),
        *created,
        value_of(emp, "sharoushi_display"),
        value_of(emp, "sharoushi_name"),
        s_area, s_city, s_sub,
        value_of(emp, "sharoushi_notes"),
        value_of(emp, "sharoushi_notes_continuation"),
    ]
    for header, key in REASON_FIELDS:
        values.append(value_of(emp, key, header))
    values += [
        value_of(emp, "separation_reason"),
        value_of(emp, "separation_objection"),
        value_of(emp, "separation_signature"),
        value_of(emp, "free_input"),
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
    rows = _management_rows(cfg, VERSIONS[kind], filing_date, options)
    if kind == "shutoku":
        rows.append(SHUTOKU_HEADER)
        rows += [_shutoku_values(e, cfg) for e in employees]
    elif kind == "soshitsu_nashi":
        rows.append(SOSHITSU_HEADER)
        rows += [
            _soshitsu_base_values(e, cfg, "2") + [value_of(e, "free_input")]
            for e in employees
        ]
    else:
        rows.append(SOSHITSU_ARI_HEADER)
        rows += [_soshitsu_ari_values(e, cfg, filing_date) for e in employees]
    return encode_rows(rows)


def build_shutoku_renki_csv(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> bytes:
    """取得届（連記式）の公式CSV（10101-shutoku.csv の中身）。"""
    return _build("shutoku", employees, cfg, filing_date, options)


def build_soshitsu_nashi_csv(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> bytes:
    """喪失届（連記式・離職票交付なし）の公式CSV（10191-soshitsu.csv）。"""
    return _build("soshitsu_nashi", employees, cfg, filing_date, options)


def build_soshitsu_ari_csv(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> bytes:
    """喪失届（連記式・離職票交付あり）の公式CSV（10191-rishoku.csv）。"""
    return _build("soshitsu_ari", employees, cfg, filing_date, options)


def soshitsu_variant(employees: list[dict], options: dict | None) -> str:
    """喪失（連記式）のCSVバリアントを決める。

    options の csv_variant / separation_ticket が優先。無ければ
    全員が separation_ticket="2" のときだけ交付なし、それ以外
    （未指定含む）は交付ありとして扱う。
    """
    forced = value_of(options or {}, "csv_variant", "separation_ticket")
    if forced in ("soshitsu_nashi", "nashi", "2"):
        return "soshitsu_nashi"
    if forced in ("soshitsu_ari", "ari", "1"):
        return "soshitsu_ari"
    if employees and all(
        value_of(e, "separation_ticket") == "2" for e in employees
    ):
        return "soshitsu_nashi"
    return "soshitsu_ari"


def build_soshitsu_renki_csv(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> bytes:
    """喪失届（連記式）の公式CSV。バリアントは soshitsu_variant で決まる。"""
    if soshitsu_variant(employees, options) == "soshitsu_nashi":
        return build_soshitsu_nashi_csv(employees, cfg, filing_date, options)
    return build_soshitsu_ari_csv(employees, cfg, filing_date, options)


def build_shutoku_renki_csv_file(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> tuple[str, bytes]:
    return CSV_FILENAMES["shutoku"], build_shutoku_renki_csv(
        employees, cfg, filing_date, options
    )


def build_soshitsu_renki_csv_file(
    employees: list[dict],
    cfg: dict,
    filing_date: datetime.date | None = None,
    options: dict | None = None,
) -> tuple[str, bytes]:
    variant = soshitsu_variant(employees, options)
    if variant == "soshitsu_nashi":
        return CSV_FILENAMES[variant], build_soshitsu_nashi_csv(
            employees, cfg, filing_date, options
        )
    return CSV_FILENAMES[variant], build_soshitsu_ari_csv(
        employees, cfg, filing_date, options
    )
