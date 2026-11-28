"""和暦（元号）変換ユーティリティ。

ISO 日付 (YYYY-MM-DD) を e-Gov 様式XMLで使う「年号・年・月・日」に変換する。
"""

from __future__ import annotations

import datetime

# (開始日, 元号名, 開始年) 開始日の属する Gregorian 年が元号1年
_ERAS: list[tuple[datetime.date, str, int]] = [
    (datetime.date(2019, 5, 1), "令和", 2019),
    (datetime.date(1989, 1, 8), "平成", 1989),
    (datetime.date(1926, 12, 25), "昭和", 1926),
    (datetime.date(1912, 7, 30), "大正", 1912),
    (datetime.date(1868, 1, 25), "明治", 1868),
]


def to_wareki(value: str | datetime.date) -> tuple[str, str, str, str]:
    """日付を (年号, 年, 月, 日) の文字列タプルに変換する。

    >>> to_wareki("2026-04-01")
    ('令和', '8', '4', '1')
    >>> to_wareki("1990-05-10")
    ('平成', '2', '5', '10')
    """
    if isinstance(value, str):
        d = datetime.date.fromisoformat(value.strip())
    else:
        d = value
    for start, name, start_year in _ERAS:
        if d >= start:
            return (name, str(d.year - start_year + 1), str(d.month), str(d.day))
    raise ValueError(f"対応する元号がありません: {d.isoformat()}")
