"""日本年金機構 CSV添付方式（シェル）4手続きのテスト。

ダミーデータだけを使う。政府側ファイルはテスト自身が作る小さな
偽ファイルで代替する（schema.xsd を含む）。
実在の個人情報・会社情報は一切含めない。
"""

from __future__ import annotations

import datetime
import os
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip import forms_nenkin_csv  # noqa: E402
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
        "pension_code_pref": "13",
        "pension_code_city": "01",
        "pension_code_office": "0001",
        "pension_office_number": "12345",
        "office_postal_code": "100-0001",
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

DUMMY_EMPLOYEES = [
    {"employee_id": "E0001", "name": "山田　花子", "name_kana": "ヤマダ　ハナコ"},
    {"employee_id": "E0002", "name": "佐藤　一郎", "name_kana": "サトウ　イチロウ"},
]

FILING_DATE = datetime.date(2026, 11, 28)

# 手続きキー -> (自手続きの届書数カウンタタグ, ビルダー名)
CASES = {
    "santei": (
        forms_nenkin_csv.SANTEI_COUNTER_TAG,
        forms_nenkin_csv.build_santei_xml,
    ),
    "gekkan_henko": (
        forms_nenkin_csv.GEKKAN_HENKO_COUNTER_TAG,
        forms_nenkin_csv.build_gekkan_henko_xml,
    ),
    "shoyo": (
        forms_nenkin_csv.SHOYO_COUNTER_TAG,
        forms_nenkin_csv.build_shoyo_xml,
    ),
    "hifuyosha": (
        forms_nenkin_csv.HIFUYOSHA_COUNTER_TAG,
        forms_nenkin_csv.build_hifuyosha_xml,
    ),
}

# 自手続き以外のカウンタ（空様式のまま空であるべきもの）
OTHER_COUNTER_TAGS = [
    "届書総件数x資格取得届70歳以上被用者該当届",
    "届書数x被扶養者異動国年3号被保険者関係届",
    "届書数x資格喪失届70歳以上被用者不該当届",
    "届書数x月額変更届70歳以上被用者月額変更届",
    "届書数x算定基礎届70歳以上被用者算定基礎届",
    "届書数x賞与支払届70歳以上被用者賞与支払届",
    "届書数x育児休業等取得者申出書終了届",
    "届書数x産前産後休業取得者申出書変更届",
    "届書総件数x国年x国民年金第3号被保険者関係届",
    "届書総件数x国年x届書合計",
]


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


def shell_text(root: ET.Element, tag: str) -> str:
    el = root.find(f".//{tag}")
    assert el is not None, tag
    return (el.text or "").strip()


