"""様式データXMLの生成: 雇用保険事業主事業所各種変更届。

公式アプリが書き出す空の様式XML（構造デフォルトのみで個人情報を
含まない）の構造を雛形として保持し、会社設定（cfg）と変更レコード
（emp）で各項目を埋める。

この手続きは従業員ではなく「事業所の変更レコード」を1件渡す。
CLI は従業員データファイルの1行をそのまま渡すため、その行を
変更レコードとして解釈する。変更レコードのキー:

  change_type            変更区分
  change_date            変更年月日 (ISO)
  establishment_date     設置年月日 (ISO)
  office_name_kana       事業所の名称カタカナ
  new_office_name        変更後の事業所名称
  new_postal_code        変更後の郵便番号 (例 "100-0001")
  new_office_address     変更後の事業所所在地
  labor_insurance_pref / labor_insurance_jurisdiction /
  labor_insurance_branch / labor_insurance_base /
  labor_insurance_sub    労働保険番号（府県/所掌/管轄/基幹番号/枝番号）
  labor_insurance_missing 労働保険番号未入力
  establishment_type     設置区分
  office_type            事業所区分
  industry               産業分類
  new_employer_address_kana / new_employer_address
  new_employer_org_kana / new_employer_org_name
  new_employer_name_kana / new_employer_name
                         変更事項（事業主）の住所・名称・氏名とフリガナ
  business_overview_after 変更後の事業の概要
  change_reason          変更理由
  old_office_name / old_office_name_kana
  old_office_address / old_office_address_kana   変更前の名称・所在地
  business_start_date    事業の開始年月日 (ISO)
  business_abolition_date 事業の廃止年月日 (ISO)
  regular_workers        常用使用労働者数
  ei_department / ei_section  雇用保険担当課名（課/係）
  health_insurance / pension_insurance / workers_comp  社会保険加入状況
  insured_general / insured_daily  雇用保険被保険者数（一般/日雇）
  wage_closing_day / wage_pay_timing / wage_pay_day    賃金支払関係
  remarks                備考

事業所番号・法人番号・事業所電話番号・事業主欄（第2部）は cfg の
company から埋める。
"""

from __future__ import annotations

import datetime

from .config import dig
from .forms import _fill, _fill_date, _g, _section
from .kousei import normalize_digits, split_postal_code

