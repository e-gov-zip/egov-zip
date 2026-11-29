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
    form_version: str = "1"  # 様式バージョン（様式XMLの表記そのまま）
    common_id: str = COMMON_001
    has_schema: bool = False  # 年金系: {data_id}schema.xsd を同梱する
    # このフォルダの様式XMLビルダー（"forms_x.build_..." 形式のドットパス、
    # または forms モジュール内の関数名）。単一様式は Procedure.builder でも可。
    builder: str | None = None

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
    def schema_filename(self) -> str | None:
        return f"{self.data_id}schema.xsd" if self.data_id and self.has_schema else None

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
            if self.has_schema:
                files.append(self.schema_filename)  # type: ignore[arg-type]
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
    # 様式XMLビルダー名（単一様式用。複数様式は FormPart.builder を使う）。
    builder: str | None = field(default=None)
    # kousei.xml の手続名称に入る公式の長い名称（「／電子申請」まで）。
    # 未設定なら name を使う。
    display_name: str = ""
    # True の手続き（連記式・CSV方式）は複数人のデータを1つのZIPにまとめる。
    # ビルダーは従業員 dict でなく list[dict] を受け取る。
    multi_person: bool = False
    # 追加ファイル生成フック（"forms_x.build_extras" 形式）。
    # (employees, cfg) -> list[(フォルダ名, ファイル名, bytes)] を返す。
    extra_builder: str | None = None
    # 個人別CSV生成フック（"csv_x.build_..._file" 形式）。
    # (employees, cfg, filing_date, options) -> (ファイル名, bytes) を返す。
    # CSVは仕様上ZIPには入れず、ZIPと並べて出力する（電子添付書類）。
    csv_builder: str | None = None

    @property
    def main_part(self) -> FormPart:
        for p in self.parts:
            if p.role == "main":
                return p
        return self.parts[0]

    @property
    def kousei_part(self) -> FormPart:
        """kousei.xml（本体）を置くフォルダ。"""
        for p in self.parts:
            if p.role in ("main", "kousei"):
                return p
        return self.parts[0]

    @property
    def folders(self) -> list[str]:
        return [p.folder for p in self.parts]

    @property
    def procedure_name_for_kousei(self) -> str:
        return self.display_name or self.name


