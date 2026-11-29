"""個人別CSVモジュール（雇用保険連記式・年金CSV方式）のテスト。

ダミーデータのみ使用。項目数・構造は公式仕様書の転記値で検証する:
- 雇用保険: 厚労省 仕様書 第14.00版 §4.1（取得63 / 喪失なし56 /
  喪失あり524項目、Shift_JIS・項目行あり）
- 年金: 日本年金機構 届書作成仕様書 第17.0版 第4章
  （算定基礎53 / 月額変更49 / 賞与21 / 被扶養者106項目、ヘッダ行なし）
"""

from __future__ import annotations

import csv
import datetime
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip import csv_nenkin, csv_renki  # noqa: E402
from egov_zip.csv_common import to_halfwidth_kana, wareki_code_parts  # noqa: E402
from egov_zip.generate import generate_application  # noqa: E402
from egov_zip.procedures import PROCEDURES  # noqa: E402

from tests.test_egov_zip import DUMMY_CFG, DUMMY_EMPLOYEE  # noqa: E402
from tests.test_renki import DUMMY_EMPLOYEES, make_fake_template_store  # noqa: E402

FILING = datetime.date(2026, 11, 28)

NENKIN_CFG = {
    "company": {
        "office_name": "サンプル事業所",
        "employer_name": "株式会社サンプル",
        "employer_address": "東京都千代田区千代田1-1-1",
        "office_postal_code": "100-0001",
        "phone_area": "03",
        "phone_city": "0000",
        "phone_subscriber": "0000",
        "pension_code_pref": "13",
        "pension_code_city": "01",
        "pension_code_office": "0001",
        "pension_office_number": "12345",
    },
    "applicant": {},
}

NENKIN_EMP = {
    "name": "山田　花子",
    "name_kana": "ヤマダ　ハナコ",
    "birth_date": "1990-05-10",
    "sex": "2",
    "pension_number": "0001",
    "my_number": "000000000000",
    "basic_pension_number": "000011112222",
    "santei_apply_ym": "2026-07",
    "santei_m4_currency": "100000",
    "santei_m4_in_kind": "10000",
    "santei_m5_currency": "100000",
    "santei_m6_currency": "100000",
    "gekkan_revision_ym": "2026-12",
    "gekkan_m1_currency": "90000",
    "gekkan_m2_currency": "90000",
    "gekkan_m3_currency": "90000",
    "bonus_date": "2026-06-15",
    "bonus_currency": "200000",
    "bonus_in_kind": "5000",
    "spouse_name": "山田　太郎",
    "spouse_name_kana": "ヤマダ　タロウ",
    "spouse_birth_date": "1988-01-20",
}


def parse(data: bytes) -> list[list[str]]:
    text = data.decode("shift_jis")  # 復号できなければ例外で落ちる
    return list(csv.reader(io.StringIO(text)))


class EncodingTest(unittest.TestCase):
    def test_shift_jis_and_crlf(self):
        for data in (
            csv_renki.build_shutoku_renki_csv(DUMMY_EMPLOYEES, DUMMY_CFG, FILING),
            csv_nenkin.build_santei_csv([NENKIN_EMP], NENKIN_CFG, FILING),
        ):
            data.decode("shift_jis")
            self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
            self.assertTrue(data.endswith(b"\r\n"))

    def test_halfwidth_kana(self):
        self.assertEqual(to_halfwidth_kana("ヤマダ　ハナコ"), "ﾔﾏﾀﾞ ﾊﾅｺ")
        self.assertEqual(to_halfwidth_kana("ガッコウ"), "ｶﾞｯｺｳ")
        self.assertEqual(to_halfwidth_kana("パピプ"), "ﾊﾟﾋﾟﾌﾟ")
        self.assertEqual(to_halfwidth_kana("ｱｲｳ"), "ｱｲｳ")  # 既に半角は不変

    def test_wareki_code_parts(self):
        self.assertEqual(wareki_code_parts("1990-05-10"), ("7", "020510"))
        self.assertEqual(wareki_code_parts("2026-11-28"), ("9", "081128"))
        self.assertEqual(wareki_code_parts("1988-01-20"), ("5", "630120"))
        self.assertEqual(wareki_code_parts(""), ("", ""))


