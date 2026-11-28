"""申請データZIPのライタ。

現在の公式アプリが書き出す形式に合わせる:
- 先頭にランダムIDのルートフォルダを置く二層構成
- ディレクトリエントリを明示的に含める
- ZIP_DEFLATED
- 全エントリに UTF-8 フラグ (bit 11) を立てる

Python 標準の zipfile は ASCII 名のエントリに UTF-8 フラグを立てず、
書き込み時に flag_bits をリセットするため、書き上げた後にローカル
ヘッダとセントラルディレクトリのフラグを直接パッチして揃える。
"""

from __future__ import annotations

import io
import secrets
import string
import struct
import time
import zipfile

_RANDOM_ALPHABET = string.ascii_letters + string.digits + "_"
UTF8_FLAG = 0x800


def make_random_id(length: int = 20) -> str:
    """申請データZIPのルートフォルダ名（ランダムID）を生成する。"""
    return "".join(secrets.choice(_RANDOM_ALPHABET) for _ in range(length))


def _patch_utf8_flags(data: bytes) -> bytes:
    """全エントリの general purpose bit flag に UTF-8 ビットを立てる。"""
    buf = bytearray(data)
    # ローカルファイルヘッダ: PK\x03\x04, フラグはオフセット +6 (2bytes LE)
    pos = 0
    while True:
        pos = buf.find(b"PK\x03\x04", pos)
        if pos < 0:
            break
        flags = struct.unpack_from("<H", buf, pos + 6)[0]
        struct.pack_into("<H", buf, pos + 6, flags | UTF8_FLAG)
        pos += 4
    # セントラルディレクトリ: PK\x01\x02, フラグはオフセット +8
    pos = 0
    while True:
        pos = buf.find(b"PK\x01\x02", pos)
        if pos < 0:
            break
        flags = struct.unpack_from("<H", buf, pos + 8)[0]
        struct.pack_into("<H", buf, pos + 8, flags | UTF8_FLAG)
        pos += 4
    return bytes(buf)


def build_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    """(アーカイブ名, 内容) のリストからZIPバイト列を作る。

    名前が '/' で終わるエントリはディレクトリとして書く。
    順序は与えられたとおりに保持する。
    """
    now = time.localtime()[:6]
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=now)
            info.compress_type = zipfile.ZIP_DEFLATED
            if name.endswith("/"):
                info.external_attr = (0o40775 << 16) | 0x10
                zf.writestr(info, b"")
            else:
                info.external_attr = 0o600 << 16
                zf.writestr(info, data)
    return _patch_utf8_flags(raw.getvalue())


def write_zip(entries: list[tuple[str, bytes]], out_path: str) -> str:
    with open(out_path, "wb") as f:
        f.write(build_zip_bytes(entries))
    return out_path
