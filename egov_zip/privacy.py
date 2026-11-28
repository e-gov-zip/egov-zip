"""プライバシーモード: 従業員データのマスク分割とローカルでのマージ。

考え方（詳細は docs/privacy.md）:
  - 実データ（個人情報）は利用者のローカル環境にだけ置く。
  - AIエージェントへ渡してよいのは、マスク済みファイル
    （従業員ID + 非個人属性）だけ。
  - 個人情報はボールトファイル（従業員ID -> 個人情報）に分離し、
    生成の直前にローカルでだけマージ（差し込み）する。

このモジュールは標準ライブラリだけで動作し、ネットワーク送信は
一切行わない。
"""

from __future__ import annotations

import csv
import json
import os

from .employees import normalize_employee

# 従業員IDとして扱うキー（正規化後）
ID_FIELD = "employee_id"

# ---------------------------------------------------------------------------
# 個人情報フィールドの定義（明示的に列挙する）
#
# ここに列挙したフィールドは「個人情報」としてボールト側へ分離され、
# マスク済みファイルには一切含まれない。新しい個人情報フィールドを
# 従業員データへ追加する場合は、必ずここへも追加すること。
# ---------------------------------------------------------------------------
PERSONAL_FIELDS: tuple[str, ...] = (
    "name",                    # 氏名
    "name_kana",               # 氏名フリガナ
    "name_romaji",             # 氏名ローマ字
    "birth_date",              # 生年月日
    "my_number",               # 個人番号（マイナンバー）
    "address",                 # 住所
    "postal_code",             # 郵便番号
    "phone",                   # 電話番号
    "email",                   # メールアドレス
    "residence_card_number",   # 在留カード番号
    "residence_expiry",        # 在留期間（満了日）
    "nationality",             # 国籍・地域
)

PERSONAL_FIELD_SET = frozenset(PERSONAL_FIELDS)

# マスク済みファイルに残してよい代表的な非個人フィールド（参考情報。
# 実際の判定は「IDフィールドか、個人情報フィールドでないか」で行うため、
# ここに無い業務属性（雇用形態・賃金など）は自動的にマスク側へ残る）
NON_PERSONAL_EXAMPLE_FIELDS: tuple[str, ...] = (
    "sex",                # 性別（コード値）
    "hire_date",          # 資格取得年月日 / 雇入れ年月日
    "acquisition_type",   # 取得区分
    "cause",              # 被保険者となったことの原因
    "wage_type",          # 賃金支払態様
    "wage_monthly",       # 賃金月額
    "employment_type",    # 雇用形態
    "occupation",         # 職種
    "route",              # 就職経路
    "work_hours_h",       # 所定労働時間（時間）
    "work_hours_m",       # 所定労働時間（分）
    "contract_fixed",     # 契約期間の定め
    "contract_start",     # 契約期間開始
    "contract_end",       # 契約期間終了
    "contract_renewal",   # 契約更新条項有無
    "insured_number_4",   # 被保険者番号（事業所側で管理する番号）
    "insured_number_6",
    "insured_number_cd",
    "residence_status",   # 在留資格（コード値）
    "qualified_activity", # 資格外活動許可の有無
    "dispatch_type",      # 派遣・請負就労区分
    "remarks",            # 備考（個人情報を書かないこと）
)


def ensure_ids(rows: list[dict]) -> list[dict]:
    """従業員IDが無い行に連番ID (E0001, E0002, ...) を付ける。"""
    out = []
    for i, row in enumerate(rows, start=1):
        r = dict(row)
        if not (r.get(ID_FIELD) or "").strip():
            r[ID_FIELD] = f"E{i:04d}"
        out.append(r)
    return out


def split_employees(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """従業員データを (マスク済み, ボールト) に分割する。

    - マスク済み: 従業員ID + 非個人フィールドのみ。AI共有用。
    - ボールト: 従業員ID + 個人情報フィールドのみ。ローカル専用。
    """
    rows = ensure_ids([normalize_employee(r) for r in rows])
    masked: list[dict] = []
    vault: list[dict] = []
    for r in rows:
        masked.append(
            {k: v for k, v in r.items()
             if k == ID_FIELD or k not in PERSONAL_FIELD_SET}
        )
        vault.append(
            {k: v for k, v in r.items()
             if k == ID_FIELD or k in PERSONAL_FIELD_SET}
        )
    return masked, vault


def merge_employees(masked: list[dict], vault: list[dict]) -> list[dict]:
    """マスク済みデータとボールトを従業員IDでマージし、完全な行に戻す。

    生成の直前にローカルでのみ呼ぶこと。ボールトに無いIDは
    マスク側の値だけで返し、重複IDは ValueError にする。
    """
    vault_by_id: dict[str, dict] = {}
    for r in vault:
        r = normalize_employee(r)
        vid = (r.get(ID_FIELD) or "").strip()
        if not vid:
            raise ValueError("ボールトに従業員IDの無い行があります")
        if vid in vault_by_id:
            raise ValueError(f"ボールトの従業員IDが重複しています: {vid}")
        vault_by_id[vid] = r
    merged: list[dict] = []
    for r in masked:
        r = normalize_employee(r)
        mid = (r.get(ID_FIELD) or "").strip()
        if not mid:
            raise ValueError("マスク済みデータに従業員IDの無い行があります")
        row = dict(r)
        row.update(vault_by_id.get(mid, {}))
        merged.append(row)
    return merged


def assert_no_personal_data(rows: list[dict]) -> None:
    """マスク済みデータに個人情報フィールドの値が残っていないか検査する。"""
    for r in rows:
        for f in PERSONAL_FIELDS:
            if (r.get(f) or "").strip():
                raise ValueError(
                    f"マスク済みデータに個人情報フィールド {f} の値が残っています"
                )


# ---------------------------------------------------------------------------
# ファイル入出力（CSV / JSON、拡張子で判定）
# ---------------------------------------------------------------------------

def _write_rows(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if str(path).lower().endswith(".json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        return
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    if ID_FIELD in fields:
        fields.remove(ID_FIELD)
        fields.insert(0, ID_FIELD)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or [ID_FIELD])
        w.writeheader()
        w.writerows(rows)


def _read_rows(path: str) -> list[dict]:
    from .employees import load_employees

    return load_employees(path)


def split_file(input_path: str, masked_path: str, vault_path: str) -> tuple[int, int]:
    """従業員ファイル (CSV/JSON) をマスク済みとボールトへ分割して書く。"""
    masked, vault = split_employees(_read_rows(input_path))
    assert_no_personal_data(masked)
    _write_rows(masked_path, masked)
    _write_rows(vault_path, vault)
    return len(masked), len(vault)


def merge_files(masked_path: str, vault_path: str, out_path: str) -> int:
    """マスク済みファイルとボールトをマージして完全な従業員ファイルを書く。"""
    merged = merge_employees(_read_rows(masked_path), _read_rows(vault_path))
    _write_rows(out_path, merged)
    return len(merged)


def load_with_vault(employees_path: str, vault_path: str | None) -> list[dict]:
    """生成用ローダ。vault_path があればローカルでマージしてから返す。"""
    rows = _read_rows(employees_path)
    if not vault_path:
        return rows
    return merge_employees(rows, _read_rows(vault_path))
