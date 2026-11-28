"""添付書類の同梱（本体 kousei.xml のマニフェスト + 同フォルダ配置）のテスト。

ダミーデータだけを使う。実機検証（2026-11-29）で確定した形式:
- 添付ファイル本体は本体 kousei.xml と同じフォルダに置く
- 本体 kousei.xml の構成情報内、提出先情報の直後に
  添付書類属性情報ブロックを置く
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from egov_zip.attachments import normalize_attachments  # noqa: E402
from egov_zip.generate import generate_zip  # noqa: E402
from egov_zip.kousei import build_kousei_xml  # noqa: E402
from egov_zip.procedures import PROCEDURES  # noqa: E402
from egov_zip.validate import validate_zip  # noqa: E402
from tests.test_soshitsu import (  # noqa: E402
    DUMMY_CFG,
    DUMMY_EMPLOYEE,
    make_fake_template_store,
)

PDF_BYTES = b"%PDF-1.4 dummy attachment for tests\n"

MANIFEST_SNIPPET = (
    "\t\t<添付書類属性情報>\n"
    "\t\t\t<添付種別>添付</添付種別>\n"
    "\t\t\t<添付書類名称>賃金台帳</添付書類名称>\n"
    "\t\t\t<添付書類ファイル名称>賃金台帳ダミー.pdf</添付書類ファイル名称>\n"
    "\t\t\t<提出情報>1</提出情報>\n"
    "\t\t</添付書類属性情報>"
)


class NormalizeAttachmentsTest(unittest.TestCase):
    def test_data_form(self):
        out = normalize_attachments(
            [{"name": "賃金台帳", "file_name": "a.pdf", "data": PDF_BYTES}]
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["data"], PDF_BYTES)
        self.assertTrue(out[0]["submit"])
        self.assertEqual(out[0]["kind"], "添付")

    def test_rejects_bad_extension(self):
        with self.assertRaises(ValueError):
            normalize_attachments(
                [{"name": "x", "file_name": "a.exe", "data": b"x"}]
            )

    def test_rejects_path_separator(self):
        with self.assertRaises(ValueError):
            normalize_attachments(
                [{"name": "x", "file_name": "sub/a.pdf", "data": b"x"}]
            )

    def test_rejects_duplicate_file_name(self):
        with self.assertRaises(ValueError):
            normalize_attachments(
                [
                    {"name": "x", "file_name": "a.pdf", "data": b"x"},
                    {"name": "y", "file_name": "a.pdf", "data": b"y"},
                ]
            )

    def test_rejects_missing_name(self):
        with self.assertRaises(ValueError):
            normalize_attachments([{"file_name": "a.pdf", "data": b"x"}])


class KouseiManifestTest(unittest.TestCase):
    ATTS = [
        {
            "name": "賃金台帳",
            "file_name": "賃金台帳ダミー.pdf",
            "submit": True,
            "kind": "添付",
        }
    ]

    def test_multi_part_manifest_after_submission(self):
        xml = build_kousei_xml(PROCEDURES["soshitsu_ari"], DUMMY_CFG, self.ATTS)
        self.assertIn(MANIFEST_SNIPPET, xml)
        # 提出先情報の直後・構成情報の内側にあること
        self.assertLess(xml.index("</提出先情報>"), xml.index("<添付書類属性情報>"))
        self.assertLess(xml.index("</添付書類属性情報>"), xml.index("</構成情報>"))

    def test_single_part_manifest(self):
        xml = build_kousei_xml(PROCEDURES["shutoku"], DUMMY_CFG, self.ATTS)
        self.assertIn(MANIFEST_SNIPPET, xml)
        self.assertLess(xml.index("</提出先情報>"), xml.index("<添付書類属性情報>"))
        self.assertLess(
            xml.index("</添付書類属性情報>"), xml.index("<申請書属性情報>")
        )

    def test_no_attachments_no_manifest(self):
        xml = build_kousei_xml(PROCEDURES["soshitsu_ari"], DUMMY_CFG)
        self.assertNotIn("添付書類属性情報", xml)


class GenerateWithAttachmentsTest(unittest.TestCase):
    def test_zip_contains_files_and_validates(self):
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td)
            out = os.path.join(td, "out.zip")
            generate_zip(
                "soshitsu_ari",
                DUMMY_EMPLOYEE,
                DUMMY_CFG,
                out,
                templates_dir=store,
                random_id="TestRootId_00000009",
                attachments=[
                    {
                        "name": "賃金台帳",
                        "file_name": "賃金台帳ダミー.pdf",
                        "data": PDF_BYTES,
                    },
                    {
                        "name": "退職願",
                        "file_name": "退職願ダミー.pdf",
                        "data": PDF_BYTES,
                    },
                ],
            )
            zf = zipfile.ZipFile(out)
            names = zf.namelist()
            root = names[0].rstrip("/")
            kousei_folder = PROCEDURES["soshitsu_ari"].kousei_part.folder
            self.assertIn(f"{root}/{kousei_folder}/賃金台帳ダミー.pdf", names)
            self.assertIn(f"{root}/{kousei_folder}/退職願ダミー.pdf", names)
            self.assertEqual(
                zf.read(f"{root}/{kousei_folder}/賃金台帳ダミー.pdf"), PDF_BYTES
            )
            kousei = zf.read(f"{root}/{kousei_folder}/kousei.xml").decode("utf-8")
            self.assertEqual(kousei.count("<添付書類属性情報>"), 2)
            rep = validate_zip(out)
            self.assertTrue(rep.ok, str(rep))
            attach_warnings = [w for w in rep.warnings if "添付" in w]
            self.assertEqual(attach_warnings, [], str(rep))

    def test_validate_flags_manifest_without_file(self):
        # マニフェストだけあってファイルが無いZIPは検証エラーになる
        with tempfile.TemporaryDirectory() as td:
            store = make_fake_template_store(td)
            out = os.path.join(td, "out.zip")
            generate_zip(
                "soshitsu_ari",
                DUMMY_EMPLOYEE,
                DUMMY_CFG,
                out,
                templates_dir=store,
                random_id="TestRootId_00000010",
                attachments=[
                    {
                        "name": "賃金台帳",
                        "file_name": "賃金台帳ダミー.pdf",
                        "data": PDF_BYTES,
                    }
                ],
            )
            zf = zipfile.ZipFile(out)
            items = [(i, zf.read(i.filename)) for i in zf.infolist()]
            broken = os.path.join(td, "broken.zip")
            with zipfile.ZipFile(broken, "w", zipfile.ZIP_DEFLATED) as zo:
                for info, data in items:
                    if info.filename.endswith(".pdf"):
                        continue
                    zo.writestr(info, data)
            rep = validate_zip(broken)
            self.assertFalse(rep.ok)
            self.assertTrue(
                any("ファイル本体がありません" in e for e in rep.errors),
                str(rep),
            )


if __name__ == "__main__":
    unittest.main()
