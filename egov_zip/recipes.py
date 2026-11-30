"""レシピ: 手続きごとに必要な項目の定義。

設計思想（docs/design-philosophy.md「レシピと材料の分離」）:
  本モジュールは「何が必要か」だけを提供する。実データは保持しない。
  項目キーは generate_zip が受け取る従業員オブジェクトの英語キーと
  完全に一致する（employees.normalize_employee の正規化後キー）。

二重管理の回避:
  - 日本語ラベルは employees.HEADER_MAP の逆引きから導出する。
  - 手続きの存在・名称・実装状況は procedures.PROCEDURES から導出する。
  - 本モジュールが持つのは「どの手続きでどのキーが要るか」と
    「型・形式・取得ヒント」という、ビルダー実装にしか無い付加情報のみ。
    各手続きのキー一覧は対応ビルダー（forms*.py / csv_*.py）が
    実際に読むキーと一致させること。tests/test_recipes.py が
    実装済み手続きの網羅とキーの実在（HEADER_MAP / 既知キー）を検証する。
"""

from __future__ import annotations

from .employees import HEADER_MAP
from .procedures import PROCEDURES, get_procedure

# HEADER_MAP の逆引き（最初に現れた日本語見出しをラベルとする）
_LABELS: dict[str, str] = {}
for _jp, _en in HEADER_MAP.items():
    _LABELS.setdefault(_en, _jp)

# ---------------------------------------------------------------------------
# 項目ごとの付加メタ情報（型・形式・ヒントが推論と異なるものだけ明示）
# (type, format, source_hint)
# ---------------------------------------------------------------------------
_META: dict[str, tuple[str, str, str]] = {
    "name": ("string", "全角氏名（姓と名の間は全角スペース可）", "労働者名簿・雇用契約書の氏名"),
    "name_kana": ("string", "全角カタカナ", "労働者名簿のフリガナ欄"),
    "sex": ("code", "1=男 / 2=女", "労働者名簿の性別"),
    "birth_date": ("date", "YYYY-MM-DD", "住民票・マイナンバーカード・労働者名簿の生年月日"),
    "my_number": ("string", "数字12桁（ハイフンなし）", "マイナンバーカード/通知カード。個人番号台帳"),
    "basic_pension_number": ("string", "数字10桁（基礎年金番号）", "年金手帳・基礎年金番号通知書"),
    "employee_id": ("string", "任意の社内ID", "給与システムの社員番号。マスク分割時の突合キー"),
    "hire_date": ("date", "YYYY-MM-DD", "雇用契約書の雇入日/資格取得日"),
    "loss_date": ("date", "YYYY-MM-DD（資格喪失日=退職日の翌日が原則）", "退職届・雇用契約書の退職日"),
    "postal_code": ("string", "NNN-NNNN または数字7桁", "住民票の郵便番号"),
    "address": ("string", "住所（漢字）", "住民票の住所"),
    "wage_monthly": ("integer", "円単位の整数（千円単位ではない）", "賃金台帳・雇用契約書の賃金月額"),
    "remuneration_currency": ("integer", "円単位の整数", "給与台帳の通貨による報酬月額"),
    "remuneration_in_kind": ("integer", "円単位の整数", "給与台帳の現物による報酬額"),
    "remuneration_total": ("integer", "円単位の整数（通貨+現物の合計でも可）", "給与台帳の報酬月額合計"),
    "work_hours_h": ("integer", "1週間の所定労働時間の時間部分", "雇用契約書の所定労働時間"),
    "work_hours_m": ("integer", "1週間の所定労働時間の分部分（0-59）", "雇用契約書の所定労働時間"),
    "contract_fixed": ("code", "有 / 無", "雇用契約書の契約期間の定め"),
    "contract_renewal": ("code", "有 / 無（コード値）", "雇用契約書の更新条項"),
    "insured_number_4": ("string", "数字4桁（雇用保険被保険者番号の前半）", "雇用保険被保険者証の番号"),
    "insured_number_6": ("string", "数字6桁（雇用保険被保険者番号の中間）", "雇用保険被保険者証の番号"),
    "insured_number_cd": ("string", "数字1桁（チェックデジット）", "雇用保険被保険者証の番号"),
    "separation_ticket": ("code", "1=交付あり / 2=交付なし", "離職票交付希望の確認結果"),
    "payment_periods": ("array_of_objects", "最大3件。各要素: year_month(YYYY-MM), wage_amount(円), reduced_days(日数), deemed_wage(円)", "賃金台帳の支給対象月ごとの賃金額"),
    "unit_periods": ("array_of_objects", "最大3件。各要素: start/end(YYYY-MM-DD), work_days, work_hours, wage_amount(円)", "賃金台帳・勤務実績の支給単位期間ごとの実績"),
}

