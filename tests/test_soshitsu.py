"""雇用保険被保険者資格喪失届（離職票交付あり）のテスト。

ダミーデータだけを使う。政府側ファイルはテスト自身が作る小さな
偽ファイルで代替する。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.employees import normalize_employee  # noqa: E402
from egov_zip.forms_soshitsu import (  # noqa: E402
    SOSHITSU_NASHI_BLANK_XML,
    build_soshitsu_f01_xml,
    build_soshitsu_f02_xml,
    build_soshitsu_nashi_xml,
)
from egov_zip.generate import generate_zip  # noqa: E402
from egov_zip.procedures import PROCEDURES  # noqa: E402
from egov_zip.validate import validate_zip  # noqa: E402

DUMMY_CFG = {
    "company": {
        "office_name": "サンプル事業所",
        "employer_name": "株式会社サンプル",
        "employer_address": "東京都千代田区千代田1-1-1",
        "phone_area": "03",
        "phone_city": "0000",
        "phone_subscriber": "0000",
        "addressee": "○○公共職業安定所長",
        "insured_number_4": "0000",
        "insured_number_6": "000000",
        "insured_number_cd": "0",
        "corporate_number": "0000000000000",
    },
    "applicant": {
        "name": "山田　太郎",
        "name_kana": "ヤマダ　タロウ",
        "title": "代表取締役",
        "organization": "株式会社サンプル",
        "organization_kana": "カブシキガイシャサンプル",
        "department": "",
        "department_kana": "",
        "postal_code": "100-0001",
        "address": "東京都千代田区千代田1-1-1",
        "address_kana": "トウキョウトチヨダクチヨダ",
        "phone": "03-0000-0000",
        "fax": "",
        "email": "example@example.co.jp",
    },
    "submission": {"office_name": "○○公共職業安定所", "office_id": "DUMMYCODE"},
}

DUMMY_EMPLOYEE = {
    "employee_id": "E0001",
    "name": "山田　花子",
    "name_kana": "ヤマダ　ハナコ",
    "sex": "2",
    "birth_date": "1990-05-10",
    "hire_date": "2020-04-01",
    "insured_number_4": "1234",
    "insured_number_6": "123456",
    "insured_number_cd": "1",
    "loss_date": "2026-10-31",
    "loss_cause": "5",
    "separation_ticket": "1",
    "work_hours_h": "40",
    "work_hours_m": "00",
    "employment_type": "1",
    "separation_reason": "自己都合による退職",
    "wage_base_days_1": "20",
    "wage_amount_a_1": "200000",
    "wage_amount_b_1": "0",
    "wage_amount_total_1": "200000",
}


def make_fake_template_store(root: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES["soshitsu_ari"]
    for part in proc.parts:
        folder_dir = os.path.join(store, proc.key, part.folder)
        os.makedirs(folder_dir)
        for fname in part.government_files():
            with open(os.path.join(folder_dir, fname), "wb") as f:
                f.write(b"<!-- fake government file for tests -->\n")
    return store


def _read_form(zf: zipfile.ZipFile, folder: str, data_filename: str) -> str:
    root = zf.namelist()[0].rstrip("/")
    return zf.read(f"{root}/{folder}/{data_filename}").decode("utf-8")


class SoshitsuBuilderTest(unittest.TestCase):
    def test_f01_dummy_values_land(self):
        xml = build_soshitsu_f01_xml(DUMMY_EMPLOYEE, DUMMY_CFG)
        # F01 の被保険者氏名はカタカナのみの公式仕様 → name_kana が入る
        self.assertIn("<被保険者氏名>ヤマダ　ハナコ</被保険者氏名>", xml)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", xml)
        self.assertIn("<事業所番号4桁>0000</事業所番号4桁>", xml)
        self.assertIn("<喪失原因>5</喪失原因>", xml)
        self.assertIn("<離職票交付希望>1</離職票交付希望>", xml)
        self.assertIn("<事業所名略称>サンプル事業所</事業所名略称>", xml)
        self.assertIn("<あて先>○○公共職業安定所長</あて先>", xml)
        # 離職年月日 2026-10-31 は 令和8年10月31日
        self.assertIn(
            "<離職年月日>\n\t\t<年号>令和</年号>\n\t\t<年>8</年>\n"
            "\t\t<月>10</月>\n\t\t<日>31</日>",
            xml,
        )
        # 生年月日 1990-05-10 は 平成2年5月10日
        self.assertIn("<年号>平成</年号>", xml)

    def test_f01_numbers_normalized(self):
        # 数字のみ項目: ハイフン・全角数字は正規化してから書く
        emp = dict(
            DUMMY_EMPLOYEE,
            my_number="1234-567890",
            insured_number_4="12-34",
            insured_number_6="1234-56",
        )
        cfg = {
            **DUMMY_CFG,
            "company": {**DUMMY_CFG["company"], "phone_area": "０３"},
        }
        xml = build_soshitsu_f01_xml(emp, cfg)
        self.assertIn("<個人番号>1234567890</個人番号>", xml)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", xml)
        self.assertIn("<被保険者番号6桁>123456</被保険者番号6桁>", xml)
        self.assertIn("<市外局番>03</市外局番>", xml)
        self.assertNotIn("1234-567890", xml)

    def test_f02_dummy_values_land_and_blocks_preserved(self):
        xml = build_soshitsu_f02_xml(DUMMY_EMPLOYEE, DUMMY_CFG)
        self.assertIn("<離職者氏名>山田　花子</離職者氏名>", xml)
        self.assertIn("<離職者氏名_フリガナ>ヤマダ　ハナコ</離職者氏名_フリガナ>", xml)
        self.assertIn("<被保険者番号6桁>123456</被保険者番号6桁>", xml)
        self.assertIn(
            "<具体的事情記載欄_事業主用>自己都合による退職</具体的事情記載欄_事業主用>",
            xml,
        )
        self.assertIn("<賃金額A>200000</賃金額A>", xml)
        # check.xml が検証する等2ブロックは12個ちょうど（続紙側も12個保持）
        self.assertEqual(xml.count("<賃金支払状況等2>"), 12)
        self.assertEqual(xml.count("<続紙_賃金支払状況等2>"), 12)
        self.assertEqual(xml.count("<賃金支払状況等1>"), 1)

    def test_f02_wage_amounts_comma_stripped(self):
        # 金額・基礎日数をカンマ付きで書いても数字のみで出力する
        emp = dict(
            DUMMY_EMPLOYEE,
            wage_base_days_1="20",
            wage_amount_a_1="200,000",
            wage_amount_b_1="0",
            wage_amount_total_1="２００，０００",
        )
        xml = build_soshitsu_f02_xml(emp, DUMMY_CFG)
        self.assertIn("<賃金額A>200000</賃金額A>", xml)
        self.assertIn("<賃金額計>200000</賃金額計>", xml)
        self.assertNotIn("200,000", xml)
        self.assertNotIn("２００，０００", xml)


class SoshitsuGenerateTest(unittest.TestCase):
    def test_zip_validates(self):
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td)
            out = os.path.join(td, "out.zip")
            generate_zip(
                "soshitsu_ari",
                DUMMY_EMPLOYEE,
                DUMMY_CFG,
                out,
                templates_dir=store,
                random_id="TestRootId_00000003",
            )
            rep = validate_zip(out)
            self.assertTrue(rep.ok, str(rep))
            self.assertEqual(rep.procedure.key, "soshitsu_ari")
            proc = PROCEDURES["soshitsu_ari"]
            f01_part = proc.parts[1]
            f02_part = proc.parts[2]
            with zipfile.ZipFile(out) as zf:
                f01 = _read_form(zf, f01_part.folder, f01_part.data_filename)
                f02 = _read_form(zf, f02_part.folder, f02_part.data_filename)
            self.assertIn("ヤマダ　ハナコ", f01)
            self.assertIn("山田　花子", f02)
            self.assertEqual(f02.count("<賃金支払状況等2>"), 12)


def make_fake_template_store_for(root: str, key: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES[key]
    for part in proc.parts:
        folder_dir = os.path.join(store, proc.key, part.folder)
        os.makedirs(folder_dir)
        for fname in part.government_files():
            with open(os.path.join(folder_dir, fname), "wb") as f:
                f.write(b"<!-- fake government file for tests -->\n")
    return store


class SoshitsuNashiBuilderTest(unittest.TestCase):
    def test_blank_is_nashi_form(self):
        # 実書き出し（2026-11-29）と照合済みの様式ID・ルート要素・デフォルト
        self.assertIn("<様式ID>495008680034800340</様式ID>", SOSHITSU_NASHI_BLANK_XML)
        self.assertIn("<G00006-A-250046-001_1>", SOSHITSU_NASHI_BLANK_XML)
        self.assertIn("<離職票交付希望>2</離職票交付希望>", SOSHITSU_NASHI_BLANK_XML)

    def test_nashi_dummy_values_land(self):
        xml = build_soshitsu_nashi_xml(DUMMY_EMPLOYEE, DUMMY_CFG)
        self.assertIn("<被保険者氏名>ヤマダ　ハナコ</被保険者氏名>", xml)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", xml)
        self.assertIn("<喪失原因>5</喪失原因>", xml)
        self.assertIn("<事業所名略称>サンプル事業所</事業所名略称>", xml)
        self.assertIn("<あて先>○○公共職業安定所長</あて先>", xml)

    def test_nashi_ticket_forced_to_no(self):
        # DUMMY_EMPLOYEE の separation_ticket は "1"（交付あり）だが、
        # 交付なし手続きでは "2" に固定される
        xml = build_soshitsu_nashi_xml(DUMMY_EMPLOYEE, DUMMY_CFG)
        self.assertIn("<離職票交付希望>2</離職票交付希望>", xml)
        self.assertNotIn("<離職票交付希望>1</離職票交付希望>", xml)

    def test_required_text_fields_land(self):
        # 住所又は居所・被保険者でなくなったことの原因は check.xml で必須。
        # 半角数字・ハイフンは全角へ寄せて出力する（RT8 の未入力エラー対策）
        emp = dict(
            DUMMY_EMPLOYEE,
            loss_cause="2",
            address="東京都千代田区千代田1-1-1",
            loss_reason="自己都合による退職",
        )
        for build in (build_soshitsu_nashi_xml, build_soshitsu_f01_xml):
            xml = build(emp, DUMMY_CFG)
            self.assertIn("<住所又は居所>東京都千代田区千代田１－１－１</住所又は居所>", xml)
            self.assertIn(
                "<被保険者でなくなったことの原因>自己都合による退職"
                "</被保険者でなくなったことの原因>",
                xml,
            )
        # 従業員データに無い場合は空要素のまま（従来動作を変えない）
        xml = build_soshitsu_nashi_xml(DUMMY_EMPLOYEE, DUMMY_CFG)
        self.assertIn("<住所又は居所/>", xml)
        self.assertIn("<被保険者でなくなったことの原因/>", xml)

    def test_loss_reason_header_mapping(self):
        row = normalize_employee(
            {"被保険者でなくなったことの原因": "自己都合による退職", "住所": "東京都千代田区千代田１－１－１"}
        )
        self.assertEqual(row["loss_reason"], "自己都合による退職")
        self.assertEqual(row["address"], "東京都千代田区千代田１－１－１")


class SoshitsuNashiGenerateTest(unittest.TestCase):
    def test_zip_validates(self):
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store_for(td, "soshitsu_nashi")
            out = os.path.join(td, "out.zip")
            generate_zip(
                "soshitsu_nashi",
                DUMMY_EMPLOYEE,
                DUMMY_CFG,
                out,
                templates_dir=store,
                random_id="TestRootId_00000004",
            )
            rep = validate_zip(out)
            self.assertTrue(rep.ok, str(rep))
            self.assertEqual(rep.procedure.key, "soshitsu_nashi")
            proc = PROCEDURES["soshitsu_nashi"]
            part = proc.parts[0]
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
                form = _read_form(zf, part.folder, part.data_filename)
            # 単一フォルダ構成（F02/T01 フォルダは無い）
            self.assertFalse(any("F02" in n or "T01" in n for n in names))
            self.assertIn("<離職票交付希望>2</離職票交付希望>", form)
            self.assertIn("ヤマダ　ハナコ", form)


class SoshitsuEmployeeKeysTest(unittest.TestCase):
    def test_japanese_headers_normalize(self):
        row = normalize_employee(
            {
                "資格喪失年月日": "2026-10-31",
                "喪失原因": "5",
                "離職票交付希望": "1",
                "離職理由": "自己都合による退職",
            }
        )
        self.assertEqual(row["loss_date"], "2026-10-31")
        self.assertEqual(row["loss_cause"], "5")
        self.assertEqual(row["separation_ticket"], "1")
        self.assertEqual(row["separation_reason"], "自己都合による退職")


if __name__ == "__main__":
    unittest.main()
