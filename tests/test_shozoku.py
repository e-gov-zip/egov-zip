"""所属選択・二以上事業所勤務届（shozoku_sentaku）のテスト。

ダミーデータのみを使う。政府側ファイルはフェイクで代用する。
この様式は単記用（kenpo）と違い、元号を数字コードではなく
元号名そのもので書く点が要点。
"""

from __future__ import annotations

import datetime
import zipfile
from pathlib import Path

import pytest

from egov_zip import generate, validate
from egov_zip.procedures import get_procedure

DUMMY_CFG = {
    "company": {
        "office_name": "サンプル事業所",
        "employer_name": "株式会社サンプル",
        "employer_address": "東京都千代田区千代田1-1-1",
        "office_address": "東京都千代田区千代田1-1-1",
        "phone_area": "03",
        "phone_city": "0000",
        "phone_subscriber": "0000",
        "corporate_number": "0000000000000",
        "kenpo_symbol_prefecture": "13",
        "kenpo_symbol_municipality": "01",
        "kenpo_symbol_office": "1234",
    },
    "applicant": {
        "name": "山田　太郎",
        "name_kana": "ヤマダ　タロウ",
        "postal_code": "100-0001",
        "address": "東京都千代田区千代田1-1-1",
        "address_kana": "トウキョウトチヨダクチヨダ",
        "phone": "03-0000-0000",
        "email": "example@example.co.jp",
    },
    "submission": {"office_name": "千代田年金事務所", "office_id": "DUMMYCODE"},
}

DUMMY_EMPLOYEE = {
    "name": "山田花子",
    "name_kana": "ヤマダハナコ",
    "birth_date": "1990-05-10",
    "my_number": "1234-5678-9012",
    "postal_code": "100-0001",
    "address": "東京都千代田区千代田2-2-2",
    "phone": "090-0000-0000",
    # 選択事業所（一部は明示、一部はフォールバック確認用に省略）
    "selected_office_insured_number": "101",
    "selected_office_acquisition_date": "2020-04-01",
    "selected_office_remuneration_currency": "300000",
    "selected_office_remuneration_in_kind": "0",
    "selected_office_remuneration_total": "300000",
    # 非選択事業所1（全項目）
    "unselected_office1_symbol_prefecture": "27",
    "unselected_office1_symbol_municipality": "02",
    "unselected_office1_symbol_office": "5678",
    "unselected_office1_insured_number": "202",
    "unselected_office1_name": "第二サンプル事業所",
    "unselected_office1_address": "大阪府大阪市北区梅田1-1-1",
    "unselected_office1_acquisition_date": "2026-04-01",
    "unselected_office1_remuneration_currency": "200000",
    "unselected_office1_remuneration_in_kind": "10000",
    "unselected_office1_remuneration_total": "210000",
}


def _fake_store(base: Path) -> Path:
    proc = get_procedure("shozoku_sentaku")
    part = proc.parts[0]
    d = base / "shozoku_sentaku" / part.folder
    d.mkdir(parents=True)
    (d / f"{part.data_id}.xsl").write_text("<!-- fake -->", encoding="utf-8")
    (d / f"{part.data_id}check.xml").write_text(
        "<check></check>", encoding="utf-8"
    )
    (d / f"{part.data_id}schema.xsd").write_text(
        "<xsd:schema/>", encoding="utf-8"
    )
    (d / f"{part.folder}tagmapping.xml").write_text(
        "<tagmapping/>", encoding="utf-8"
    )
    (d / "999000000000000001.xsl").write_text("<!-- fake -->", encoding="utf-8")
    (d / "999000000000000001check.xml").write_text(
        "<check></check>", encoding="utf-8"
    )
    return base


def _form_xml(zf: zipfile.ZipFile) -> str:
    names = [n for n in zf.namelist() if n.endswith("_01.xml")]
    assert len(names) == 1
    return zf.read(names[0]).decode("utf-8")


def test_shozoku_registry():
    proc = get_procedure("shozoku_sentaku")
    assert proc.implemented and proc.ids_verified
    part = proc.parts[0]
    assert part.folder == "4950013505555000"
    assert part.data_id == "495013505555005230"
    assert part.has_schema
    assert part.builder.endswith("build_shozoku_sentaku_xml")