_DATE_SUFFIX = ("_date",)
_YM_KEYS = ("_ym", "_month", "revision_ym", "apply_ym")


def _infer(key: str) -> tuple[str, str, str]:
    if key in _META:
        return _META[key]
    if key.endswith(_DATE_SUFFIX) or key in ("childbirth_date",):
        return ("date", "YYYY-MM-DD", "対象イベントの日付（契約書・届出・台帳で確認）")
    if any(s in key for s in _YM_KEYS):
        return ("string", "YYYY-MM（年月）または MM（月）※項目による", "給与台帳の対象年月")
    if any(s in key for s in ("_type", "_cause", "_reason_code", "sex", "_code")) or key in (
        "cause", "route", "change_type", "raise_type", "benefit_type", "jurisdiction",
        "occupation", "wage_type",
    ):
        return ("code", "様式で定められたコード値（文字列）", "様式の記入要領・前回届出の控えでコードを確認")
    if any(s in key for s in ("wage", "amount", "remuneration", "income", "pay_", "bonus", "currency", "in_kind")):
        return ("integer", "円単位の整数", "賃金台帳・給与台帳の金額欄")
    if any(s in key for s in ("_days", "base_days")):
        return ("integer", "日数（整数）", "賃金台帳の基礎日数欄・出勤簿")
    if key.endswith(("_h", "_m")) or "work_hours" in key:
        return ("integer", "整数", "雇用契約書の所定労働時間")
    if "kana" in key:
        return ("string", "全角カタカナ", "名簿・台帳のフリガナ欄")
    if "number" in key or "postal" in key or "phone" in key:
        return ("string", "数字文字列（ハイフンは項目仕様に従う）", "証書・通知書・台帳の番号欄")
    return ("string", "文字列", "労働者名簿・雇用契約書・給与台帳の該当欄")


def _field(key: str, required: bool, note: str = "") -> dict:
    typ, fmt, hint = _infer(key)
    label = _LABELS.get(key, key)
    f: dict = {
        "key": key,
        "label": label,
        "description": label if label != key else key,
        "type": typ,
        "required": required,
        "format": fmt,
        "source_hint": hint,
    }
    if key == "my_number" or key.endswith("_my_number"):
        mn_note = (
            "マイナンバーはデフォルトOFF: generate_zip は include_my_number=true / "
            "CLI は --include-my-number の明示オプトイン時のみ生成に流し、"
            "既定では取り除く。推奨はAIに渡さず公式アプリ読込後に申請画面で入力"
        )
        note = f"{note}。{mn_note}" if note else mn_note
    if note:
        f["note"] = note
    return f


def _fields(spec: list) -> list[dict]:
    out = []
    for item in spec:
        if isinstance(item, str):
            out.append(_field(item, True))
        else:
            key, required, *rest = item
            out.append(_field(key, required, rest[0] if rest else ""))
    return out


# 共通の被保険者コア（雇用保険系）
_EI_CORE = ["name", "name_kana", "sex", "birth_date"]
_EI_NUMBER = [("insured_number_4", False), ("insured_number_6", False), ("insured_number_cd", False)]
_FOREIGN = [
    ("name_romaji", False, "外国籍の場合のみ"),
    ("residence_card_number", False, "外国籍の場合のみ"),
    ("residence_expiry", False, "外国籍の場合のみ。在留期間満了日"),
    ("nationality", False, "外国籍の場合のみ"),
    ("residence_status", False, "外国籍の場合のみ"),
    ("qualified_activity", False, "外国籍の場合のみ"),
    ("dispatch_type", False, "派遣・請負の場合のみ"),
]