# ---------------------------------------------------------------------------
# 変更届（495008680030800300）の空様式XML構造
# 公式アプリ v3.1.0 が書き出した空の申請データから構造だけを転記したもの。
# ---------------------------------------------------------------------------
HENKO_BLANK_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<DataRoot>\n'
    '\t<様式ID>495008680030800300</様式ID>\n'
    '\t<様式バージョン>0001</様式バージョン>\n'
    '\t<STYLESHEET>495008680030800300.xsl</STYLESHEET>\n'
    '\t<様式コピー情報>0</様式コピー情報>\n'
    '\t<Doctype>1</Doctype>\n'
    '\t<G00002-A-250056-001_1>\n'
    '\t\t<事業所番号欄/>\n'
    '\t\t<帳票種別>12003</帳票種別>\n'
    '\t\t<変更区分/>\n'
    '\t\t<変更年月日>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</変更年月日>\n'
    '\t\t<事業所番号>\n'
    '\t\t\t<事業所番号4桁/>\n'
    '\t\t\t<事業所番号6桁/>\n'
    '\t\t\t<事業所番号CD/>\n'
    '\t\t</事業所番号>\n'
    '\t\t<設置年月日>\n'
    '\t\t\t<年号/>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</設置年月日>\n'
    '\t\t<法人番号/>\n'
    '\t\t<事業所の名称カタカナ/>\n'
    '\t\t<変更後><事業所名称/><郵便番号>\n'
    '\t\t\t\t<配達局番号/>\n'
    '\t\t\t\t<町域番号/>\n'
    '\t\t\t</郵便番号><事業所所在地/></変更後>\n'
    '\t\t<事業所の電話番号>\n'
    '\t\t\t<市外局番/>\n'
    '\t\t\t<市内局番/>\n'
    '\t\t\t<加入者番号/>\n'
    '\t\t</事業所の電話番号>\n'
    '\t\t<労働保険番号>\n'
    '\t\t\t<府県/>\n'
    '\t\t\t<所掌/>\n'
    '\t\t\t<管轄/>\n'
    '\t\t\t<基幹番号/>\n'
    '\t\t\t<枝番号/>\n'
    '\t\t</労働保険番号>\n'
    '\t\t<労働保険番号未入力/>\n'
    '\t\t<設置区分/>\n'
    '\t\t<事業所区分/>\n'
    '\t\t<産業分類/>\n'
    '\t\t<変更事項>\n'
    '\t\t\t<事業主>\n'
    '\t\t\t\t<住所フリガナ/>\n'
    '\t\t\t\t<住所/>\n'
    '\t\t\t\t<名称フリガナ/>\n'
    '\t\t\t\t<名称/>\n'
    '\t\t\t\t<氏名フリガナ/>\n'
    '\t\t\t\t<氏名/>\n'
    '\t\t\t</事業主>\n'
    '\t\t</変更事項>\n'
    '\t\t<変更後の事業の概要/>\n'
    '\t\t<変更理由/>\n'
    '\t\t<変更前><変更前の事業所の名称フリガナ/><事業所名称/><変更前の事業所の所在地フリガナ/><事業所所在地/></変更前>\n'
    '\t\t<事業の開始年月日>\n'
    '\t\t\t<年号/>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</事業の開始年月日>\n'
    '\t\t<事業の廃止年月日>\n'
    '\t\t\t<年号>令和</年号>\n'
    '\t\t\t<年/>\n'
    '\t\t\t<月/>\n'
    '\t\t\t<日/>\n'
    '\t\t</事業の廃止年月日>\n'
    '\t\t<常用使用労働者数/>\n'
    '\t\t<雇用保険担当課名>\n'
    '\t\t\t<課/>\n'
    '\t\t\t<係/>\n'
    '\t\t</雇用保険担当課名>\n'
    '\t\t<社会保険加入状況>\n'
    '\t\t\t<健康保険/>\n'
    '\t\t\t<厚生年金保険/>\n'
    '\t\t\t<労災保険/>\n'
    '\t\t</社会保険加入状況>\n'
    '\t\t<雇用保険被保険者数>\n'
    '\t\t\t<一般/>\n'
    '\t\t\t<日雇/>\n'
    '\t\t</雇用保険被保険者数>\n'
    '\t\t<賃金支払関係>\n'
    '\t\t\t<賃金締切日/>\n'
    '\t\t\t<賃金支払日当翌/>\n'
    '\t\t\t<賃金支払日/>\n'
    '\t\t</賃金支払関係>\n'
    '\t\t<備考/>\n'
    '\t\t<Xmit>0</Xmit>\n'
    '\t</G00002-A-250056-001_1>\n'
    '\t<G00002-A-250056-001_2>\n'
    '\t\t<届出年月日><年号>令和</年号><年/><月/><日/></届出年月日>\n'
    '\t\t<あて先/>\n'
    '\t\t<事業主>\n'
    '\t\t\t<住所/>\n'
    '\t\t\t<名称/>\n'
    '\t\t\t<氏名/>\n'
    '\t\t</事業主>\n'
    '\t\t<労働保険事務組合記載欄>\n'
    '\t\t\t<所在地/>\n'
    '\t\t\t<名称/>\n'
    '\t\t\t<代表者氏名/>\n'
    '\t\t\t<委託開始年月日>\n'
    '\t\t\t\t<年号/>\n'
    '\t\t\t\t<年/>\n'
    '\t\t\t\t<月/>\n'
    '\t\t\t\t<日/>\n'
    '\t\t\t</委託開始年月日>\n'
    '\t\t\t<委託解除年月日>\n'
    '\t\t\t\t<年号>令和</年号>\n'
    '\t\t\t\t<年/>\n'
    '\t\t\t\t<月/>\n'
    '\t\t\t\t<日/>\n'
    '\t\t\t</委託解除年月日>\n'
    '\t\t</労働保険事務組合記載欄>\n'
    '\t\t<社会保険労務士記載欄>\n'
    '\t\t\t<作成年月日>\n'
    '\t\t\t\t<年号>令和</年号>\n'
    '\t\t\t\t<年/>\n'
    '\t\t\t\t<月/>\n'
    '\t\t\t\t<日/>\n'
    '\t\t\t</作成年月日>\n'
    '\t\t\t<提出代行者事務代理者の表示/>\n'
    '\t\t\t<氏名/>\n'
    '\t\t\t<電話番号>\n'
    '\t\t\t\t<市外局番/>\n'
    '\t\t\t\t<市内局番/>\n'
    '\t\t\t\t<加入者番号/>\n'
    '\t\t\t</電話番号>\n'
    '\t\t\t<付記欄/>\n'
    '\t\t</社会保険労務士記載欄>\n'
    '\t\t<Xmit>0</Xmit>\n'
    '\t</G00002-A-250056-001_2>\n'
    '</DataRoot>\n'
)