def test_shozoku_generate_and_validate(tmp_path):
    store = _fake_store(tmp_path / "store")
    out = tmp_path / "shozoku.zip"
    generate.generate_zip(
        "shozoku_sentaku",
        [DUMMY_EMPLOYEE],
        DUMMY_CFG,
        out,
        templates_dir=store,
        filing_date=datetime.date(2026, 4, 1),
    )
    result = validate.validate_zip(out)
    assert result.ok, result.errors

    with zipfile.ZipFile(out) as zf:
        xml = _form_xml(zf)
        kousei_names = [n for n in zf.namelist() if n.endswith("/kousei.xml")]
        assert len(kousei_names) == 1
        kousei = zf.read(kousei_names[0]).decode("utf-8")
    # kousei の申請書様式バージョンは様式バージョン "6" のゼロ埋め4桁
    # （"0001" のままだとアプリが「様式バージョンが最新ではありません」
    # で読込を拒否する。2026-11-29 実アプリ往復で確認）
    assert "<申請書様式バージョン>0006</申請書様式バージョン>" in kousei
    # 被保険者（元号はコードではなく元号名そのもの）
    assert "<被保険者氏名x漢字氏名>山田花子</被保険者氏名x漢字氏名>" in xml
    assert "<被保険者氏名xカナ氏名>ヤマダハナコ</被保険者氏名xカナ氏名>" in xml
    assert "<元号>平成</元号>" in xml  # 1990年生まれ
    assert "<個人番号または基礎年金番号>123456789012</個人番号または基礎年金番号>" in xml
    # 選択事業所（ブロック1）: 記号は設定からのフォールバック
    assert "<事業所整理記号1x都道府県コード>13</事業所整理記号1x都道府県コード>" in xml
    assert "<事業所整理記号1x郡市区記号>01</事業所整理記号1x郡市区記号>" in xml
    assert "<事業所名称1>サンプル事業所</事業所名称1>" in xml
    assert "<被保険者整理番号1>101</被保険者整理番号1>" in xml
    assert "<元号>令和</元号>" in xml  # 2020-04-01 取得
    assert "<報酬月額1x通貨による報酬>300000</報酬月額1x通貨による報酬>" in xml
    # 非選択事業所（ブロック2）
    assert "<事業所整理記号2x都道府県コード>27</事業所整理記号2x都道府県コード>" in xml
    assert "<事業所名称2>第二サンプル事業所</事業所名称2>" in xml
    assert "<被保険者整理番号2>202</被保険者整理番号2>" in xml
    assert "<報酬月額2x通貨による報酬>200000</報酬月額2x通貨による報酬>" in xml
    assert "<報酬月額2x合計>210000</報酬月額2x合計>" in xml
    # ブロック3は空のまま
    assert "<事業所名称3/>" in xml
    # 標準報酬月額は既定で空欄（年金機構が決定）
    assert "<標準報酬月額x健/>" in xml
    assert "<標準報酬月額x厚/>" in xml
    # 被保険者住所・電話（ハイフン区切りを3分割）
    assert "<郵便番号x親番号>100</郵便番号x親番号>" in xml
    assert "<郵便番号x子番号>0001</郵便番号x子番号>" in xml
    assert "<被保険者住所>東京都千代田区千代田2-2-2</被保険者住所>" in xml
    assert "<電話番号x市外局番>090</電話番号x市外局番>" in xml
    assert "<電話番号x番号>0000</電話番号x番号>" in xml
    # 提出年月日は元号タグなし・和暦年（2026-04-01 = 令和8年）
    assert "<提出年月日>" in xml
    assert "<年>8</年>" in xml


def test_shozoku_remuneration_comma_stripped(tmp_path):
    """報酬月額は数字のみ項目: カンマ付き金額でもカンマを除いて書く。"""
    store = _fake_store(tmp_path / "store")
    out = tmp_path / "shozoku.zip"
    emp = dict(
        DUMMY_EMPLOYEE,
        selected_office_remuneration_currency="300,000",
        unselected_office1_remuneration_total="210,000",
    )
    generate.generate_zip(
        "shozoku_sentaku",
        [emp],
        DUMMY_CFG,
        out,
        templates_dir=store,
        filing_date=datetime.date(2026, 4, 1),
    )
    with zipfile.ZipFile(out) as zf:
        xml = _form_xml(zf)
    assert "<報酬月額1x通貨による報酬>300000</報酬月額1x通貨による報酬>" in xml
    assert "<報酬月額2x合計>210000</報酬月額2x合計>" in xml
    assert "300,000" not in xml
    assert "210,000" not in xml


def test_shozoku_selected_office_fallbacks(tmp_path):
    """選択事業所の明示キーが無い場合は既存の従業員・会社設定を使う。"""
    store = _fake_store(tmp_path / "store")
    emp = {
        "name": "佐藤一郎",
        "name_kana": "サトウイチロウ",
        "birth_date": "1980-01-15",
        "basic_pension_number": "1234567890",
        "insured_sort_number": "55",
        "hire_date": "2019-06-01",
        "remuneration_currency": "250000",
        "remuneration_total": "250000",
    }
    out = tmp_path / "shozoku2.zip"
    generate.generate_zip(
        "shozoku_sentaku", [emp], DUMMY_CFG, out, templates_dir=store,
        filing_date=datetime.date(2026, 4, 1),
    )
    with zipfile.ZipFile(out) as zf:
        xml = _form_xml(zf)
    assert "<元号>昭和</元号>" in xml  # 1980年生まれ
    assert "<個人番号または基礎年金番号>1234567890</個人番号または基礎年金番号>" in xml
    assert "<被保険者整理番号1>55</被保険者整理番号1>" in xml
    assert "<事業所名称1>サンプル事業所</事業所名称1>" in xml
    assert "<報酬月額1x通貨による報酬>250000</報酬月額1x通貨による報酬>" in xml
    # 非選択事業所は空
    assert "<事業所名称2/>" in xml
    assert "<被保険者整理番号2/>" in xml