PROCEDURES: dict[str, Procedure] = {
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格取得届（単票）
    # 現在の公式アプリ (v3.1.0) から書き出した実ZIPで構造を確認済み。
    # ------------------------------------------------------------------
    "shutoku": Procedure(
        key="shutoku",
        name="雇用保険被保険者資格取得届",
        display_name="雇用保険被保険者資格取得届（令和４年６月以降手続き）／電子申請",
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
    # 実ZIP (2026-11-28 収集) でフォルダ構成を確認済み。
    # F01=喪失届本体 / F02=離職証明書 / T01=添付 / 末尾5000=構成部。
    # ------------------------------------------------------------------
    "soshitsu_ari": Procedure(
        key="soshitsu_ari",
        name="雇用保険被保険者資格喪失届（離職票交付あり）",
        display_name="雇用保険被保険者資格喪失届（離職票交付あり）（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(folder="4950008680035000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680035F01",
                role="form",
                form_name="雇用保険被保険者資格喪失届",
                data_id="495008680035800350",
                common_id=COMMON_009,
                builder="forms_soshitsu.build_soshitsu_f01_xml",
            ),
            FormPart(
                folder="4950008680035F02",
                role="form",
                form_name="離職証明書",
                data_id="495008680035800351",
                common_id=COMMON_009,
                builder="forms_soshitsu.build_soshitsu_f02_xml",
            ),
            FormPart(folder="4950008680035T01", role="attachment", common_id=COMMON_001),
        ),
        implemented=True,
        ids_verified=True,
        notes="複数様式。kousei.xml は構成部フォルダ (4950008680035000) に入る。"
        "各様式フォルダには kousei<タイムスタンプ>.xml が入る。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険 事業所の各種変更届（単一様式）
    # ------------------------------------------------------------------
    "henko": Procedure(
        key="henko",
        name="雇用保険事業主事業所各種変更届",
        display_name="雇用保険の事業所の各種変更届出（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950008680030000",
                role="main",
                form_name="雇用保険事業主事業所各種変更届",
                data_id="495008680030800300",
                common_id=COMMON_001,
                builder="forms_henko.build_henko_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        notes="単一様式・フォルダ構成。変更内容は従業員データでなく設定/入力値で与える。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格取得届（連記式）= CSV形式届書総括票（送信側）
    # 個人別様式フォルダは無く、総括票F01＋添付T01/T02の構成。
    # ------------------------------------------------------------------
    "shutoku_renki": Procedure(
        key="shutoku_renki",
        name="雇用保険被保険者資格取得届（連記式）",
        display_name="雇用保険被保険者資格取得届（連記式）（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(folder="4950008680070000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680070F01",
                role="form",
                form_name="雇用保険CSV形式届書総括票（送信側）",
                data_id="495008680070800700",
                common_id=COMMON_009,
                builder="forms_renki.build_shutoku_renki_xml",
            ),
            FormPart(folder="4950008680070T01", role="attachment", common_id=COMMON_001),
            FormPart(folder="4950008680070T02", role="attachment", common_id=COMMON_001),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_renki.build_shutoku_renki_csv_file",
        notes="連記式の実体はCSV形式届書総括票。総括票＋個人別CSV"
        "（10101-shutoku.csv、仕様書第14.00版 §4.1）を生成する。"
        "CSVはZIPに入れず並べて出力し、アプリで必須添付「磁気媒体届書」"
        "として添付する。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格喪失届（連記式）（離職票交付あり）
    # 取得連記式と同型。離職証明書の別フォルダは無く離職票情報はCSV側。
    # ------------------------------------------------------------------
    "soshitsu_renki": Procedure(
        key="soshitsu_renki",
        name="雇用保険被保険者資格喪失届（連記式）",
        display_name="雇用保険被保険者資格喪失届（連記式）（離職票交付あり）（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(folder="4950008680072000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680072F01",
                role="form",
                form_name="雇用保険CSV形式届書総括票（送信側）",
                data_id="495008680072800720",
                common_id=COMMON_009,
                builder="forms_renki.build_soshitsu_renki_xml",
            ),
            FormPart(folder="4950008680072T01", role="attachment", common_id=COMMON_001),
            FormPart(folder="4950008680072T02", role="attachment", common_id=COMMON_001),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_renki.build_soshitsu_renki_csv_file",
        notes="取得連記式と同型（総括票F01＋T01/T02）。総括票は離職票"
        "交付あり版。個人別CSVは csv_options.csv_variant（または全員の"
        "separation_ticket）で交付あり（10191-rishoku.csv）／交付なし"
        "（10191-soshitsu.csv）を切り替える。交付なしの連記式総括票は"
        "未収集のため、総括票XMLは交付あり版のままである点に注意。",
    ),
    # ------------------------------------------------------------------
    # 健康保険・厚生年金保険 被保険者資格取得届（単記用）
    # 日本年金機構の手続き。ZIPには schema.xsd が含まれる。
    # ------------------------------------------------------------------
    "kenpo_shutoku": Procedure(
        key="kenpo_shutoku",
        name="健康保険・厚生年金保険被保険者資格取得届（単記用）",
        display_name="健康保険・厚生年金保険被保険者資格取得届（単記用）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521044000",
                role="main",
                form_name="健康保険・厚生年金保険被保険者資格取得届",
                data_id="495013521044030857",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_kenpo.build_kenpo_shutoku_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        notes="単一フォルダ構成（様式＋kousei.xml が同一フォルダ）。2026年10月以降手続き。",
    ),
    # ------------------------------------------------------------------
    # 健康保険・厚生年金保険 被保険者資格喪失届（単記用）
    # ------------------------------------------------------------------
    "kenpo_sousitsu": Procedure(
        key="kenpo_sousitsu",
        name="健康保険・厚生年金保険被保険者資格喪失届（単記用）",
        display_name="健康保険・厚生年金保険被保険者資格喪失届（単記用）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521047000",
                role="main",
                form_name="健康保険・厚生年金保険被保険者資格喪失届",
                data_id="495013521047030859",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_kenpo.build_kenpo_sousitsu_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        notes="単一フォルダ構成。2026年10月以降手続き。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険 高年齢雇用継続給付（高年齢雇用継続基本給付金）の申請
    # 構成部＋F01＋T01 の3フォルダ。
    # ------------------------------------------------------------------
    "korei_keizoku": Procedure(
        key="korei_keizoku",
        name="雇用保険高年齢雇用継続給付（基本給付金）申請",
        display_name="雇用保険高年齢雇用継続給付（高年齢雇用継続基本給付金）の申請（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(folder="4950008680046000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680046F01",
                role="form",
                form_name="高年齢雇用継続給付支給申請書",
                data_id="495008680046800460",
                common_id=COMMON_009,
                builder="forms_kyufu.build_korei_xml",
            ),
            FormPart(folder="4950008680046T01", role="attachment", common_id=COMMON_001),
        ),
        implemented=True,
        ids_verified=True,
        notes="構成部＋F01＋T01。form_name は実物ZIPの申請書様式名称で確認済み。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険 育児休業等給付（育児休業給付金・出生後休業支援給付金）申請
    # ------------------------------------------------------------------
    "shozoku_sentaku": Procedure(
        key="shozoku_sentaku",
        name="健康保険・厚生年金保険被保険者所属選択・二以上事業所勤務届",
        display_name="健康保険・厚生年金保険被保険者所属選択・二以上事業所勤務届／電子申請",
        parts=(
            FormPart(
                folder="4950013505555000",
                role="main",
                form_name="健康保険・厚生年金保険被保険者所属選択・二以上事業所勤務届",
                data_id="495013505555005230",
                form_version="6",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_shozoku.build_shozoku_sentaku_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        notes=(
            "2026-11-29 公式アプリから空様式ZIPを収集しIDを確認。"
            "単記用とは別系統の様式（タグに P1_ なし・元号は数字コード"
            "ではなく元号名・様式バージョン6）。"
            "事業所ブロックは 1=選択事業所、2・3=非選択事業所。"
        ),
    ),
    "ikuji_kyugyo": Procedure(
        key="ikuji_kyugyo",
        name="雇用保険育児休業等給付（育児休業給付金・出生後休業支援給付金）申請",
        display_name="雇用保険育児休業等給付（育児休業給付金・出生後休業支援給付金）の申請（令和７年４月以降手続き）／電子申請",
        parts=(
            FormPart(folder="4950008680231000", role="kousei", common_id=COMMON_001),
            FormPart(
                folder="4950008680231F01",
                role="form",
                form_name="育児休業給付金／出生後休業支援給付金支給申請書",
                data_id="495008680231802310",
                common_id=COMMON_009,
                builder="forms_kyufu.build_ikuji_xml",
            ),
            FormPart(folder="4950008680231T01", role="attachment", common_id=COMMON_001),
        ),
        implemented=True,
        ids_verified=True,
        notes="構成部＋F01＋T01。form_name は実物ZIPの申請書様式名称で確認済み。",
    ),
    # ------------------------------------------------------------------
    # 報酬月額算定基礎届（CSV添付方式）— 様式は総括票的なシェル＋CSV添付
    # ------------------------------------------------------------------
    "santei": Procedure(
        key="santei",
        name="報酬月額算定基礎届（CSV添付方式）",
        display_name="健康保険・厚生年金保険被保険者報酬月額算定基礎届／７０歳以上被用者算定基礎届（ＣＳＶファイル添付方式）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521051000",
                role="main",
                form_name="報酬月額算定基礎届",
                data_id="495013521051030860",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_nenkin_csv.build_santei_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_nenkin.build_santei_csv_file",
        notes="CSV添付方式。様式XMLは事業所情報＋届書数のシェルで、個人別データはCSV側"
        "（SHFD0006.CSV、様式コード2225700、仕様書第17.0版 第4章）。",
    ),
    # ------------------------------------------------------------------
    # 報酬月額変更届（CSV添付方式）
    # ------------------------------------------------------------------
    "gekkan_henko": Procedure(
        key="gekkan_henko",
        name="報酬月額変更届（CSV添付方式）",
        display_name="健康保険・厚生年金保険被保険者報酬月額変更届／７０歳以上被用者月額変更届（ＣＳＶファイル添付方式）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521052000",
                role="main",
                form_name="報酬月額変更届",
                data_id="495013521052030860",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_nenkin_csv.build_gekkan_henko_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_nenkin.build_gekkan_csv_file",
        notes="CSV添付方式。算定基礎届と共通テンプレート。"
        "個人別CSVは SHFD0006.CSV（様式コード2221700）。",
    ),
    # ------------------------------------------------------------------
    # 賞与支払届（CSV添付方式）
    # ------------------------------------------------------------------
    "shoyo": Procedure(
        key="shoyo",
        name="賞与支払届（CSV添付方式）",
        display_name="健康保険・厚生年金保険被保険者賞与支払届／７０歳以上被用者賞与支払届（ＣＳＶファイル添付方式）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521053000",
                role="main",
                form_name="賞与支払届",
                data_id="495013521053030860",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_nenkin_csv.build_shoyo_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_nenkin.build_shoyo_csv_file",
        notes="CSV添付方式。算定基礎届と共通テンプレート。"
        "個人別CSVは SHFD0006.CSV（様式コード2265700）。",
    ),
    # ------------------------------------------------------------------
    # 被扶養者（異動）届／国民年金第3号被保険者関係届（CSV添付方式）
    # ------------------------------------------------------------------
    "hifuyosha": Procedure(
        key="hifuyosha",
        name="被扶養者（異動）届・第3号関係届（CSV添付方式）",
        display_name="健康保険・厚生年金保険被扶養者（異動）届／国民年金第３号被保険者関係届（ＣＳＶファイル添付方式）（２０２６年１０月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950013521054000",
                role="main",
                form_name="被扶養者（異動）届",
                data_id="495013521054030860",
                common_id=COMMON_001,
                has_schema=True,
                builder="forms_nenkin_csv.build_hifuyosha_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        multi_person=True,
        csv_builder="csv_nenkin.build_hifuyosha_csv_file",
        notes="CSV添付方式。算定基礎届と共通テンプレート。"
        "個人別CSVは SHFD0006.CSV（様式コード2202700）。",
    ),
    # ------------------------------------------------------------------
    # 雇用保険被保険者資格喪失届（離職票交付なし）（単票）
    # 実ZIP (2026-11-29 収集) で単一フォルダ構成を確認済み。
    # ------------------------------------------------------------------
    "soshitsu_nashi": Procedure(
        key="soshitsu_nashi",
        name="雇用保険被保険者資格喪失届（離職票交付なし）",
        display_name="雇用保険被保険者資格喪失届（離職票交付なし）（令和４年６月以降手続き）／電子申請",
        parts=(
            FormPart(
                folder="4950008680034000",
                role="main",
                form_name="雇用保険被保険者資格喪失届",
                data_id="495008680034800340",
                common_id=COMMON_001,
                builder="forms_soshitsu.build_soshitsu_nashi_xml",
            ),
        ),
        implemented=True,
        ids_verified=True,
        notes="単一様式・フォルダ構成（実ZIP 2026-11-29 収集で確認）。"
        "様式は離職票交付ありの F01 と同一構造で、様式ID・ルート要素・"
        "離職票交付希望のデフォルト（2）が異なる。F02/T01 フォルダは無い。",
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
