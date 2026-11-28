"""ダミーデータだけを使うテスト。

政府側ファイルはテスト自身が作る小さな偽ファイルで代替する。
実在の個人情報・会社情報は一切含めない。
"""

from __future__ import annotations

import csv
import datetime
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.employees import load_employees  # noqa: E402
from egov_zip.generate import generate_zip  # noqa: E402
from egov_zip.forms import build_shutoku_xml  # noqa: E402
from egov_zip.kousei import (  # noqa: E402
    build_kousei_xml,
    normalize_digits,
    split_postal_code,
)
from egov_zip.privacy import (  # noqa: E402
    PERSONAL_FIELDS,
    assert_no_personal_data,
    merge_employees,
    split_employees,
)
from egov_zip.procedures import PROCEDURES  # noqa: E402
from egov_zip.validate import validate_zip  # noqa: E402
from egov_zip.zipwriter import UTF8_FLAG  # noqa: E402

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
    "hire_date": "2026-04-01",
    "acquisition_type": "2",
    # 取得区分=2（再取得）では被保険者番号が必須。ダミー値を入れておく
    "insured_number_4": "1234",
    "insured_number_6": "123456",
    "insured_number_cd": "1",
    "cause": "1",
    "wage_type": "1",
    "wage_monthly": "250",
    "employment_type": "1",
    # 職種は様式の選択肢コード（01〜11）の2桁で書く
    "occupation": "09",
    "route": "1",
    "work_hours_h": "40",
    "work_hours_m": "00",
    "contract_fixed": "無",
}


def make_fake_template_store(root: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES["shutoku"]
    part = proc.main_part
    folder_dir = os.path.join(store, proc.key, part.folder)
    os.makedirs(folder_dir)
    for fname in part.government_files():
        with open(os.path.join(folder_dir, fname), "wb") as f:
            f.write(b"<!-- fake government file for tests -->\n")
    return store


class GenerateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = make_fake_template_store(self.tmp.name)
        self.out = os.path.join(self.tmp.name, "out.zip")

    def tearDown(self):
        self.tmp.cleanup()

    def _generate(self):
        return generate_zip(
            "shutoku",
            DUMMY_EMPLOYEE,
            DUMMY_CFG,
            self.out,
            templates_dir=self.store,
            random_id="TestRootId_00000001",
        )

    def test_zip_structure_matches_captured_format(self):
        self._generate()
        part = PROCEDURES["shutoku"].main_part
        base = f"TestRootId_00000001/{part.folder}"
        with zipfile.ZipFile(self.out) as zf:
            names = zf.namelist()
            infos = {i.filename: i for i in zf.infolist()}
        # ディレクトリエントリ + 実アプリ書き出し順
        self.assertEqual(
            names,
            [
                "TestRootId_00000001/",
                f"{base}/",
                f"{base}/{part.tagmapping_filename}",
                f"{base}/{part.data_xsl_filename}",
                f"{base}/{part.data_check_filename}",
                f"{base}/{part.data_filename}",
                f"{base}/{part.common_xsl_filename}",
                f"{base}/{part.common_check_filename}",
                f"{base}/kousei.xml",
            ],
        )
        for info in infos.values():
            self.assertTrue(
                info.flag_bits & UTF8_FLAG, f"UTF-8 flag missing: {info.filename}"
            )
            self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)

    def test_validator_accepts_generated_zip(self):
        self._generate()
        rep = validate_zip(self.out)
        self.assertTrue(rep.ok, str(rep))
        self.assertEqual(rep.procedure.key, "shutoku")

    def test_kousei_contains_dummy_config_only(self):
        self._generate()
        with zipfile.ZipFile(self.out) as zf:
            base = zf.namelist()[1].rstrip("/")
            kousei = zf.read(f"{base}/kousei.xml").decode("utf-8")
            form = zf.read(
                f"{base}/{PROCEDURES['shutoku'].main_part.data_filename}"
            ).decode("utf-8")
        self.assertIn("株式会社サンプル", kousei)
        self.assertIn("DUMMYCODE", kousei)
        self.assertIn("山田　花子", form)
        self.assertIn("ヤマダ　ハナコ", form)

    def test_unimplemented_procedure_raises(self):
        # 未実装手続きでは NotImplementedError になる。
        # 登録済み手続きは全て実装済みになったため、未実装エントリを
        # 合成して確認する。
        from unittest import mock

        from egov_zip.procedures import Procedure

        fake = Procedure(
            key="dummy_unimplemented",
            name="未実装ダミー",
            parts=(),
            implemented=False,
        )
        with mock.patch.dict(PROCEDURES, {"dummy_unimplemented": fake}):
            with self.assertRaises(NotImplementedError):
                generate_zip(
                    "dummy_unimplemented",
                    DUMMY_EMPLOYEE,
                    DUMMY_CFG,
                    self.out,
                    templates_dir=self.store,
                )


