import unittest

from egov_zip.privacy import is_my_number_field, strip_my_numbers


class TestMyNumberDefaultOff(unittest.TestCase):
    def test_strip_removes_all_my_number_fields(self):
        rows = [{
            "name": "山田　花子",
            "my_number": "123456789012",
            "spouse_my_number": "210987654321",
            "dependent1_my_number": "111122223333",
            "basic_pension_number": "1234567890",
        }]
        out, stripped = strip_my_numbers(rows)
        self.assertEqual(out[0]["my_number"], "")
        self.assertEqual(out[0]["spouse_my_number"], "")
        self.assertEqual(out[0]["dependent1_my_number"], "")
        # 基礎年金番号は番号法の個人番号ではないので除去対象外
        self.assertEqual(out[0]["basic_pension_number"], "1234567890")
        self.assertEqual(set(stripped), {"my_number", "spouse_my_number", "dependent1_my_number"})
        # 元データは書き換えない
        self.assertEqual(rows[0]["my_number"], "123456789012")

    def test_strip_no_values_reports_nothing(self):
        out, stripped = strip_my_numbers([{"name": "x", "my_number": ""}])
        self.assertEqual(stripped, [])

    def test_is_my_number_field(self):
        self.assertTrue(is_my_number_field("my_number"))
        self.assertTrue(is_my_number_field("spouse_my_number"))
        self.assertFalse(is_my_number_field("basic_pension_number"))
        self.assertFalse(is_my_number_field("my_number_note"))


if __name__ == "__main__":
    unittest.main()
