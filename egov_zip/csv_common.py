"""CSV形式届書に共通する基盤処理。

雇用保険（厚労省仕様書 第14.00版 §4.1）と年金（日本年金機構
届書作成仕様書 第17.0版 第4章）は、どちらも Shift_JIS・カンマ区切り・
CRLF のCSVで、[kanri] / [data] の識別行を持つ。ここでは両方式で
共有できる変換だけを置く。レコード固有の項目順は各方式のモジュール
（forms_renki / forms_nenkin_csv）が仕様書の項目構成どおりに定義する。
"""

from __future__ import annotations

import csv
import datetime
import io
import re

from .config import dig
from .kousei import normalize_digits, split_postal_code
from .wareki import to_wareki

# 年金CSVの元号コード（仕様書 第17.0版の共通事項）
ERA_CODES = {"明治": "1", "大正": "3", "昭和": "5", "平成": "7", "令和": "9"}

_FULLWIDTH_KANA = (
    "ァアィイゥウェエォオカキクケコサシスセソタチッツテトナニヌネノ"
    "ハヒフヘホマミムメモャヤュユョヨラリルレロワヰヱヲン"
)
_HALFWIDTH_KANA = (
    "ｧｱｨｲｩｳｪｴｫｵｶｷｸｹｺｻｼｽｾｿﾀﾁｯﾂﾃﾄﾅﾆﾇﾈﾉ"
    "ﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓｬﾔｭﾕｮﾖﾗﾘﾙﾚﾛﾜｲｴｦﾝ"
)
assert len(_FULLWIDTH_KANA) == len(_HALFWIDTH_KANA) == 57
_KANA_MAP = dict(zip(_FULLWIDTH_KANA, _HALFWIDTH_KANA))
_KANA_MAP.update({"ヮ": "ﾜ", "ヴ": "ｳﾞ", "ヵ": "ｶ", "ヶ": "ｹ"})
# 濁点・半濁点は半角カナでは結合記号（ﾞ U+FF9E / ﾟ U+FF9F）で表す
_KANA_MAP.update(
    {
        "ガ": "ｶﾞ", "ギ": "ｷﾞ", "グ": "ｸﾞ", "ゲ": "ｹﾞ", "ゴ": "ｺﾞ",
        "ザ": "ｻﾞ", "ジ": "ｼﾞ", "ズ": "ｽﾞ", "ゼ": "ｾﾞ", "ゾ": "ｿﾞ",
        "ダ": "ﾀﾞ", "ヂ": "ﾁﾞ", "ヅ": "ﾂﾞ", "デ": "ﾃﾞ", "ド": "ﾄﾞ",
        "バ": "ﾊﾞ", "ビ": "ﾋﾞ", "ブ": "ﾌﾞ", "ベ": "ﾍﾞ", "ボ": "ﾎﾞ",
        "パ": "ﾊﾟ", "ピ": "ﾋﾟ", "プ": "ﾌﾟ", "ペ": "ﾍﾟ", "ポ": "ﾎﾟ",
        "ヷ": "ﾜﾞ", "ヸ": "ｲﾞ", "ヹ": "ｴﾞ", "ヺ": "ｦﾞ",
        "　": " ", "ー": "ｰ",
    }
)


def to_halfwidth_kana(value: str | None) -> str:
    """全角カタカナを半角カナへ変換する（姓名の間は半角スペース）。

    CSV仕様の氏名（カナ）項目は半角カナで設定する。既に半角の文字や
    カナ以外（漢字・英数字）はそのまま残す。
    """
    return "".join(_KANA_MAP.get(ch, ch) for ch in str(value or ""))


def value_of(source: dict, *keys: str) -> str:
    """複数のキー候補から最初に空でない値を返す。"""
    for key in keys:
        if key in source and source[key] is not None:
            v = source[key]
            if isinstance(v, (dict, list)):
                continue
            text = str(v).strip()
            if text != "":
                return text
    return ""


def cfg_value(cfg: dict, section: str, *keys: str) -> str:
    for key in keys:
        v = dig(cfg, section, key)
        if v:
            return v
    return ""


def digits(value: str | None) -> str:
    return normalize_digits(value)


def wareki_parts(value: str | None) -> tuple[str, str, str, str]:
    """ISO日付を (元号名, 年, 月, 日) にする。空なら全て空。"""
    text = str(value or "").strip()
    if not text:
        return "", "", "", ""
    era, year, month, day = to_wareki(text)
    return era, year, month, day