# ---------------------------------------------------------------------------
# 手続き -> 従業員フィールド仕様
# 文字列のみ = 必須、タプル = (key, required, note?)
# ---------------------------------------------------------------------------
PROCEDURE_FIELDS: dict[str, list] = {
    "shutoku": _EI_CORE + [
        ("my_number", False), "acquisition_type", "hire_date", "cause",
        "wage_type", "wage_monthly", "employment_type", "occupation", "route",
        "work_hours_h", "work_hours_m", "contract_fixed",
        ("contract_start", False, "contract_fixed=有 の場合に必須"),
        ("contract_end", False, "contract_fixed=有 の場合に必須"),
        ("contract_renewal", False, "contract_fixed=有 の場合"),
        ("insured_number_4", False, "再取得等で既存番号がある場合"),
        ("insured_number_6", False), ("insured_number_cd", False),
        ("remarks", False),
    ] + _FOREIGN,
    "soshitsu_ari": _EI_CORE + _EI_NUMBER + [
        "hire_date", "loss_date", "loss_cause", "loss_reason",
        ("separation_ticket", False, "本手続きでは交付あり。省略時は様式既定"),
        ("separation_reason", False, "離職証明書（F02）の具体的事情・事業主用記載欄"),
        ("employment_type", False), ("work_hours_h", False), ("work_hours_m", False),
        ("my_number", False), ("address", False), ("remarks", False),
        ("wage_base_days_1", False, "離職証明書F02・賃金支払状況等1の最初のブロックのみ生成対象"),
        ("wage_amount_a_1", False, "同上"), ("wage_amount_b_1", False, "同上"),
        ("wage_amount_total_1", False, "同上"),
    ],
    "soshitsu_nashi": _EI_CORE + _EI_NUMBER + [
        "hire_date", "loss_date", "loss_cause", "loss_reason",
        ("separation_reason", False), ("employment_type", False),
        ("work_hours_h", False), ("work_hours_m", False),
        ("my_number", False), ("address", False), ("remarks", False),
        # separation_ticket はビルダーが "2" に固定するためレシピには含めない
    ],
    "henko": [
        # 従業員ではなく「変更レコード」1件を employees に入れる手続き
        "change_type", "change_date",
        ("new_office_name", False, "変更区分により該当する変更後項目のみ必須"),
        ("new_postal_code", False), ("new_office_address", False),
        ("old_office_name", False), ("old_office_address", False),
        ("old_office_name_kana", False), ("old_office_address_kana", False),
        ("office_name_kana", False), ("establishment_date", False),
        ("establishment_type", False), ("office_type", False), ("industry", False),
        ("new_employer_address", False), ("new_employer_address_kana", False),
        ("new_employer_org_name", False), ("new_employer_org_kana", False),
        ("new_employer_name", False), ("new_employer_name_kana", False),
        ("business_overview_after", False), ("change_reason", False),
        ("business_start_date", False), ("business_abolition_date", False),
        ("regular_workers", False), ("ei_department", False), ("ei_section", False),
        ("labor_insurance_missing", False),
        ("wage_closing_day", False), ("wage_pay_day", False), ("wage_pay_timing", False),
        ("health_insurance", False), ("pension_insurance", False), ("workers_comp", False),
        ("insured_daily", False), ("insured_general", False), ("remarks", False),
    ],
    "shutoku_renki": _EI_CORE + [
        ("my_number", False), "acquisition_type", "hire_date", "cause",
        "wage_type", "wage_monthly", "employment_type", "occupation", "route",
        "work_hours_h", "work_hours_m", "contract_fixed",
        ("contract_start", False), ("contract_end", False), ("contract_renewal", False),
        ("insured_number_4", False), ("insured_number_6", False), ("insured_number_cd", False),
        ("postal_code", False), ("address", False), ("remarks", False),
        ("changed_name", False), ("changed_name_kana", False),
        ("new_name", False), ("new_name_kana", False), ("name_change_date", False),
        ("free_input", False),
    ] + _FOREIGN + [
        ("nationality_code", False, "外国籍の場合。コード値"),
        ("residence_status_code", False, "外国籍の場合。コード値"),
    ],
    "soshitsu_renki": _EI_CORE + _EI_NUMBER + [
        "hire_date", "loss_date", "loss_cause",
        ("loss_reason", False), ("separation_reason", False),
        ("separation_ticket", False, "csv_options.csv_variant でも交付あり/なしを切替可"),
        ("separation_date", False), ("my_number", False),
        ("postal_code", False), ("address", False), ("remarks", False),
        ("replacement_plan", False), ("free_input", False),
        ("wage_base_days_1", False, "CSVの賃金ブロックは複数月分あり得る。詳細は csv_renki の仕様参照"),
        ("wage_amount_a_1", False), ("wage_amount_b_1", False), ("wage_amount_total_1", False),
    ],
    "kenpo_shutoku": [
        "name", "name_kana", "birth_date",
        ("sex", False, "kenpo_type 未指定時に種別として流用される"),
        ("kenpo_type", False, "種別コード。未指定なら sex を流用"),
        ("kenpo_acquisition_type", False),
        ("my_number", False, "my_number または basic_pension_number のいずれか必須"),
        ("basic_pension_number", False, "同上"),
        ("hire_date", False, "kenpo_shutoku_date 未指定時に取得日として使用"),
        ("kenpo_shutoku_date", False, "取得該当年月日"),
        "remuneration_currency", ("remuneration_in_kind", False),
        ("remuneration_total", False, "未指定時は remuneration_monthly でも可"),
        ("remuneration_monthly", False),
        ("insured_sort_number", False), ("postal_code", False), ("address", False),
    ],
    "kenpo_sousitsu": [
        "name", "name_kana", "birth_date",
        ("my_number", False, "my_number または basic_pension_number のいずれか必須"),
        ("basic_pension_number", False, "同上"),
        "loss_date", "loss_cause",
        ("retirement_date", False), ("death_date", False, "死亡による喪失の場合"),
        ("not_applicable_date", False), ("insured_sort_number", False),
    ],
    "korei_keizoku": [
        "name", "name_kana", "hire_date",
        ("insured_number_4", False), ("insured_number_6", False), ("insured_number_cd", False),
        "benefit_type", ("jurisdiction", False), "eligibility_date",
        "wage_monthly_75", "wage_monthly_61",
        ("payment_periods", False, "支給対象月ごとの賃金支払状況。最大3件"),
        ("next_application_date", False), ("wage_notes", False), ("remarks", False),
    ],
    "ikuji_kyugyo": [
        "name", "name_kana", "hire_date",
        ("insured_number_4", False), ("insured_number_6", False), ("insured_number_cd", False),
        "application_start", "application_end", "leave_start_date", "childbirth_date",
        ("benefit_end_date", False), ("jurisdiction", False),
        ("unit_periods", False, "支給単位期間ごとの就業日数・時間・賃金額。最大3件"),
        ("return_date", False), ("wage_notes", False), ("remarks", False),
    ],
    "shozoku_sentaku": [
        "name", "name_kana", "birth_date",
        ("my_number", False), ("basic_pension_number", False),
        ("insured_sort_number", False), ("hire_date", False), ("kenpo_shutoku_date", False),
        ("postal_code", False), ("address", False), ("phone", False),
        ("standard_remuneration_kenpo", False), ("standard_remuneration_kousei", False),
        ("remuneration_currency", False), ("remuneration_in_kind", False), ("remuneration_total", False),
        # 選択事業所ブロック（必須）
        "selected_office_symbol_prefecture", "selected_office_symbol_municipality",
        "selected_office_symbol_office", "selected_office_insured_number",
        "selected_office_name", "selected_office_address",
        ("selected_office_acquisition_date", False), ("selected_office_loss_date", False),
        ("selected_office_remuneration_currency", False),
        ("selected_office_remuneration_in_kind", False),
        ("selected_office_remuneration_total", False),
        # 非選択事業所1・2（該当がある場合のみ）
        ("unselected_office1_symbol_prefecture", False), ("unselected_office1_symbol_municipality", False),
        ("unselected_office1_symbol_office", False), ("unselected_office1_insured_number", False),
        ("unselected_office1_name", False), ("unselected_office1_address", False),
        ("unselected_office1_acquisition_date", False), ("unselected_office1_loss_date", False),
        ("unselected_office1_remuneration_currency", False),
        ("unselected_office1_remuneration_in_kind", False),
        ("unselected_office1_remuneration_total", False),
        ("unselected_office2_symbol_prefecture", False), ("unselected_office2_symbol_municipality", False),
        ("unselected_office2_symbol_office", False), ("unselected_office2_insured_number", False),
        ("unselected_office2_name", False), ("unselected_office2_address", False),
        ("unselected_office2_acquisition_date", False), ("unselected_office2_loss_date", False),
        ("unselected_office2_remuneration_currency", False),
        ("unselected_office2_remuneration_in_kind", False),
        ("unselected_office2_remuneration_total", False),
    ],
    "santei": [
        "name", "name_kana", "birth_date",
        ("pension_number", False, "被保険者整理番号（insured_sort_number でも可）"),
        ("insured_sort_number", False),
        "santei_apply_ym",
        ("previous_amount_kenpo", False), ("previous_amount_nenkin", False),
        ("previous_revision_ym", False), ("raise_month", False), ("raise_type", False),
        ("retroactive_month", False), ("retroactive_amount", False),
        "santei_m4_base_days", "santei_m4_currency", ("santei_m4_in_kind", False), ("santei_m4_total", False, "未指定時は通貨+現物で自動計算"),
        "santei_m5_base_days", "santei_m5_currency", ("santei_m5_in_kind", False), ("santei_m5_total", False),
        "santei_m6_base_days", "santei_m6_currency", ("santei_m6_in_kind", False), ("santei_m6_total", False),
        ("pay_total", False, "未指定時は3か月合計で自動計算"), ("pay_average", False),
        ("pay_average_adjusted", False), ("my_number", False), ("basic_pension_number", False),
        ("remarks", False), ("over70_only", False), ("santei_month_70", False),
    ],
    "gekkan_henko": [
        "name", "name_kana", "birth_date",
        ("pension_number", False), ("insured_sort_number", False),
        "gekkan_revision_ym",
        ("previous_amount_kenpo", False), ("previous_amount_nenkin", False),
        ("previous_revision_ym", False), ("raise_month", False), ("raise_type", False),
        ("retroactive_month", False), ("retroactive_amount", False),
        "gekkan_m1_base_days", "gekkan_m1_currency", ("gekkan_m1_in_kind", False), ("gekkan_m1_total", False),
        "gekkan_m2_base_days", "gekkan_m2_currency", ("gekkan_m2_in_kind", False), ("gekkan_m2_total", False),
        "gekkan_m3_base_days", "gekkan_m3_currency", ("gekkan_m3_in_kind", False), ("gekkan_m3_total", False),
        ("pay_total", False), ("pay_average", False), ("pay_average_adjusted", False),
        ("my_number", False), ("basic_pension_number", False), ("remarks", False), ("over70_only", False),
    ],
    "shoyo": [
        "name", "name_kana", "birth_date",
        ("pension_number", False), ("insured_sort_number", False),
        "bonus_date", "bonus_currency", ("bonus_in_kind", False),
        ("bonus_total", False, "未指定時は通貨+現物で自動計算"),
        ("my_number", False), ("basic_pension_number", False),
        ("remarks", False), ("over70_only", False),
    ],
    "hifuyosha": [
        "name", "name_kana", "birth_date", "sex",
        ("my_number", False), ("basic_pension_number", False),
        ("pension_number", False), ("insured_sort_number", False),
        ("income", False, "被保険者の収入"), ("postal_code", False), ("address", False),
        "change_type",
        ("employer_confirmation", False), ("intent_confirmed", False),
        ("issue_card_spouse", False), ("issue_card_dependent1", False), ("issue_card_dependent2", False),
        # 配偶者パート（spouse_ 接頭辞。csv_nenkin._hifuyosha_record が読むキー）
        ("spouse_name", False), ("spouse_name_kana", False), ("spouse_birth_date", False),
        ("spouse_my_number", False), ("spouse_basic_pension_number", False),
        ("spouse_postal_code", False), ("spouse_address", False),
        ("spouse_filing_date", False), ("spouse_sex_relation", False),
        ("spouse_foreign_nationality", False), ("spouse_living_together", False),
        ("spouse_became_dependent_date", False), ("spouse_became_reason_code", False),
        ("spouse_occupation", False), ("spouse_income", False), ("spouse_annual_income", False),
        ("spouse_ceased_dependent_date", False), ("spouse_death_date", False), ("spouse_remarks", False),
        # その他の被扶養者1パート（dependent1_ 接頭辞）
        ("dependent1_name", False), ("dependent1_name_kana", False), ("dependent1_birth_date", False),
        ("dependent1_my_number", False), ("dependent1_postal_code", False), ("dependent1_address", False),
        ("dependent1_number", False), ("dependent1_sex", False), ("dependent1_relation_code", False),
        ("dependent1_income", False), ("dependent1_became_dependent_date", False),
        ("dependent1_ceased_dependent_date", False), ("dependent1_remarks", False),
    ],
}

