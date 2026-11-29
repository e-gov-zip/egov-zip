"""従業員データの読み込み（CSV / JSON）。

CSVの見出しは日本語・英語どちらでもよい。内部では英語キーに正規化する。
個人番号（マイナンバー）は任意項目で、画面表示やログには出さない前提で
そのまま様式XMLへ渡すだけに留める。
"""

from __future__ import annotations

import csv
import json

HEADER_MAP = {
    "従業員ID": "employee_id",
    "社員番号": "employee_id",
    "従業員番号": "employee_id",
    "ID": "employee_id",
    "住所": "address",
    "郵便番号": "postal_code",
    "電話番号": "phone",
    "メールアドレス": "email",
    "氏名": "name",
    "氏名フリガナ": "name_kana",
    "被保険者氏名": "name",
    "被保険者氏名フリガナ": "name_kana",
    "性別": "sex",
    "生年月日": "birth_date",
    "個人番号": "my_number",
    "被保険者番号4桁": "insured_number_4",
    "被保険者番号6桁": "insured_number_6",
    "被保険者番号CD": "insured_number_cd",
    "取得区分": "acquisition_type",
    "資格取得年月日": "hire_date",
    "雇入れ年月日": "hire_date",
    "被保険者となったことの原因": "cause",
    "賃金支払態様": "wage_type",
    "支払の態様": "wage_type",
    "賃金月額": "wage_monthly",
    "雇用形態": "employment_type",
    "職種": "occupation",
    "就職経路": "route",
    "所定労働時間_時間": "work_hours_h",
    "所定労働時間_分": "work_hours_m",
    "一週間の所定労働時間_時間": "work_hours_h",
    "一週間の所定労働時間_分": "work_hours_m",
    "契約期間の定め": "contract_fixed",
    "契約期間開始": "contract_start",
    "契約期間終了": "contract_end",
    "契約更新条項有無": "contract_renewal",
    "備考": "remarks",
    "被保険者氏名ローマ字": "name_romaji",
    "在留カード番号": "residence_card_number",
    "在留期間": "residence_expiry",
    "国籍_地域": "nationality",
    "在留資格": "residence_status",
    "資格外活動許可の有無": "qualified_activity",
    "派遣_請負就労区分": "dispatch_type",
    # 喪失届（離職票交付あり）用
    "資格喪失年月日": "loss_date",
    "離職年月日": "loss_date",
    "喪失原因": "loss_cause",
    "資格喪失原因": "loss_cause",
    "被保険者でなくなったことの原因": "loss_reason",
    "離職票交付希望": "separation_ticket",
    "離職票交付の有無": "separation_ticket",
    "離職理由": "separation_reason",
    "離職理由具体的事情": "separation_reason",
    "具体的事情": "separation_reason",
    "賃金支払基礎日数_等1": "wage_base_days_1",
    "賃金額A_等1": "wage_amount_a_1",
    "賃金額B_等1": "wage_amount_b_1",
    "賃金額計_等1": "wage_amount_total_1",
    # 連記式CSV（雇用保険）向け
    "変更後の氏名": "changed_name",
    "変更後の氏名フリガナ": "changed_name_kana",
    "国籍地域コード": "nationality_code",
    "国籍_地域コード": "nationality_code",
    "在留資格コード": "residence_status_code",
    "新氏名": "new_name",
    "新氏名フリガナ": "new_name_kana",
    "補充採用予定の有無": "replacement_plan",
    "氏名変更年月日": "name_change_date",
    "申請者用自由入力欄": "free_input",
    # 年金CSV方式向け
    "年金被保険者整理番号": "pension_number",
    "算定基礎適用年月": "santei_apply_ym",
    "月額変更改定年月": "gekkan_revision_ym",
    "従前の標準報酬月額_健保": "previous_amount_kenpo",
    "従前の標準報酬月額_厚年": "previous_amount_nenkin",
    "従前の改定月": "previous_revision_ym",
    "昇降給月": "raise_month",
    "昇降給区分": "raise_type",
    "遡及支払月": "retroactive_month",
    "遡及支払額": "retroactive_amount",
    "算定基礎_4月_基礎日数": "santei_m4_base_days",
    "算定基礎_4月_通貨": "santei_m4_currency",
    "算定基礎_4月_現物": "santei_m4_in_kind",
    "算定基礎_4月_合計": "santei_m4_total",
    "算定基礎_5月_基礎日数": "santei_m5_base_days",
    "算定基礎_5月_通貨": "santei_m5_currency",
    "算定基礎_5月_現物": "santei_m5_in_kind",
    "算定基礎_5月_合計": "santei_m5_total",
    "算定基礎_6月_基礎日数": "santei_m6_base_days",
    "算定基礎_6月_通貨": "santei_m6_currency",
    "算定基礎_6月_現物": "santei_m6_in_kind",
    "算定基礎_6月_合計": "santei_m6_total",
    "月額変更_第1月_基礎日数": "gekkan_m1_base_days",
    "月額変更_第1月_通貨": "gekkan_m1_currency",
    "月額変更_第1月_現物": "gekkan_m1_in_kind",
    "月額変更_第1月_合計": "gekkan_m1_total",
    "月額変更_第2月_基礎日数": "gekkan_m2_base_days",
    "月額変更_第2月_通貨": "gekkan_m2_currency",
    "月額変更_第2月_現物": "gekkan_m2_in_kind",
    "月額変更_第2月_合計": "gekkan_m2_total",
    "月額変更_第3月_基礎日数": "gekkan_m3_base_days",
    "月額変更_第3月_通貨": "gekkan_m3_currency",
    "月額変更_第3月_現物": "gekkan_m3_in_kind",
    "月額変更_第3月_合計": "gekkan_m3_total",
    "給与総計": "pay_total",
    "給与平均額": "pay_average",
    "給与修正平均額": "pay_average_adjusted",
    "賞与支払年月日": "bonus_date",
    "賞与_通貨": "bonus_currency",
    "賞与_現物": "bonus_in_kind",
    "賞与_合計": "bonus_total",
    "異動の別": "change_type",
    "被保険者収入": "income",
    "配偶者氏名": "spouse_name",
    "配偶者氏名フリガナ": "spouse_name_kana",
    "配偶者生年月日": "spouse_birth_date",
    "配偶者個人番号": "spouse_my_number",
    "配偶者基礎年金番号": "spouse_basic_pension_number",
    "配偶者郵便番号": "spouse_postal_code",
    "配偶者住所": "spouse_address",
    "被扶養者1氏名": "dependent1_name",
    "被扶養者1氏名フリガナ": "dependent1_name_kana",
    "被扶養者1生年月日": "dependent1_birth_date",
    "被扶養者1個人番号": "dependent1_my_number",
    "被扶養者1郵便番号": "dependent1_postal_code",
    "被扶養者1住所": "dependent1_address",
    # 健康保険・厚生年金保険（単記用）向け
    "喪失年月日": "loss_date",
    "退職年月日": "retirement_date",
    "死亡年月日": "death_date",
    "被保険者整理番号": "insured_sort_number",
    "基礎年金番号": "basic_pension_number",
    "種別": "kenpo_type",
    "健保取得区分": "kenpo_acquisition_type",
    "報酬月額_通貨": "remuneration_currency",
    "報酬月額通貨": "remuneration_currency",
    "報酬月額_現物": "remuneration_in_kind",
    "報酬月額現物": "remuneration_in_kind",
    "報酬月額合計額": "remuneration_total",
    "報酬月額合計": "remuneration_total",
    "報酬月額": "remuneration_monthly",
    # 所属選択・二以上事業所勤務届向け（事業所ブロック）
    "選択事業所整理記号_都道府県": "selected_office_symbol_prefecture",
    "選択事業所整理記号_郡市区": "selected_office_symbol_municipality",
    "選択事業所整理記号_事業所": "selected_office_symbol_office",
    "選択事業所被保険者整理番号": "selected_office_insured_number",
    "選択事業所名称": "selected_office_name",
    "選択事業所所在地": "selected_office_address",
    "選択事業所資格取得年月日": "selected_office_acquisition_date",
    "選択事業所資格喪失年月日": "selected_office_loss_date",
    "選択事業所報酬月額_通貨": "selected_office_remuneration_currency",
    "選択事業所報酬月額_現物": "selected_office_remuneration_in_kind",
    "選択事業所報酬月額_合計": "selected_office_remuneration_total",
    "非選択事業所1整理記号_都道府県": "unselected_office1_symbol_prefecture",
    "非選択事業所1整理記号_郡市区": "unselected_office1_symbol_municipality",
    "非選択事業所1整理記号_事業所": "unselected_office1_symbol_office",
    "非選択事業所1被保険者整理番号": "unselected_office1_insured_number",
    "非選択事業所1名称": "unselected_office1_name",
    "非選択事業所1所在地": "unselected_office1_address",
    "非選択事業所1資格取得年月日": "unselected_office1_acquisition_date",
    "非選択事業所1資格喪失年月日": "unselected_office1_loss_date",
    "非選択事業所1報酬月額_通貨": "unselected_office1_remuneration_currency",
    "非選択事業所1報酬月額_現物": "unselected_office1_remuneration_in_kind",
    "非選択事業所1報酬月額_合計": "unselected_office1_remuneration_total",
    "非選択事業所2整理記号_都道府県": "unselected_office2_symbol_prefecture",
    "非選択事業所2整理記号_郡市区": "unselected_office2_symbol_municipality",
    "非選択事業所2整理記号_事業所": "unselected_office2_symbol_office",
    "非選択事業所2被保険者整理番号": "unselected_office2_insured_number",
    "非選択事業所2名称": "unselected_office2_name",
    "非選択事業所2所在地": "unselected_office2_address",
    "非選択事業所2資格取得年月日": "unselected_office2_acquisition_date",
    "非選択事業所2資格喪失年月日": "unselected_office2_loss_date",
    "非選択事業所2報酬月額_通貨": "unselected_office2_remuneration_currency",
    "非選択事業所2報酬月額_現物": "unselected_office2_remuneration_in_kind",
    "非選択事業所2報酬月額_合計": "unselected_office2_remuneration_total",
    "標準報酬月額_健": "standard_remuneration_kenpo",
    "標準報酬月額_厚": "standard_remuneration_kousei",
}


def normalize_employee(row: dict) -> dict:
    """日本語/英語どちらのキーでも受け取り、英語キーに正規化する。"""
    out: dict[str, str] = {}
    for k, v in row.items():
        if k is None:
            continue
        key = HEADER_MAP.get(str(k).strip(), str(k).strip())
        out[key] = "" if v is None else str(v).strip()
    return out


def load_employees_csv(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [normalize_employee(r) for r in reader if any((v or "").strip() for v in r.values())]


def load_employees_json_text(text: str) -> list[dict]:
    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("従業員JSONは配列（またはオブジェクト1件）で指定してください")
    return [normalize_employee(r) for r in data]


def load_employees_json(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return load_employees_json_text(f.read())


def load_employees(path: str) -> list[dict]:
    if str(path).lower().endswith(".json"):
        return load_employees_json(path)
    return load_employees_csv(path)
