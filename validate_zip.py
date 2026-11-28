#!/usr/bin/env python3
"""申請データZIPの検証（単体スクリプト版）。

    python validate_zip.py 対象.zip
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from egov_zip.validate import validate_zip  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("使い方: python validate_zip.py 対象.zip", file=sys.stderr)
        return 2
    rep = validate_zip(argv[0])
    print(rep)
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