# generate_zip の会社設定（company_config_path の YAML）側のレシピ
_COMMON_COMPANY = [
    ("company.office_name", True, "事業所名称"),
    ("company.employer_name", True, "事業主氏名/名称"),
    ("company.employer_address", True, "事業主住所/事業所所在地"),
    ("company.phone_area", False, "電話番号（市外局番）"),
    ("company.phone_city", False, "電話番号（市内局番）"),
    ("company.phone_subscriber", False, "電話番号（加入者番号）"),
    ("company.addressee", False, "あて先（管轄ハローワーク所長・年金事務所等）"),
    ("company.corporate_number", False, "法人番号（数字13桁）"),
    ("applicant.name", True, "申請者氏名（kousei.xml）"),
    ("applicant.organization", False, "申請者の法人団体名"),
    ("applicant.postal_code", False, "申請者郵便番号"),
    ("applicant.address", False, "申請者住所"),
    ("applicant.phone", False, "申請者電話番号"),
    ("submission.office_name", False, "提出先名称"),
    ("submission.office_id", False, "提出先ID（e-Gov提出先一覧で確認）"),
]
_COMPANY_EXTRA: dict[str, list] = {
    "shutoku": [("company.insured_number_4", False, ""), ("company.insured_number_6", False, ""), ("company.insured_number_cd", False, "")],
    "santei": [("company.pension_code_pref", True, "年金事業所整理記号・都道府県コード"), ("company.pension_code_city", True, ""), ("company.pension_code_office", True, ""), ("company.pension_office_number", False, "")],
    "gekkan_henko": [("company.pension_code_pref", True, ""), ("company.pension_code_city", True, ""), ("company.pension_code_office", True, ""), ("company.pension_office_number", False, "")],
    "shoyo": [("company.pension_code_pref", True, ""), ("company.pension_code_city", True, ""), ("company.pension_code_office", True, ""), ("company.pension_office_number", False, "")],
    "hifuyosha": [("company.pension_code_pref", True, ""), ("company.pension_code_city", True, ""), ("company.pension_code_office", True, ""), ("company.pension_office_number", False, "")],
    "kenpo_shutoku": [("company.kenpo_symbol_prefecture", False, "健保事業所整理記号"), ("company.kenpo_symbol_municipality", False, ""), ("company.kenpo_symbol_office", False, ""), ("company.pension_office_number", False, "")],
    "kenpo_sousitsu": [("company.kenpo_symbol_prefecture", False, ""), ("company.kenpo_symbol_municipality", False, ""), ("company.kenpo_symbol_office", False, ""), ("company.pension_office_number", False, "")],
    "shutoku_renki": [("company.employment_code_city", False, "CSV管理レコード用"), ("company.employment_code_office", False, ""), ("company.employment_office_number", False, "")],
    "soshitsu_renki": [("company.employment_code_city", False, ""), ("company.employment_code_office", False, ""), ("company.employment_office_number", False, "")],
}


