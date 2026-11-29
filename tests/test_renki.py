"""連記式（CSV形式届書総括票）2手続きのテスト。ダミーデータのみ使用。

政府側ファイルはテスト自身が作る小さな偽ファイルで代替する。
個人別CSVは公式レイアウト（仕様書第14.00版 §4.1）で生成され、
ZIPには入れずZIPと並べて出力されることを確認する。CSVレイアウトの
詳細テストは tests/test_csv_modules.py にある。
"""

from __future__ import annotations

import csv
import io
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.forms_renki import (  # noqa: E402
    build_shutoku_renki_csv,
    build_shutoku_renki_xml,
    build_soshitsu_renki_csv,
)
from egov_zip.generate import generate_zip  # noqa: E402
from egov_zip.procedures import PROCEDURES  # noqa: E402
from egov_zip.validate import validate_zip  # noqa: E402

from tests.test_egov_zip import DUMMY_CFG, DUMMY_EMPLOYEE  # noqa: E402

DUMMY_EMPLOYEE_2 = dict(
    DUMMY_EMPLOYEE,
    employee_id="E0002",
    name="佐藤　一郎",
    name_kana="サトウ　イチロウ",
    sex="1",
    birth_date="1985-11-20",
    hire_date="2026-04-15",
    separation_date="2026-10-31",
)

DUMMY_EMPLOYEES = [DUMMY_EMPLOYEE, DUMMY_EMPLOYEE_2]


def make_fake_template_store(root: str, key: str) -> str:
    store = os.path.join(root, "templates")
    proc = PROCEDURES[key]
    for part in proc.parts:
        folder_dir = os.path.join(store, proc.key, part.folder)
        os.makedirs(folder_dir)
        for fname in part.government_files():
            with open(os.path.join(folder_dir, fname), "wb") as f:
                f.write(b"<!-- fake government file for tests -->\n")
    return store


class RenkiGenerateTest(unittest.TestCase):
    def _check(self, key: str):
        proc = PROCEDURES[key]
        self.assertTrue(proc.implemented)
        self.assertTrue(proc.multi_person)
        # 個人別CSVは csv_builder で配線され、ZIPの外に並べて出る
        self.assertIsNotNone(proc.csv_builder)
        self.assertIsNone(proc.extra_builder)
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td, key)
            out = os.path.join(td, "out.zip")
            generate_zip(
                key,
                DUMMY_EMPLOYEES,
                DUMMY_CFG,
                out,
                templates_dir=store,
                random_id="TestRootId_renki0001",
            )
            rep = validate_zip(out)
            self.assertTrue(rep.ok, str(rep))
            self.assertEqual(rep.procedure.key, key)

            f01 = next(p for p in proc.parts if p.data_id)
            base = f"TestRootId_renki0001/{f01.folder}"
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
                form = zf.read(f"{base}/{f01.data_filename}").decode("utf-8")
            # 届出件数 = ダミーの人数（2名）
            self.assertIn("<届出件数>2</届出件数>", form)
            # 事業所番号（ダミー設定）が総括票に入る
            self.assertIn("<事業所番号4桁>0000</事業所番号4桁>", form)
            self.assertIn("<事業所番号6桁>000000</事業所番号6桁>", form)
            self.assertIn("<事業所番号CD>0</事業所番号CD>", form)
            # 事業所名称・あて先（ダミー設定）も入る
            self.assertIn("<事業所名称>サンプル事業所</事業所名称>", form)
            self.assertIn("<あて先>○○公共職業安定所長</あて先>", form)
            # 個人別CSVはZIPには入れない（仕様: 電子添付書類として別添）
            self.assertFalse(
                any(n.lower().endswith(".csv") for n in names),
                f"CSV must not be placed in ZIP: {names}",
            )
            # 代わりにZIPと並べてCSVファイルが出力される
            csvs = [n for n in os.listdir(td) if n.lower().endswith(".csv")]
            self.assertEqual(len(csvs), 1, os.listdir(td))
            # 全フォルダ（構成部＋F01＋T01＋T02）が揃う
            for part in proc.parts:
                self.assertIn(f"TestRootId_renki0001/{part.folder}/", names)

    def test_shutoku_renki(self):
        self._check("shutoku_renki")

    def test_soshitsu_renki(self):
        self._check("soshitsu_renki")


class RenkiCsvTest(unittest.TestCase):
    """公式CSVレイアウトの最小確認（詳細は test_csv_modules.py）。"""

    def _rows(self, data: bytes):
        text = data.decode("shift_jis")
        return list(csv.reader(io.StringIO(text)))

    def test_shutoku_csv_structure(self):
        data = build_shutoku_renki_csv(DUMMY_EMPLOYEES, DUMMY_CFG)
        rows = self._rows(data)
        # FD管理(項目行+データ) [kanri] 事業所数 事業所情報 [data] 項目行 + 2名
        self.assertEqual(rows[2], ["[kanri]"])
        self.assertEqual(rows[7], ["[data]"])
        self.assertEqual(len(rows), 11)
        self.assertEqual(len(rows[8]), 63)
        self.assertEqual(len(rows[9]), 63)
        name_idx = rows[8].index("被保険者氏名")
        self.assertEqual(rows[9][name_idx], "山田　花子")
        self.assertEqual(rows[10][name_idx], "佐藤　一郎")

    def test_soshitsu_csv_structure(self):
        # ダミーは separation_ticket 未指定 → 交付あり（524項目）
        data = build_soshitsu_renki_csv(DUMMY_EMPLOYEES, DUMMY_CFG)
        rows = self._rows(data)
        self.assertEqual(len(rows[8]), 524)
        self.assertEqual(len(rows[9]), 524)
        ticket_idx = rows[8].index("離職票交付希望")
        self.assertEqual(rows[9][ticket_idx], "1")


class RenkiNormalizeDigitsTest(unittest.TestCase):
    def test_soukatsuhyo_numbers_normalized(self):
        # 総括票の事業所番号・電話番号は数字のみ項目として正規化する
        cfg = {
            **DUMMY_CFG,
            "company": {
                **DUMMY_CFG["company"],
                "insured_number_6": "1234-56",
                "phone_city": "000-0",
            },
        }
        xml = build_shutoku_renki_xml([DUMMY_EMPLOYEE], cfg)
        self.assertIn("<事業所番号6桁>123456</事業所番号6桁>", xml)
        self.assertIn("<市内局番>0000</市内局番>", xml)


if __name__ == "__main__":
    unittest.main()