class KouseiFormatTest(unittest.TestCase):
    """実アプリ往復テストで見つかった kousei.xml の形式欠陥の回帰テスト。"""

    def test_postal_code_split_strips_hyphen(self):
        # ハイフンが後半（zipCode2）に漏れると文字種・文字数エラーになる
        self.assertEqual(split_postal_code("100-0001"), ("100", "0001"))
        self.assertEqual(split_postal_code("1000001"), ("100", "0001"))
        self.assertEqual(split_postal_code("１００－０００１"), ("100", "0001"))

    def test_kousei_postal_code_has_no_hyphen(self):
        xml = build_kousei_xml(PROCEDURES["shutoku"], DUMMY_CFG)
        self.assertIn("<郵便番号>1000001</郵便番号>", xml)
        self.assertNotIn("-0001", xml)

    def test_kousei_address_uses_fullwidth(self):
        xml = build_kousei_xml(PROCEDURES["shutoku"], DUMMY_CFG)
        # 住所の数字・ハイフンは全角でないとアプリが受理しない
        self.assertIn("東京都千代田区千代田１－１－１", xml)
        self.assertNotIn("千代田1-1-1", xml)


class NormalizeDigitsTest(unittest.TestCase):
    """数字のみ項目の正規化（実アプリで個人番号のハイフンが弾かれた欠陥）。"""

    def test_strips_hyphens_and_spaces(self):
        self.assertEqual(normalize_digits("1234-567890"), "1234567890")
        self.assertEqual(normalize_digits("1234－567890"), "1234567890")
        self.assertEqual(normalize_digits("03 0000 0000"), "0300000000")
        self.assertEqual(normalize_digits(" 1234 "), "1234")

    def test_fullwidth_digits_become_halfwidth(self):
        self.assertEqual(normalize_digits("１２３４５６７８９０１２"), "123456789012")
        self.assertEqual(normalize_digits("０３"), "03")

    def test_strips_thousands_separator_commas(self):
        # 金額を CSV に "200,000" と書いても数字のみ項目で弾かれないため
        self.assertEqual(normalize_digits("200,000"), "200000")
        self.assertEqual(normalize_digits("1,234,567"), "1234567")
        self.assertEqual(normalize_digits("２００，０００"), "200000")

    def test_shutoku_wage_monthly_comma_stripped(self):
        emp = dict(DUMMY_EMPLOYEE, wage_monthly="200,000")
        xml = build_shutoku_xml(emp, DUMMY_CFG, datetime.date(2026, 4, 1))
        self.assertIn("<賃金月額>200000</賃金月額>", xml)
        self.assertNotIn("200,000", xml)

    def test_empty_and_none(self):
        self.assertEqual(normalize_digits(""), "")
        self.assertEqual(normalize_digits(None), "")

    def test_shutoku_numbers_normalized(self):
        emp = dict(
            DUMMY_EMPLOYEE,
            my_number="1234-567890",
            insured_number_4="12-34",
            insured_number_6="1234-56",
            insured_number_cd="１",
        )
        cfg = {
            **DUMMY_CFG,
            "company": {
                **DUMMY_CFG["company"],
                "insured_number_4": "00-00",
                "phone_area": "０３",
                "phone_city": "000-0",
            },
        }
        xml = build_shutoku_xml(emp, cfg, datetime.date(2026, 4, 1))
        self.assertIn("<個人番号>1234567890</個人番号>", xml)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", xml)
        self.assertIn("<被保険者番号6桁>123456</被保険者番号6桁>", xml)
        self.assertIn("<被保険者番号CD>1</被保険者番号CD>", xml)
        self.assertIn("<事業所番号4桁>0000</事業所番号4桁>", xml)
        self.assertIn("<市外局番>03</市外局番>", xml)
        self.assertIn("<市内局番>0000</市内局番>", xml)
        self.assertNotIn("1234-567890", xml)

    def test_kousei_corporate_number_normalized_but_phone_kept(self):
        cfg = {
            **DUMMY_CFG,
            "company": {
                **DUMMY_CFG["company"],
                "corporate_number": "0000-000000000",
            },
        }
        xml = build_kousei_xml(PROCEDURES["shutoku"], cfg)
        self.assertIn("<法人番号>0000000000000</法人番号>", xml)
        # kousei の電話番号は単一欄で、アプリ自身の書き出しも
        # ハイフン付きのため正規化しない
        self.assertIn("<電話番号>03-0000-0000</電話番号>", xml)


