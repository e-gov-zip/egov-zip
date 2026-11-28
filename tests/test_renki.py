"""連記式（CSV形式届書総括票）2手続きのテスト。ダミーデータのみ使用。

政府側ファイルはテスト自身が作る小さな偽ファイルで代替する。
個人別CSVの配置・レイアウトは収集資料から未確定のため、生成ZIPには
CSVが含まれないこと（extra_builder 未配線）もあわせて確認する。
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
        # CSVの配置が未確定な間は extra_builder を配線しない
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
            # 個人別CSVは未確定のためZIPに入れない
            self.assertFalse(
                any(n.lower().endswith(".csv") for n in names),
                f"CSV must not be placed in ZIP yet: {names}",
            )
            # 全フォルダ（構成部＋F01＋T01＋T02）が揃う
            for part in proc.parts:
                self.assertIn(f"TestRootId_renki0001/{part.folder}/", names)

    def test_shutoku_renki(self):
        self._check("shutoku_renki")

    def test_soshitsu_renki(self):
        self._check("soshitsu_renki")


class RenkiCsvTest(unittest.TestCase):
    """CSV参考実装（公式レイアウトではない）の単体テスト。"""

    def test_shutoku_csv_rows(self):
        data = build_shutoku_renki_csv(DUMMY_EMPLOYEES, DUMMY_CFG)
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
        self.assertEqual(len(rows), 3)  # 見出し + 2名
        self.assertIn("被保険者氏名", rows[0])
        name_idx = rows[0].index("被保険者氏名")
        self.assertEqual(rows[1][name_idx], "山田　花子")
        self.assertEqual(rows[2][name_idx], "佐藤　一郎")

    def test_soshitsu_csv_rows(self):
        data = build_soshitsu_renki_csv(DUMMY_EMPLOYEES, DUMMY_CFG)
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
        self.assertEqual(len(rows), 3)
        self.assertIn("離職年月日", rows[0])
        sep_idx = rows[0].index("離職年月日")
        self.assertEqual(rows[2][sep_idx], "2026-10-31")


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
