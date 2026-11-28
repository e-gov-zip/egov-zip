"""健康保険・厚生年金保険（単記用）のテスト。ダミーデータだけを使う。

政府側ファイルはテスト自身が作る小さな偽ファイルで代替する
（schema.xsd を含む）。実在の個人情報・会社情報は一切含めない。
"""

from __future__ import annotations

import datetime
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.forms_kenpo import (  # noqa: E402
    build_kenpo_shutoku_xml,
    build_kenpo_sousitsu_xml,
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
    # 1990-05-10 = 平成2年（元号コード 7）
    "birth_date": "1990-05-10",
    "my_number": "000000000000",
    # 2026-04-01 = 令和8年（元号コード 9）
    "hire_date": "2026-04-01",
}

FILING = datetime.date(2026, 4, 1)  # 令和8年4月1日


def make_fake_template_store(root: str, key: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES[key]
    part = proc.main_part
    folder_dir = os.path.join(store, proc.key, part.folder)
    os.makedirs(folder_dir)
    for fname in part.government_files():
        with open(os.path.join(folder_dir, fname), "wb") as f:
            f.write(b"<!-- fake government file for tests -->\n")
    return store


class KenpoGenerateTest(unittest.TestCase):
    def _generate(self, key: str, emp: dict):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = make_fake_template_store(tmp.name, key)
        out = os.path.join(tmp.name, "out.zip")
        generate_zip(
            key,
            emp,
            DUMMY_CFG,
            out,
            templates_dir=store,
            filing_date=FILING,
            random_id="TestRootId_kenpo0001",
        )
        return out

    def _form_xml(self, out: str, key: str) -> str:
        part = PROCEDURES[key].main_part
        with zipfile.ZipFile(out) as zf:
            return zf.read(
                f"TestRootId_kenpo0001/{part.folder}/{part.data_filename}"
            ).decode("utf-8")

    def _assert_validates_with_schema(self, out: str, key: str):
        rep = validate_zip(out)
        self.assertTrue(rep.ok, str(rep))
        self.assertEqual(rep.procedure.key, key)
        part = PROCEDURES[key].main_part
        self.assertIsNotNone(part.schema_filename)
        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
        self.assertIn(
            f"TestRootId_kenpo0001/{part.folder}/{part.schema_filename}", names
        )

    def test_shutoku_validates_and_contains_dummy_values(self):
        out = self._generate("kenpo_shutoku", DUMMY_EMPLOYEE)
        self._assert_validates_with_schema(out, "kenpo_shutoku")
        form = self._form_xml(out, "kenpo_shutoku")
        self.assertIn("<様式バージョン>1</様式バージョン>", form)
        self.assertIn("<P1_氏名x漢字氏名>山田　花子</P1_氏名x漢字氏名>", form)
        self.assertIn("<P1_氏名xカナ氏名>ヤマダ　ハナコ</P1_氏名xカナ氏名>", form)
        self.assertIn(
            "<P1_個人番号または基礎年金番号>000000000000</P1_個人番号または基礎年金番号>",
            form,
        )
        # 生年月日: 平成（コード7）2年5月10日
        self.assertIn(
            "<P1_生年月日>\n\t\t\t\t<P1_元号>7</P1_元号>\n"
            "\t\t\t\t<P1_年>2</P1_年>\n\t\t\t\t<P1_月>5</P1_月>\n"
            "\t\t\t\t<P1_日>10</P1_日>",
            form,
        )
        # 取得該当年月日: 令和（コード9）8年4月1日
        self.assertIn(
            "<P1_取得x該当年月日>\n\t\t\t\t<P1_元号>9</P1_元号>\n"
            "\t\t\t\t<P1_年>8</P1_年>",
            form,
        )
        # 提出年月日: 元号タグなし・和暦年（令和8年）
        self.assertIn(
            "<P1_提出年月日>\n\t\t\t\t<P1_年>8</P1_年>\n"
            "\t\t\t\t<P1_月>4</P1_月>\n\t\t\t\t<P1_日>1</P1_日>",
            form,
        )
        self.assertIn("<P1_事業所名称>サンプル事業所</P1_事業所名称>", form)

    def test_sousitsu_validates_and_contains_dummy_values(self):
        emp = dict(
            DUMMY_EMPLOYEE,
            loss_date="2026-03-31",  # 令和8年3月31日
            # 空様式のデフォルトは 4。ダミーは 5 にして上書きを確認する
            loss_cause="5",
            retirement_date="2026-03-30",
        )
        out = self._generate("kenpo_sousitsu", emp)
        self._assert_validates_with_schema(out, "kenpo_sousitsu")
        form = self._form_xml(out, "kenpo_sousitsu")
        self.assertIn("<様式バージョン>1</様式バージョン>", form)
        self.assertIn("<P1_氏名x漢字氏名>山田　花子</P1_氏名x漢字氏名>", form)
        # 喪失年月日: 令和（コード9）8年3月31日
        self.assertIn(
            "<P1_喪失年月日>\n\t\t\t\t<P1_元号>9</P1_元号>\n"
            "\t\t\t\t<P1_年>8</P1_年>\n\t\t\t\t<P1_月>3</P1_月>\n"
            "\t\t\t\t<P1_日>31</P1_日>",
            form,
        )
        self.assertIn("<P1_喪失原因>5</P1_喪失原因>", form)
        # 退職年月日: 令和8年3月30日
        self.assertIn(
            "<P1_退職年月日>\n\t\t\t\t<P1_元号>9</P1_元号>\n"
            "\t\t\t\t<P1_年>8</P1_年>\n\t\t\t\t<P1_月>3</P1_月>\n"
            "\t\t\t\t<P1_日>30</P1_日>",
            form,
        )


class KenpoNormalizeDigitsTest(unittest.TestCase):
    """数字のみ項目の正規化（RT7 で個人番号 "1234-567890" が文字種エラー）。"""

    def _cfg(self, **company_overrides):
        return {
            **DUMMY_CFG,
            "company": {**DUMMY_CFG["company"], **company_overrides},
        }

    def test_personal_number_hyphen_stripped(self):
        emp = dict(DUMMY_EMPLOYEE, my_number="1234-567890")
        xml = build_kenpo_shutoku_xml(emp, DUMMY_CFG, FILING)
        self.assertIn(
            "<P1_個人番号または基礎年金番号>1234567890</P1_個人番号または基礎年金番号>",
            xml,
        )
        self.assertNotIn("1234-567890", xml)

    def test_personal_number_fullwidth_digits(self):
        emp = dict(DUMMY_EMPLOYEE, my_number="１２３４５６７８９０１２")
        xml = build_kenpo_shutoku_xml(emp, DUMMY_CFG, FILING)
        self.assertIn(
            "<P1_個人番号または基礎年金番号>123456789012</P1_個人番号または基礎年金番号>",
            xml,
        )

    def test_basic_pension_number_fallback_normalized(self):
        emp = dict(DUMMY_EMPLOYEE, my_number="", basic_pension_number="1234-567890")
        xml = build_kenpo_shutoku_xml(emp, DUMMY_CFG, FILING)
        self.assertIn(
            "<P1_個人番号または基礎年金番号>1234567890</P1_個人番号または基礎年金番号>",
            xml,
        )

    def test_office_number_and_phone_normalized(self):
        cfg = self._cfg(
            kenpo_office_number="123-45",
            kenpo_symbol_prefecture="１３",
            phone_area="０３",
            phone_city="000-0",
        )
        xml = build_kenpo_shutoku_xml(DUMMY_EMPLOYEE, cfg, FILING)
        self.assertIn("<P1_事業所番号>12345</P1_事業所番号>", xml)
        self.assertIn(
            "<P1_事業所整理記号x都道府県コード>13</P1_事業所整理記号x都道府県コード>",
            xml,
        )
        self.assertIn("<P1_市外局番>03</P1_市外局番>", xml)
        self.assertIn("<P1_局番>0000</P1_局番>", xml)

    def test_symbol_parts_not_normalized(self):
        # 郡市区記号・事業所記号は check.xml に文字種の指定が無く、
        # 数字以外（カナ・英字・ハイフン）を含み得るためそのまま書く
        cfg = self._cfg(
            kenpo_symbol_municipality="ア1",
            kenpo_symbol_office="A-1",
        )
        xml = build_kenpo_shutoku_xml(DUMMY_EMPLOYEE, cfg, FILING)
        self.assertIn(
            "<P1_事業所整理記号x郡市区記号>ア1</P1_事業所整理記号x郡市区記号>", xml
        )
        self.assertIn(
            "<P1_事業所整理記号x事業所記号>A-1</P1_事業所整理記号x事業所記号>", xml
        )

    def test_remuneration_amounts_comma_stripped(self):
        # 報酬月額（通貨/現物/合計額）は check.xml が数字のみを指定する
        # 項目。カンマ付き金額を書いてもカンマを除いて出力する
        emp = dict(
            DUMMY_EMPLOYEE,
            remuneration_currency="250,000",
            remuneration_in_kind="10,000",
            remuneration_total="260,000",
        )
        xml = build_kenpo_shutoku_xml(emp, DUMMY_CFG, FILING)
        self.assertIn("<P1_報酬月額x通貨>250000</P1_報酬月額x通貨>", xml)
        self.assertIn("<P1_報酬月額x現物>10000</P1_報酬月額x現物>", xml)
        self.assertIn("<P1_報酬月額x合計額>260000</P1_報酬月額x合計額>", xml)
        self.assertNotIn("250,000", xml)

    def test_sousitsu_sort_number_normalized(self):
        emp = dict(DUMMY_EMPLOYEE, insured_sort_number="12-34")
        xml = build_kenpo_sousitsu_xml(emp, DUMMY_CFG, FILING)
        self.assertIn("<P1_被保険者整理番号>1234</P1_被保険者整理番号>", xml)


if __name__ == "__main__":
    unittest.main()