def _office_number(block: str, cfg: dict) -> str:
    return _fill(
        _fill(
            _fill(
                block,
                "事業所番号4桁",
                normalize_digits(dig(cfg, "company", "insured_number_4")),
            ),
            "事業所番号6桁",
            normalize_digits(dig(cfg, "company", "insured_number_6")),
        ),
        "事業所番号CD",
        normalize_digits(dig(cfg, "company", "insured_number_cd")),
    )


def _phone(block: str, cfg: dict) -> str:
    return _fill(
        _fill(
            _fill(
                block, "市外局番", normalize_digits(dig(cfg, "company", "phone_area"))
            ),
            "市内局番",
            normalize_digits(dig(cfg, "company", "phone_city")),
        ),
        "加入者番号",
        normalize_digits(dig(cfg, "company", "phone_subscriber")),
    )


def build_henko_xml(
    emp: dict, cfg: dict, filing_date: datetime.date | None = None
) -> str:
    """雇用保険事業主事業所各種変更届の様式データXMLを生成する。

    emp: 変更レコード（モジュール冒頭のドキュメント参照）
    cfg: load_config() の設定 dict
    filing_date: 届出年月日（省略時は今日）
    """
    if filing_date is None:
        filing_date = datetime.date.today()
    xml = HENKO_BLANK_XML

    # --- 第1部: 変更内容 ---
    xml = _fill(xml, "変更区分", _g(emp, "change_type"))
    xml = _fill_date(xml, "変更年月日", _g(emp, "change_date") or None)
    xml = _section(xml, "事業所番号", lambda b: _office_number(b, cfg))
    xml = _fill_date(xml, "設置年月日", _g(emp, "establishment_date") or None)
    xml = _fill(xml, "法人番号", dig(cfg, "company", "corporate_number"))
    xml = _fill(xml, "事業所の名称カタカナ", _g(emp, "office_name_kana"))

    def fix_after(block: str) -> str:
        block = _fill(block, "事業所名称", _g(emp, "new_office_name"))
        zip1, zip2 = split_postal_code(_g(emp, "new_postal_code") or None)
        if zip1:
            block = _section(
                block,
                "郵便番号",
                lambda pb: _fill(_fill(pb, "配達局番号", zip1), "町域番号", zip2),
            )
        block = _fill(block, "事業所所在地", _g(emp, "new_office_address"))
        return block

    xml = _section(xml, "変更後", fix_after)
    xml = _section(xml, "事業所の電話番号", lambda b: _phone(b, cfg))

    def fix_labor(block: str) -> str:
        for tag, key in (
            ("府県", "labor_insurance_pref"),
            ("所掌", "labor_insurance_jurisdiction"),
            ("管轄", "labor_insurance_branch"),
            ("基幹番号", "labor_insurance_base"),
            ("枝番号", "labor_insurance_sub"),
        ):
            block = _fill(block, tag, _g(emp, key))
        return block

    xml = _section(xml, "労働保険番号", fix_labor)
    xml = _fill(xml, "労働保険番号未入力", _g(emp, "labor_insurance_missing"))
    xml = _fill(xml, "設置区分", _g(emp, "establishment_type"))
    xml = _fill(xml, "事業所区分", _g(emp, "office_type"))
    xml = _fill(xml, "産業分類", _g(emp, "industry"))

    def fix_change_employer(block: str) -> str:
        block = _fill(block, "住所フリガナ", _g(emp, "new_employer_address_kana"))
        block = _fill(block, "住所", _g(emp, "new_employer_address"))
        block = _fill(block, "名称フリガナ", _g(emp, "new_employer_org_kana"))
        block = _fill(block, "名称", _g(emp, "new_employer_org_name"))
        block = _fill(block, "氏名フリガナ", _g(emp, "new_employer_name_kana"))
        block = _fill(block, "氏名", _g(emp, "new_employer_name"))
        return block

    xml = _section(
        xml, "変更事項", lambda b: _section(b, "事業主", fix_change_employer)
    )
    xml = _fill(xml, "変更後の事業の概要", _g(emp, "business_overview_after"))
    xml = _fill(xml, "変更理由", _g(emp, "change_reason"))

    def fix_before(block: str) -> str:
        block = _fill(
            block, "変更前の事業所の名称フリガナ", _g(emp, "old_office_name_kana")
        )
        block = _fill(block, "事業所名称", _g(emp, "old_office_name"))
        block = _fill(
            block,
            "変更前の事業所の所在地フリガナ",
            _g(emp, "old_office_address_kana"),
        )
        block = _fill(block, "事業所所在地", _g(emp, "old_office_address"))
        return block

    xml = _section(xml, "変更前", fix_before)
    xml = _fill_date(
        xml, "事業の開始年月日", _g(emp, "business_start_date") or None
    )
    xml = _fill_date(
        xml, "事業の廃止年月日", _g(emp, "business_abolition_date") or None
    )
    xml = _fill(xml, "常用使用労働者数", _g(emp, "regular_workers"))
    xml = _section(
        xml,
        "雇用保険担当課名",
        lambda b: _fill(
            _fill(b, "課", _g(emp, "ei_department")), "係", _g(emp, "ei_section")
        ),
    )
    xml = _section(
        xml,
        "社会保険加入状況",
        lambda b: _fill(
            _fill(
                _fill(b, "健康保険", _g(emp, "health_insurance")),
                "厚生年金保険",
                _g(emp, "pension_insurance"),
            ),
            "労災保険",
            _g(emp, "workers_comp"),
        ),
    )
    xml = _section(
        xml,
        "雇用保険被保険者数",
        lambda b: _fill(
            _fill(b, "一般", _g(emp, "insured_general")),
            "日雇",
            _g(emp, "insured_daily"),
        ),
    )
    xml = _section(
        xml,
        "賃金支払関係",
        lambda b: _fill(
            _fill(
                _fill(b, "賃金締切日", _g(emp, "wage_closing_day")),
                "賃金支払日当翌",
                _g(emp, "wage_pay_timing"),
            ),
            "賃金支払日",
            _g(emp, "wage_pay_day"),
        ),
    )
    xml = _fill(xml, "備考", _g(emp, "remarks"))

    # --- 第2部: 届出欄 ---
    def fix_part2(block: str) -> str:
        block = _fill_date(block, "届出年月日", filing_date.isoformat())

        def fix_employer(block2: str) -> str:
            block2 = _fill(block2, "住所", dig(cfg, "company", "employer_address"))
            block2 = _fill(block2, "名称", dig(cfg, "company", "employer_name"))
            block2 = _fill(block2, "氏名", dig(cfg, "applicant", "name"))
            return block2

        block = _section(block, "事業主", fix_employer)
        return block

    xml = _section(xml, "G00002-A-250056-001_2", fix_part2)
    # あて先は第2部だけにあるが _fill は最初の出現を埋めるため全体でよい
    xml = _fill(xml, "あて先", dig(cfg, "company", "addressee"))
    return xml