class EmployeesTest(unittest.TestCase):
    def test_load_example_csv(self):
        path = os.path.join(os.path.dirname(__file__), "..", "employees.example.csv")
        rows = load_employees(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "山田　花子")
        self.assertEqual(rows[0]["birth_date"], "1990-05-10")

    def test_example_csv_has_valid_occupation_and_insured_number(self):
        path = os.path.join(os.path.dirname(__file__), "..", "employees.example.csv")
        rows = load_employees(path)
        for row in rows:
            # 職種は様式の選択肢コード（01〜11）の2桁
            self.assertRegex(row["occupation"], r"^(0[1-9]|1[01])$")
            # 取得区分=2（再取得）の行は被保険者番号が必須
            if row["acquisition_type"] == "2":
                self.assertRegex(row["insured_number_4"], r"^\d{4}$")
                self.assertRegex(row["insured_number_6"], r"^\d{6}$")
                self.assertRegex(row["insured_number_cd"], r"^\d$")


class SetupTemplatesTest(unittest.TestCase):
    def test_extracts_government_files_only(self):
        spec = importlib.util.spec_from_file_location(
            "setup_templates",
            os.path.join(os.path.dirname(__file__), "..", "setup_templates.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        part = PROCEDURES["shutoku"].main_part
        base = f"SomeRootId/{part.folder}"
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "source.zip")
            with zipfile.ZipFile(src, "w") as zf:
                zf.writestr("SomeRootId/", b"")
                zf.writestr(f"{base}/", b"")
                for fname in part.government_files():
                    zf.writestr(f"{base}/{fname}", b"fake")
                zf.writestr(f"{base}/kousei.xml", b"must-not-be-imported")
                zf.writestr(f"{base}/{part.data_filename}", b"must-not")
            store = os.path.join(td, "templates")
            rc = mod.main([src, "--store", store])
            self.assertEqual(rc, 0)
            dest = os.path.join(store, "shutoku", part.folder)
            self.assertEqual(
                sorted(os.listdir(dest)), sorted(part.government_files())
            )
            self.assertTrue(
                os.path.isfile(os.path.join(store, "shutoku", "manifest.json"))
            )


class PrivacyTest(unittest.TestCase):
    def test_split_merge_roundtrip(self):
        rows = [dict(DUMMY_EMPLOYEE, my_number="000000000000", address="東京都千代田区千代田1-1-1")]
        masked, vault = split_employees(rows)
        # マスク側: IDと非個人属性だけ。個人情報は値ごと存在しない
        assert_no_personal_data(masked)
        self.assertEqual(masked[0]["employee_id"], "E0001")
        self.assertEqual(masked[0]["hire_date"], "2026-04-01")
        self.assertEqual(masked[0]["wage_monthly"], "250")
        for f in PERSONAL_FIELDS:
            self.assertNotIn(f, masked[0])
        # ボールト側: ID + 個人情報だけ
        self.assertEqual(vault[0]["name"], "山田　花子")
        self.assertEqual(vault[0]["my_number"], "000000000000")
        self.assertNotIn("wage_monthly", vault[0])
        # 往復で元に戻る
        merged = merge_employees(masked, vault)
        self.assertEqual(merged[0]["name"], rows[0]["name"])
        self.assertEqual(merged[0]["birth_date"], rows[0]["birth_date"])
        self.assertEqual(merged[0]["wage_monthly"], rows[0]["wage_monthly"])
        self.assertEqual(merged[0]["address"], rows[0]["address"])

    def test_split_assigns_ids_when_missing(self):
        row = {k: v for k, v in DUMMY_EMPLOYEE.items() if k != "employee_id"}
        masked, vault = split_employees([row])
        self.assertTrue(masked[0]["employee_id"])
        self.assertEqual(masked[0]["employee_id"], vault[0]["employee_id"])

    def test_generate_with_masked_and_vault(self):
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td)
            masked, vault = split_employees([DUMMY_EMPLOYEE])
            masked_path = os.path.join(td, "masked.json")
            vault_path = os.path.join(td, "vault.json")
            with open(masked_path, "w", encoding="utf-8") as f:
                json.dump(masked, f, ensure_ascii=False)
            with open(vault_path, "w", encoding="utf-8") as f:
                json.dump(vault, f, ensure_ascii=False)
            # マスク単体では氏名が入らないことを確認してからマージ生成する
            from egov_zip.privacy import load_with_vault

            merged = load_with_vault(masked_path, vault_path)
            out = os.path.join(td, "out.zip")
            generate_zip(
                "shutoku", merged[0], DUMMY_CFG, out,
                templates_dir=store, random_id="TestRootId_00000002",
            )
            self.assertTrue(validate_zip(out).ok)


if __name__ == "__main__":
    unittest.main()