def wareki_code_parts(value: str | None) -> tuple[str, str]:
    """ISO日付を年金CSV形式 (元号コード, YYMMDD) にする。"""
    text = str(value or "").strip()
    if not text:
        return "", ""
    era, year, month, day = to_wareki(text)
    return ERA_CODES[era], f"{int(year):02d}{int(month):02d}{int(day):02d}"


def wareki_code_year_month(value: str | None) -> tuple[str, str, str]:
    """YYYY-MM / YYYY-MM-DD を (元号コード, 年2桁, 月2桁) にする。"""
    text = str(value or "").strip()
    if not text:
        return "", "", ""
    if re.fullmatch(r"\d{4}-\d{2}", text):
        text += "-01"
    era, year, month, _day = to_wareki(text)
    return ERA_CODES[era], f"{int(year):02d}", f"{int(month):02d}"


def western_parts(value: str | None) -> tuple[str, str, str]:
    """ISO日付を西暦の (年, 月, 日) にする（雇用保険の在留期間用）。"""
    text = str(value or "").strip()
    if not text:
        return "", "", ""
    d = datetime.date.fromisoformat(text)
    return str(d.year), str(d.month), str(d.day)


def split_basic_pension_number(value: str | None) -> tuple[str, str]:
    """基礎年金番号を (課所符号4桁, 一連番号) に分ける。"""
    d = normalize_digits(value)
    if not d:
        return "", ""
    return d[:4], d[4:]


def split_phone(value: str | None) -> tuple[str, str, str]:
    """電話番号文字列を3分割する。分割できない場合は先頭に寄せる。"""
    text = str(value or "").strip()
    if not text:
        return "", "", ""
    parts = [p for p in re.split(r"[-‐ー ]", text) if p != ""]
    if len(parts) >= 3:
        return parts[0], parts[1], "-".join(parts[2:])
    return text, "", ""


def phone_parts(source: dict, prefix: str = "") -> tuple[str, str, str]:
    """{prefix}phone_area/city/subscriber、無ければ {prefix}phone から取る。"""
    area = value_of(source, f"{prefix}phone_area")
    city = value_of(source, f"{prefix}phone_city")
    sub = value_of(source, f"{prefix}phone_subscriber")
    if area or city or sub:
        return area, city, sub
    return split_phone(value_of(source, f"{prefix}phone"))


def cfg_phone_parts(cfg: dict) -> tuple[str, str, str]:
    company = cfg.get("company") if isinstance(cfg.get("company"), dict) else {}
    area, city, sub = phone_parts(company)
    if area or city or sub:
        return area, city, sub
    applicant = cfg.get("applicant") if isinstance(cfg.get("applicant"), dict) else {}
    return split_phone(str(applicant.get("phone") or ""))


def cfg_phone_joined(cfg: dict) -> str:
    """雇用保険の事業所情報にある単一の電話番号欄向け（ハイフン区切り）。"""
    area, city, sub = cfg_phone_parts(cfg)
    return "-".join(p for p in (area, city, sub) if p)


def cfg_postal(cfg: dict) -> tuple[str, str]:
    postal = (
        cfg_value(cfg, "company", "office_postal_code", "postal_code")
        or cfg_value(cfg, "applicant", "postal_code")
    )
    return split_postal_code(postal)


def encode_rows(rows: list[list[str]]) -> bytes:
    """行のリストを Shift_JIS / CRLF のCSVバイト列にする。

    仕様の文字範囲は JIS X 0201 / JIS X 0208 第1・第2水準。
    Python の shift_jis コーデックで表現できない字形は、意味の変わらない
    JIS収録字形へ寄せてから変換する（例: 全角ハイフン U+FF0D → ―）。
    """
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    for row in rows:
        writer.writerow(["" if v is None else str(v) for v in row])
    text = buf.getvalue().replace("－", "―")
    return text.encode("shift_jis")


def serial_option(options: dict | None, *keys: str, default: str = "001") -> str:
    """通番（ＦＤ通番・媒体通番）を取り出す。3桁ゼロ詰めに寄せる。"""
    raw = value_of(options or {}, *keys)
    if not raw:
        return default
    d = normalize_digits(raw)
    return d.zfill(3)[-3:] if d else raw