class NenkinCsvGenerateTest(unittest.TestCase):
    def _generate(self, key: str, td: str) -> tuple[str, str]:
        store = make_fake_template_store(td, key)
        out = os.path.join(td, f"{key}.zip")
        generate_zip(
            key,
            DUMMY_EMPLOYEES,
            DUMMY_CFG,
            out,
            templates_dir=store,
            filing_date=FILING_DATE,
            random_id="TestRootId_00000001",
        )
        return out, store

    def test_all_procedures_generate_and_validate(self):
        for key, (counter_tag, _builder) in CASES.items():
            with self.subTest(procedure=key), tempfile.TemporaryDirectory() as td:
                out, _store = self._generate(key, td)
                proc = PROCEDURES[key]
                part = proc.main_part

                # --- 検証OK（schema.xsd の同梱を含む必須ファイル照合） ---
                rep = validate_zip(out)
                self.assertTrue(rep.ok, str(rep))
                self.assertEqual(rep.procedure.key, key)

                with zipfile.ZipFile(out) as zf:
                    names = zf.namelist()
                    base = f"TestRootId_00000001/{part.folder}"
                    # schema.xsd がZIPに含まれる
                    self.assertIn(f"{base}/{part.schema_filename}", names)
                    form = zf.read(f"{base}/{part.data_filename}").decode("utf-8")
                    kousei = zf.read(f"{base}/kousei.xml").decode("utf-8")

                root = ET.fromstring(form)
                # 様式IDが手続きの data_id と一致
                self.assertEqual(shell_text(root, "様式ID"), part.data_id)
                # 自手続きの届書数カウンタ = ダミー人数
                self.assertEqual(
                    shell_text(root, counter_tag), str(len(DUMMY_EMPLOYEES))
                )
                # 届書合計も同じ
                self.assertEqual(
                    shell_text(root, forms_nenkin_csv.TOTAL_COUNTER_TAG),
                    str(len(DUMMY_EMPLOYEES)),
                )
                # 他手続きのカウンタ・国年総件数は空のまま
                for tag in OTHER_COUNTER_TAGS:
                    if tag == counter_tag:
                        continue
                    self.assertEqual(shell_text(root, tag), "", f"{key}: {tag}")
                # ダミーの事業所名称がシェルに入る
                self.assertEqual(shell_text(root, "事業所名称"), "サンプル事業所")
                self.assertIn("サンプル事業所", form)
                # 事業所整理記号・事業所番号（ダミー設定）
                self.assertEqual(
                    shell_text(root, "事業所整理記号x都道府県コード"), "13"
                )
                self.assertEqual(shell_text(root, "事業所番号"), "12345")
                # 提出年月日（年は和暦年。元号タグの無い年は和暦で埋める
                # 規約に統一した。2026-11-28 は令和8年）
                section = root.find(".//提出年月日")
                assert section is not None
                self.assertEqual(section.findtext("年"), "8")
                self.assertEqual(section.findtext("月"), "11")
                self.assertEqual(section.findtext("日"), "28")
                # kousei.xml の手続名称は display_name（様式の公式名称）
                self.assertIn(proc.display_name, kousei)
                self.assertTrue(proc.implemented)
                self.assertTrue(proc.multi_person)

    def test_counter_follows_headcount(self):
        for key, (counter_tag, builder) in CASES.items():
            with self.subTest(procedure=key):
                xml = builder(DUMMY_EMPLOYEES[:1], DUMMY_CFG, filing_date=FILING_DATE)
                root = ET.fromstring(xml)
                self.assertEqual(shell_text(root, counter_tag), "1")
                self.assertEqual(
                    shell_text(root, forms_nenkin_csv.TOTAL_COUNTER_TAG), "1"
                )

    def test_unset_pension_codes_stay_empty(self):
        cfg = {"company": {"office_name": "サンプル事業所"}, "applicant": {}}
        xml = forms_nenkin_csv.build_santei_xml(
            DUMMY_EMPLOYEES, cfg, filing_date=FILING_DATE
        )
        root = ET.fromstring(xml)
        self.assertEqual(shell_text(root, "事業所整理記号x都道府県コード"), "")
        self.assertEqual(shell_text(root, "事業所番号"), "")
        self.assertEqual(shell_text(root, "事業所名称"), "サンプル事業所")

    def test_pension_numbers_normalized(self):
        # 都道府県コード・事業所番号・電話番号は数字のみ項目として正規化。
        # 郡市区記号・事業所記号は数字以外を含み得るためそのまま
        cfg = {
            **DUMMY_CFG,
            "company": {
                **DUMMY_CFG["company"],
                "pension_code_pref": "１３",
                "pension_code_city": "ア1",
                "pension_office_number": "123-45",
                "phone_area": "０３",
            },
        }
        xml = forms_nenkin_csv.build_santei_xml(
            DUMMY_EMPLOYEES, cfg, filing_date=FILING_DATE
        )
        root = ET.fromstring(xml)
        self.assertEqual(shell_text(root, "事業所整理記号x都道府県コード"), "13")
        self.assertEqual(shell_text(root, "事業所整理記号x郡市区記号"), "ア1")
        self.assertEqual(shell_text(root, "事業所番号"), "12345")
        self.assertEqual(shell_text(root, "市外局番"), "03")


if __name__ == "__main__":
    unittest.main()