class RenkiCsvLayoutTest(unittest.TestCase):
    def test_shutoku_layout(self):
        data = csv_renki.build_shutoku_renki_csv(
            DUMMY_EMPLOYEES, DUMMY_CFG, FILING
        )
        rows = parse(data)
        self.assertEqual(rows[0], csv_renki.FD_HEADER)
        fd = rows[1]
        self.assertEqual(fd[2], "001")       # ＦＤ通番（既定）
        self.assertEqual(fd[3], "20261128")  # 作成年月日（西暦）
        self.assertEqual(fd[4], "22223")     # 代表届書コード
        self.assertEqual(fd[5], "07")        # 連記式項目バージョン（取得）
        self.assertEqual(rows[2], ["[kanri]"])
        self.assertEqual(rows[4][1], "001")  # 事業所情報数
        self.assertEqual(len(rows[6]), 12)   # 事業所情報
        self.assertEqual(rows[7], ["[data]"])
        self.assertEqual(rows[8], csv_renki.SHUTOKU_HEADER)
        for row in rows[9:]:
            self.assertEqual(len(row), 63)
        rec = rows[9]
        self.assertEqual(rec[0], "10101")
        kana_idx = csv_renki.SHUTOKU_HEADER.index("被保険者氏名フリガナ（カタカナ）")
        self.assertEqual(rec[kana_idx], "ﾔﾏﾀﾞ ﾊﾅｺ")  # 半角カナ化
        # 生年月日 1990-05-10 は元号名「平成」で入る
        era_idx = csv_renki.SHUTOKU_HEADER.index("生年月日（元号）")
        self.assertEqual(rec[era_idx:era_idx + 4], ["平成", "2", "5", "10"])
        # 資格取得年月日 2026-04-01 は「令和」
        hire_idx = csv_renki.SHUTOKU_HEADER.index("資格取得年月日（元号）")
        self.assertEqual(rec[hire_idx:hire_idx + 4], ["令和", "8", "4", "1"])

    def test_soshitsu_nashi_layout(self):
        data = csv_renki.build_soshitsu_renki_csv(
            DUMMY_EMPLOYEES, DUMMY_CFG, FILING,
            options={"csv_variant": "soshitsu_nashi"},
        )
        rows = parse(data)
        self.assertEqual(rows[1][5], "05")  # バージョン（喪失なし）
        self.assertEqual(rows[8], csv_renki.SOSHITSU_HEADER)
        for row in rows[9:]:
            self.assertEqual(len(row), 56)
        ticket_idx = csv_renki.SOSHITSU_HEADER.index("離職票交付希望")
        self.assertEqual(rows[9][ticket_idx], "2")  # 交付なしは固定で2

    def test_soshitsu_ari_layout(self):
        emp = dict(
            DUMMY_EMPLOYEE,
            loss_date="2026-10-31",
            separation_reason="自己都合による退職",
            wage_base_days_1="20",
            wage_amount_a_1="100000",
            wage_amount_b_1="5000",
        )
        data = csv_renki.build_soshitsu_ari_csv([emp], DUMMY_CFG, FILING)
        rows = parse(data)
        self.assertEqual(rows[1][5], "01")  # バージョン（喪失あり）
        # 全角ハイフン U+FF0D は Shift_JIS 0x815C 経由で U+2015 に
        # 往復変換される（同一バイト列の等価表現）ため正規化して比較
        self.assertEqual(
            rows[8],
            [h.replace("－", "―") for h in csv_renki.SOSHITSU_ARI_HEADER],
        )
        rec = rows[9]
        self.assertEqual(len(rec), 524)
        ticket_idx = csv_renki.SOSHITSU_ARI_HEADER.index("離職票交付希望")
        self.assertEqual(rec[ticket_idx], "1")
        days_idx = csv_renki.SOSHITSU_ARI_HEADER.index("賃金支払基礎日数01")
        self.assertEqual(rec[days_idx], "20")
        total_idx = csv_renki.SOSHITSU_ARI_HEADER.index("賃金額計01")
        self.assertEqual(rec[total_idx], "")  # 計は明示値のみ（自動計算しない）
        reason_idx = csv_renki.SOSHITSU_ARI_HEADER.index("具体的事情記載欄")
        self.assertEqual(rec[reason_idx], "自己都合による退職")
        # 離職日の翌日（2026-11-01）
        next_m = csv_renki.SOSHITSU_ARI_HEADER.index("離職日の翌日（月）")
        self.assertEqual(rec[next_m:next_m + 2], ["11", "1"])

    def test_variant_inference_and_serial(self):
        emps = [dict(e, separation_ticket="2") for e in DUMMY_EMPLOYEES]
        self.assertEqual(csv_renki.soshitsu_variant(emps, None), "soshitsu_nashi")
        self.assertEqual(csv_renki.soshitsu_variant(DUMMY_EMPLOYEES, None), "soshitsu_ari")
        name, _ = csv_renki.build_soshitsu_renki_csv_file(emps, DUMMY_CFG, FILING)
        self.assertEqual(name, "10191-soshitsu.csv")
        name, _ = csv_renki.build_shutoku_renki_csv_file(
            DUMMY_EMPLOYEES, DUMMY_CFG, FILING
        )
        self.assertEqual(name, "10101-shutoku.csv")
        rows = parse(csv_renki.build_shutoku_renki_csv(
            DUMMY_EMPLOYEES, DUMMY_CFG, FILING, options={"fd_serial": "5"}
        ))
        self.assertEqual(rows[1][2], "005")