def get_recipe(procedure_key: str) -> dict:
    proc = get_procedure(procedure_key)
    spec = PROCEDURE_FIELDS.get(procedure_key, [])
    company = [
        {"key": k, "required": req, "description": desc or k, "type": "string",
         "format": "YAML の company:/applicant:/submission: 配下に設定", "source_hint": "自社の事業所情報・前回申請の設定ファイル"}
        for k, req, desc in _COMMON_COMPANY + _COMPANY_EXTRA.get(procedure_key, [])
    ]
    recipe: dict = {
        "procedure": proc.key,
        "procedure_name": proc.name,
        "implemented": proc.implemented,
        "multi_person": proc.multi_person,
        "has_csv": proc.csv_builder is not None,
        "notes": proc.notes,
        "employee_fields": _fields(spec),
        "company_config_fields": company,
        "generate_arguments": [
            {"key": "filing_date", "type": "date", "required": False, "format": "YYYY-MM-DD", "description": "届出年月日（省略時は今日）"},
        ],
    }
    if proc.csv_builder is not None:
        recipe["generate_arguments"].append(
            {"key": "csv_options", "type": "object", "required": False,
             "description": "個人別CSVの任意指定: fd_serial/media_serial, xml_return（雇用保険のみ）, csv_variant（喪失連記式の交付切替）"}
        )
    if procedure_key == "henko":
        recipe["input_note"] = "employees には従業員ではなく変更レコード1件を入れる（様式側の入力値）。"
    return recipe


def all_recipes() -> list[dict]:
    return [get_recipe(k) for k, p in PROCEDURES.items() if p.implemented]


def known_field_keys() -> set[str]:
    keys: set[str] = set(_LABELS)
    for spec in PROCEDURE_FIELDS.values():
        for item in spec:
            keys.add(item if isinstance(item, str) else item[0])
    return keys
