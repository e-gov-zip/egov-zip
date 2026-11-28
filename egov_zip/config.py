"""設定ファイル (YAML サブセット) の読み込み。

依存ライブラリなしで動かすため、このプロジェクトの設定ファイルで使う
範囲の YAML（インデントによるネストした key: value、文字列スカラー、
コメント）だけを解釈する小さなパーサを同梱する。PyYAML がインストール
されている環境ではそちらを優先する。
"""

from __future__ import annotations

import os
from typing import Any


def _strip_comment(line: str) -> str:
    in_s = in_d = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d:
            if i == 0 or line[i - 1] in " \t":
                return line[:i]
    return line


def _scalar(token: str) -> str:
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        body = token[1:-1]
        if token[0] == '"':
            body = body.replace('\\"', '"').replace("\\\\", "\\")
        else:
            body = body.replace("''", "'")
        return body
    if token in ("null", "~"):
        return ""
    return token


def parse_simple_yaml(text: str) -> dict[str, Any]:
    """インデントベースのネストしたマッピングだけを解釈する。"""
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw in text.splitlines():
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if ":" not in stripped:
            raise ValueError(f"解釈できない行です: {raw!r}")
        key, _, rest = stripped.partition(":")
        key = key.strip()
        rest = rest.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if rest == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _scalar(rest)
    return root


def load_config(path: str | os.PathLike) -> dict[str, Any]:
    """設定ファイル (YAML) を読み込んで dict で返す。"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return data or {}
    except ImportError:
        return parse_simple_yaml(text)


def dig(cfg: dict[str, Any], *keys: str, default: str = "") -> str:
    """ネストした dict から文字列値を安全に取り出す。"""
    cur: Any = cfg
    for k in keys:
        if not isinstance(cur, dict) or k not in cur or cur[k] is None:
            return default
        cur = cur[k]
    if isinstance(cur, dict):
        return default
    return str(cur)