class NenkinCsvLayoutTest(unittest.TestCase):
    def _check_common(self, data: bytes, code: str, field_count: int):
        rows = parse(data)
        self.assertEqual(len(rows[0]), 6)          # 媒体管理レコード
        self.assertEqual(rows[0][0:3], ["13", "01", "0001"])
        self.assertEqual(rows[0][3], "001")        # 媒体通番（既定）
        self.assertEqual(rows[0][4], "20261128")   # 作成年月日
        self.assertEqual(rows[0][5], "22223")      # 代表届書コード
        self.assertEqual(rows[1], ["[kanri]"])
        self.assertEqual(rows[2], ["", "001"])     # 事業所数情報
        self.assertEqual(len(rows[3]), 12)         # 事業所情報
        self.assertEqual(rows[3][3], "12345")      # 事業所番号
        self.assertEqual(rows[4], ["[data]"])
        rec = rows[5]
        self.assertEqual(len(rec), field_count)
        self.assertEqual(rec[0], code)
        return rec

    def test_santei(self):
        data = csv_nenkin.build_santei_csv([NENKIN_EMP], NENKIN_CFG, FILING)
        rec = self._check_common(data, "2225700", 53)
        f = csv_nenkin.SANTEI_FIELDS
        # 生年月日: 元号コード7（平成）+ 020510
        i = f.index("元号（生年月日）")
        self.assertEqual(rec[i:i + 2], ["7", "020510"])
        # 適用年月 2026-07: 元号コード9（令和）・8年・07月
        i = f.index("元号（適用年月）")
        self.assertEqual(rec[i:i + 3], ["9", "08", "07"])
        # 合計は通貨+現物で自動計算される（仕様のクロスチェック）
        i = f.index("合計（４月）")
        self.assertEqual(rec[i], "110000")
        i = f.index("総計")
        self.assertEqual(rec[i], "310000")
        # 基礎年金番号の分割
        i = f.index("課所符号（年番）")
        self.assertEqual(rec[i:i + 2], ["0000", "11112222"])
        # 氏名（カナ）は半角
        i = f.index("被保険者氏名（カナ）")
        self.assertEqual(rec[i], "ﾔﾏﾀﾞ ﾊﾅｺ")

    def test_gekkan(self):
        data = csv_nenkin.build_gekkan_csv([NENKIN_EMP], NENKIN_CFG, FILING)
        rec = self._check_common(data, "2221700", 49)
        f = csv_nenkin.GEKKAN_FIELDS
        # 改定月 2026-12 → 給与支給月は 09/10/11（仕様の例示どおり）
        i = f.index("給与支給月（前三ヶ月）")
        self.assertEqual(rec[i:i + 3], ["09", "10", "11"])
        i = f.index("合計（前三ヶ月）")
        self.assertEqual(rec[i], "90000")

    def test_shoyo(self):
        data = csv_nenkin.build_shoyo_csv([NENKIN_EMP], NENKIN_CFG, FILING)
        rec = self._check_common(data, "2265700", 21)
        f = csv_nenkin.SHOYO_FIELDS
        i = f.index("元号（賞与支払年月日）")
        self.assertEqual(rec[i:i + 2], ["9", "080615"])
        i = f.index("合計（賞与額）")
        self.assertEqual(rec[i], "205000")

    def test_hifuyosha(self):
        data = csv_nenkin.build_hifuyosha_csv([NENKIN_EMP], NENKIN_CFG, FILING)
        rec = self._check_common(data, "2202700", 106)
        f = csv_nenkin.HIFUYOSHA_FIELDS
        i = f.index("配偶者氏名（漢字）")
        self.assertEqual(rec[i], "山田　太郎")
        i = f.index("配偶者生年月日（元号）")
        self.assertEqual(rec[i:i + 2], ["5", "630120"])  # 1988-01-20 は昭和63年
        i = f.index("元号（事業主等受付年月日）")
        self.assertEqual(rec[i:i + 2], ["9", "081128"])  # 受付日=届出日

    def test_filename_is_fixed(self):
        name, _ = csv_nenkin.build_nenkin_csv_file(
            "santei", [NENKIN_EMP], NENKIN_CFG, FILING
        )
        self.assertEqual(name, "SHFD0006.CSV")


class GenerateIntegrationTest(unittest.TestCase):
    def test_generate_application_writes_sidecar_csv(self):
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td, "santei")
            out = os.path.join(td, "out.zip")
            result = generate_application(
                "santei", [NENKIN_EMP], NENKIN_CFG, out,
                templates_dir=store, filing_date=FILING,
                random_id="TestRootId_csv000001",
            )
            self.assertEqual(result["zip_path"], out)
            self.assertEqual(len(result["csv_paths"]), 1)
            csv_path = result["csv_paths"][0]
            self.assertEqual(os.path.basename(csv_path), "SHFD0006.CSV")
            with open(csv_path, "rb") as fh:
                rows = parse(fh.read())
            self.assertEqual(len(rows[5]), 53)
            import zipfile
            with zipfile.ZipFile(out) as zf:
                self.assertFalse(
                    any(n.lower().endswith(".csv") for n in zf.namelist())
                )
            self.assertIsNotNone(PROCEDURES["santei"].csv_builder)


if __name__ == "__main__":
    unittest.main()
