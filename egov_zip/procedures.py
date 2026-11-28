"""対応手続きレジストリ。

新しい手続きの追加は、原則としてこのレジストリへのエントリ追加と
様式XMLビルダー関数の追加だけで済むように設計している
（手順は README の「コントリビューションガイド」を参照）。

フォルダID・様式IDは、公式アプリから書き出した実物の申請データZIPで
確認できたものだけを ids_verified=True としている。未確認の手続きは
推測でIDを埋めず、None のまま「未実装」として登録する。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 共通部（様式に依らない共通XSL/check）のID
COMMON_001 = "999000000000000001"
COMMON_009 = "999000000000000009"


@dataclass(frozen=True)
class FormPart:
    """ZIP内の1フォルダ（= 1様式ぶん、または構成部・添付部）。"""

    folder: str  # フォルダ名 = 手続ID または 様式フォルダID
    role: str  # "main" | "kousei" | "form" | "attachment"
    form_name: str = ""  # kousei.xml の申請書様式名称に使う表示名
    data_id: str | None = None  # 様式データXMLのID（無ければ None）
    common_id: str = COMMON_001

    @property
    def tagmapping_filename(self) -> str:
        return f"{self.folder}tagmapping.xml"

    @property
    def data_filename(self) -> str | None:
        return f"{self.data_id}_01.xml" if self.data_id else None

    @property
    def data_xsl_filename(self) -> str | None:
        return f"{self.data_id}.xsl" if self.data_id else None

    @property
    def data_check_filename(self) -> str | None:
        return f"{self.data_id}check.xml" if self.data_id else None

    @property
    def common_xsl_filename(self) -> str:
        return f"{self.common_id}.xsl"

    @property
    def common_check_filename(self) -> str:
        return f"{self.common_id}check.xml"

    def government_files(self) -> list[str]:
        """政府側ファイル（利用者が自分の書き出しZIPから調達するもの）。"""
        files = [self.tagmapping_filename]
        if self.data_id:
            files += [self.data_xsl_filename, self.data_check_filename]  # type: ignore[list-item]
        files += [self.common_xsl_filename, self.common_check_filename]
        return files


@dataclass(frozen=True)
class Procedure:
    key: str
    name: str
    parts: tuple[FormPart, ...]
    implemented: bool = False
    ids_verified: bool = False
    notes: str = ""
    # 様式XMLビルダー名（egov_zip.forms 内の関数名）。未実装なら None。
    builder: str | None = field(default=None)

    @property
    def main_part(self) -> FormPart:
        for p in self.parts:
            if p.role == "main":
                return p
        return self.parts[0]

    @property
    def folders(self) -> list[str]:
        return [p.folder for p in self.parts]


PROCEDURES: dict[str, Procedure] = {
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格取得届（単票）
    # 現在の公式アプリ (v3.1.0) から書き出した実ZIPで構造を確認済み。
    # ------------------------------------------------------------------
    "shutoku": Procedure(
        key="shutoku",
        name="雇用保険被保険者資格取得届",
        parts=(
            FormPart(
                folder="4950008680033000",
                role="main",
                form_name="雇用保険被保険者資格取得届",
                data_id="495008680033800330",
                common_id=COMMON_001,
            ),
        ),
        implemented=True,
        ids_verified=True,
        builder="build_shutoku_xml",
        notes="単一様式。ZIPは {ランダムID}/{フォルダ}/ の二層構成。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格喪失届（離職票交付あり）
    # 社内で利用実績のある途中保存ZIPの展開フォルダからフォルダ構成を確認。
    # F01=喪失届本体 / F02=離職証明書 / T01=添付 / 末尾5000=構成部。
    # 様式XMLビルダーは未実装（生成は NotImplementedError）。
    # ------------------------------------------------------------------
    "soshitsu_ari": Procedure(
        key="soshitsu_ari",
        name="雇用保険被保険者資格喪失届（離職票交付あり）",
        parts=(
            FormPart(folder="4950008680035000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680035F01",
                role="form",
                form_name="雇用保険被保険者資格喪失届",
                data_id="495008680035800350",
                common_id=COMMON_009,
            ),
            FormPart(
                folder="4950008680035F02",
                role="form",
                form_name="離職証明書",
                data_id="495008680035800351",
                common_id=COMMON_009,
            ),
            FormPart(folder="4950008680035T01", role="attachment", common_id=COMMON_001),
        ),
        implemented=False,
        ids_verified=True,
        notes="複数様式。kousei.xml は構成部フォルダ (4950008680035000) に入る。"
        "様式XMLビルダー（F01/F02）の実装が残作業。",
    ),
    # ------------------------------------------------------------------
    # 以下はID未確認のため推測で埋めない。公式アプリで対象手続きを
    # 書き出し、setup_templates.py で取り込んだうえでIDを確定させる。
    # ------------------------------------------------------------------
    "soshitsu_nashi": Procedure(
        key="soshitsu_nashi",
        name="雇用保険被保険者資格喪失届（離職票交付なし）",
        parts=(),
        implemented=False,
        ids_verified=False,
        notes="フォルダID・様式IDが未確認。実ZIPを取り込んで確定させること。",
    ),
    "shutoku_renki": Procedure(
        key="shutoku_renki",
        name="雇用保険被保険者資格取得届（連記式）",
        parts=(),
        implemented=False,
        ids_verified=False,
        notes="連記式は複数人を1つの様式XMLに列記する形式。"
        "フォルダID・様式IDが未確認。実ZIPを取り込んで確定させること。",
    ),
    "soshitsu_renki": Procedure(
        key="soshitsu_renki",
        name="雇用保険被保険者資格喪失届（連記式）",
        parts=(),
        implemented=False,
        ids_verified=False,
        notes="フォルダID・様式IDが未確認。実ZIPを取り込んで確定させること。",
    ),
}


def get_procedure(key: str) -> Procedure:
    try:
        return PROCEDURES[key]
    except KeyError:
        known = ", ".join(sorted(PROCEDURES))
        raise KeyError(f"未知の手続きキーです: {key}（登録済み: {known}）") from None


def find_procedure_by_folder(folder: str) -> Procedure | None:
    """フォルダIDから手続きを逆引きする（setup_templates / validate 用）。"""
    for proc in PROCEDURES.values():
        if folder in proc.folders:
            return proc
    return None
