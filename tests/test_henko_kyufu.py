"""変更届・高年齢雇用継続給付・育児休業等給付のテスト（ダミーデータのみ）。

政府側ファイルはテスト自身が作る小さな偽ファイルで代替する。
実在の個人情報・会社情報は一切含めない。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.forms_henko import build_henko_xml  # noqa: E402
from egov_zip.forms_kyufu import build_korei_xml  # noqa: E402
from egov_zip.generate import generate_zip  # noqa: E402
from egov_zip.procedures import PROCEDURES  # noqa: E402
from egov_zip.validate import validate_zip  # noqa: E402
from tests.test_egov_zip import DUMMY_CFG  # noqa: E402

DUMMY_HENKO = {
    "employee_id": "C0001",
    "name": "変更レコード",
    "change_type": "3",
    "change_date": "2026-04-01",
    "establishment_date": "2020-04-01",
    "office_name_kana": "サンプルジギョウショ",
    "new_office_name": "サンプル新事業所",
    "new_postal_code": "100-0001",
    "new_office_address": "東京都千代田区千代田1-1-1",
    "new_employer_address": "東京都千代田区千代田1-1-1",
    "new_employer_org_name": "株式会社サンプル",
    "new_employer_name": "山田　太郎",
    "change_reason": "事業所移転のため",
    "old_office_name": "サンプル旧事業所",
    "regular_workers": "10",
    "insured_general": "8",
}

DUMMY_KOREI = {
    "employee_id": "E0002",
    "name": "山田　花子",
    "name_kana": "ヤマダ　ハナコ",
    "birth_date": "1965-05-10",
    "hire_date": "2020-04-01",
    "insured_number_4": "1234",
    "insured_number_6": "123456",
    "insured_number_cd": "1",
    "eligibility_date": "2025-05-10",
    "wage_monthly_75": "187",
    "wage_monthly_61": "152",
    "payment_periods": [
        {"year_month": "2026-04", "wage_amount": "150000", "reduced_days": "0", "deemed_wage": ""},
        {"year_month": "2026-05", "wage_amount": "151000", "reduced_days": "1", "deemed_wage": "1000"},
    ],
    "next_application_date": "2026-08-01",
}

DUMMY_IKUJI = {
    "employee_id": "E0003",
    "name": "山田　花子",
    "name_kana": "ヤマダ　ハナコ",
    "birth_date": "1990-05-10",
    "hire_date": "2020-04-01",
    "insured_number_4": "1234",
    "insured_number_6": "123456",
    "insured_number_cd": "1",
    "application_start": "2026-04-01",
    "application_end": "2026-05-31",
    "childbirth_date": "2026-03-15",
    "leave_start_date": "2026-04-01",
    "unit_periods": [
        {"start": "2026-04-01", "end": "2026-04-30", "work_days": "0", "work_hours": "0", "wage_amount": "0"},
        {"start": "2026-05-01", "end": "2026-05-31", "work_days": "2", "work_hours": "10", "wage_amount": "20000"},
    ],
}


def make_fake_template_store(root: str, key: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES[key]
    for part in proc.parts:
        folder_dir = os.path.join(store, proc.key, part.folder)
        os.makedirs(folder_dir, exist_ok=True)
        for fname in part.government_files():
            with open(os.path.join(folder_dir, fname), "wb") as f:
                f.write(b"<!-- fake government file for tests -->\n")
    return store


def read_form_xml(zip_path: str, key: str) -> str:
    proc = PROCEDURES[key]
    part = next(p for p in proc.parts if p.data_id)
    with zipfile.ZipFile(zip_path) as zf:
        name = next(
            n for n in zf.namelist() if n.endswith("/" + str(part.data_filename))
        )
        return zf.read(name).decode("utf-8")


class HenkoKyufuGenerateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "out.zip")

    def tearDown(self):
        self.tmp.cleanup()

    def _generate(self, key, emp):
        store = make_fake_template_store(self.tmp.name, key)
        return generate_zip(
            key,
            emp,
            DUMMY_CFG,
            self.out,
            templates_dir=store,
            random_id="TestRootId_00000003",
        )

    def test_henko_validates_and_contains_dummy_values(self):
        self._generate("henko", DUMMY_HENKO)
        rep = validate_zip(self.out)
        self.assertTrue(rep.ok, str(rep))
        self.assertEqual(rep.procedure.key, "henko")
        form = read_form_xml(self.out, "henko")
        self.assertIn("サンプル新事業所", form)
        self.assertIn("サンプル旧事業所", form)
        self.assertIn("事業所移転のため", form)
        self.assertIn("<配達局番号>100</配達局番号>", form)
        self.assertIn("<町域番号>0001</町域番号>", form)
        # 変更年月日 2026-04-01 は令和8年4月1日
        self.assertIn("<変更年月日>", form)

    def test_korei_validates_and_contains_dummy_values(self):
        self._generate("korei_keizoku", DUMMY_KOREI)
        rep = validate_zip(self.out)
        self.assertTrue(rep.ok, str(rep))
        self.assertEqual(rep.procedure.key, "korei_keizoku")
        form = read_form_xml(self.out, "korei_keizoku")
        self.assertIn("山田　花子", form)
        self.assertIn("ヤマダ　ハナコ", form)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", form)
        self.assertIn(
            "<支給対象年月に支払われた賃金額>150000</支給対象年月に支払われた賃金額>",
            form,
        )
        self.assertIn(
            "<支給対象年月に支払われた賃金額>151000</支給対象年月に支払われた賃金額>",
            form,
        )

    def test_korei_accepts_stringified_periods(self):
        # 従業員ローダーはネストした値を文字列化するため、CLI経由では
        # payment_periods が文字列で届く。その形でも埋まること。
        emp = dict(DUMMY_KOREI, payment_periods=str(DUMMY_KOREI["payment_periods"]))
        self._generate("korei_keizoku", emp)
        form = read_form_xml(self.out, "korei_keizoku")
        self.assertIn(
            "<支給対象年月に支払われた賃金額>151000</支給対象年月に支払われた賃金額>",
            form,
        )

    def test_ikuji_validates_and_contains_dummy_values(self):
        self._generate("ikuji_kyugyo", DUMMY_IKUJI)
        rep = validate_zip(self.out)
        self.assertTrue(rep.ok, str(rep))
        self.assertEqual(rep.procedure.key, "ikuji_kyugyo")
        form = read_form_xml(self.out, "ikuji_kyugyo")
        self.assertIn("山田　花子", form)
        self.assertIn("ヤマダ　ハナコ", form)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", form)
        self.assertIn("<支払われた賃金額2>20000</支払われた賃金額2>", form)
        self.assertIn("<就業日数2>2</就業日数2>", form)

    def test_ikuji_wage_amount_comma_stripped(self):
        emp = dict(
            DUMMY_IKUJI,
            unit_periods=[
                {
                    "start": "2026-04-01",
                    "end": "2026-04-30",
                    "work_days": "0",
                    "work_hours": "0",
                    "wage_amount": "0",
                },
                {
                    "start": "2026-05-01",
                    "end": "2026-05-31",
                    "work_days": "2",
                    "work_hours": "10",
                    "wage_amount": "20,000",
                },
            ],
        )
        self._generate("ikuji_kyugyo", emp)
        form = read_form_xml(self.out, "ikuji_kyugyo")
        self.assertIn("<支払われた賃金額2>20000</支払われた賃金額2>", form)
        self.assertNotIn("20,000", form)


class HenkoKyufuNormalizeDigitsTest(unittest.TestCase):
    """数字のみ項目の正規化（変更届・給付系）。"""

    def _cfg(self, **company_overrides):
        return {
            **DUMMY_CFG,
            "company": {**DUMMY_CFG["company"], **company_overrides},
        }

    def test_henko_office_number_and_phone_normalized(self):
        cfg = self._cfg(insured_number_4="00-00", phone_subscriber="000-0")
        xml = build_henko_xml(DUMMY_HENKO, cfg)
        self.assertIn("<事業所番号4桁>0000</事業所番号4桁>", xml)
        self.assertIn("<加入者番号>0000</加入者番号>", xml)

    def test_korei_wage_amounts_comma_stripped(self):
        emp = dict(
            DUMMY_KOREI,
            wage_monthly_75="187,500",
            wage_monthly_61="152,000",
            payment_periods=[
                {
                    "year_month": "2026-04",
                    "wage_amount": "150,000",
                    "reduced_days": "0",
                    "deemed_wage": "1,000",
                },
            ],
        )
        xml = build_korei_xml(emp, DUMMY_CFG)
        self.assertIn("<賃金月額の75>187500</賃金月額の75>", xml)
        self.assertIn("<賃金月額の61>152000</賃金月額の61>", xml)
        self.assertIn(
            "<支給対象年月に支払われた賃金額>150000</支給対象年月に支払われた賃金額>",
            xml,
        )
        self.assertIn("<みなし賃金額>1000</みなし賃金額>", xml)
        self.assertNotIn("150,000", xml)

    def test_korei_insured_number_normalized(self):
        emp = dict(
            DUMMY_KOREI,
            insured_number_4="12-34",
            insured_number_6="1234-56",
            insured_number_cd="１",
        )
        xml = build_korei_xml(emp, DUMMY_CFG)
        self.assertIn("<被保険者番号4桁>1234</被保険者番号4桁>", xml)
        self.assertIn("<被保険者番号6桁>123456</被保険者番号6桁>", xml)
        self.assertIn("<被保険者番号CD>1</被保険者番号CD>", xml)


if __name__ == "__main__":
    unittest.main()
