# egov-zip

e-Gov 電子申請の公式アプリが読み込める **「申請データ」ZIP** を、
CSV/JSON のデータからローカルで生成するオープンソースツールです。

雇用保険の資格取得届などを、アプリ画面で1件ずつ手入力する代わりに、
AIエージェントやスクリプトからまとめて下書きZIPとして作り、
公式アプリの「作成済みの申請書を読込」で取り込んで確認・提出できます。

> 本ツールは e-Gov の公式APIには接続しません。公式アプリ自身が持つ
> 「申請データを保存／作成済みの申請書を読込」というローカルファイルの
> 受け渡し機能だけを使います。最終提出は必ず公式アプリ上で
> 利用者自身が行ってください。

## 仕組み（申請データの保存／読込）

公式アプリ（e-Gov 電子申請アプリケーション）には、入力途中の申請書を
ファイルとして受け渡す仕組みがあります。

- **一時保存して中断**: サーバー側の下書きとして保存され、
  マイページの「一時保存している申請案件」から再開できます。
- **申請データを保存**: 入力内容をZIPファイルとしてローカルへ
  書き出します（フッターの「入力したデータを次の人に渡す場合」）。
- **作成済みの申請書を読込**: マイページから申請データZIPを読み込むと、
  入力済みの申請書として開けます。

申請データZIPの中身は、おおむね次の構成です（現行アプリ v3.1.0 で確認）。

```
{ランダムID}/                          ← 書き出しごとに変わるID（ディレクトリエントリあり）
  {手続フォルダ}/
    {フォルダ}tagmapping.xml           ← 政府側ファイル（項目対応表）
    {様式データID}.xsl                 ← 政府側ファイル（表示用）
    {様式データID}check.xml            ← 政府側ファイル（入力チェック定義）
    {様式データID}_01.xml              ← 様式データ（本ツールが生成）
    {共通部ID}.xsl / {共通部ID}check.xml ← 政府側ファイル（共通部）
    kousei.xml                         ← 構成情報（本ツールが設定から生成）
```

本ツールが生成するのは様式データXMLと kousei.xml だけです。
政府側ファイルは本リポジトリに**同梱しません**（後述のライセンス注記）。
利用者が自分の書き出しZIPから取り込んで使います。

## 対応手続き

| キー | 手続き | 状態 |
|---|---|---|
| `shutoku` | 雇用保険被保険者資格取得届 | 生成対応（実ZIPで構造確認済み） |
| `soshitsu_ari` | 雇用保険被保険者資格喪失届（離職票交付あり） | レイアウト登録のみ・生成未実装 |
| `soshitsu_nashi` | 雇用保険被保険者資格喪失届（離職票交付なし） | ID未確認・未実装 |
| `shutoku_renki` | 雇用保険被保険者資格取得届（連記式） | ID未確認・未実装 |
| `soshitsu_renki` | 雇用保険被保険者資格喪失届（連記式） | ID未確認・未実装 |

未実装の手続きは、生成しようとすると理由つきのエラーになります。
追加の進め方は「コントリビューションガイド」を参照してください。

## セットアップ

前提: Python 3.11 以上。依存ライブラリはありません（標準ライブラリのみ）。

### 1. 公式アプリで空の申請データZIPを書き出す

1. 公式アプリで対象手続きの申請書入力を（空のまま）開く
2. フッターの「申請データを保存」から、保存先「PC等ローカル」で
   ZIPを書き出す

### 2. 政府側ファイルを取り込む

```bash
python setup_templates.py 自分の書き出し.zip
# → templates/<手続きキー>/<フォルダ>/ へ *.xsl / *check.xml / *tagmapping.xml だけを展開
#   kousei.xml と様式データXMLは取り込みません
```

`templates/` の中身は `.gitignore` で除外されます。

### 3. 設定ファイルを用意する

```bash
cp config.example.yaml config.yaml   # 自社の情報に書き換える（全てダミー値が初期値）
cp employees.example.csv employees.csv  # 従業員データを用意する
```

### 4. 生成して、公式アプリで読み込む

```bash
python -m egov_zip list
python -m egov_zip generate --procedure shutoku \
  --employees employees.csv --config config.yaml --out output/
python -m egov_zip validate output/生成されたファイル.zip
```

生成したZIPは、公式アプリのマイページ
「作成済みの申請書を読込」から読み込んでください。
内容を確認し、問題なければそのまま提出できます（提出は利用者の操作です）。

### 添付書類（賃金台帳・退職願など）の同梱

`--attach ファイル --attach-name 書類名` をペアで繰り返し指定すると、
添付書類を申請データZIPに同梱でき、読み込み時に公式アプリの
添付書類欄へ復元されます（MCP の `generate_zip` では `attachments`
パラメータ）。

```bash
python -m egov_zip generate --procedure soshitsu_ari \
  --employees employees.csv --config config.yaml --out output/ \
  --attach 賃金台帳.pdf --attach-name 賃金台帳 \
  --attach 退職願.pdf --attach-name 退職願
```

同梱形式（実機検証済み）: 添付ファイル本体は本体 kousei.xml と
同じフォルダに置き、本体 kousei.xml の構成情報内（提出先情報の直後）に
添付書類属性情報ブロックを置きます。対応拡張子は
pdf / doc / docx / jpg / jtd / xls / xlsx です。

### サンプルデータで検証する場合の注意（法人番号）

公式アプリは法人番号を、チェックデジットの計算だけでなく
**実在する番号かどうかまで検証**しているようです（2026-11-28 の
往復テストで、チェックデジットの合う作成番号でも
「有効な法人番号を入力してください」と拒否されることを確認）。

そのため、`config.example.yaml` のダミー法人番号のままでは
アプリの「内容を確認」を通過できません。サンプルデータでの検証は
**読み込みとフォーム反映の確認までが上限**で、これは仕様どおりの
挙動です。実際に使うときは、自社の実在する法人番号を
`config.yaml` に設定してください。

## プライバシーモード

個人情報をクラウドAIに渡したくない場合は、従業員データを
「AI共有用マスクファイル（従業員ID＋非個人属性）」と
「ローカル専用ボールト（ID→個人情報）」に分割し、実値の差し込みを
生成時にローカルでだけ行う運用ができます。

```bash
python -m egov_zip privacy split --input employees.csv \
  --masked-out employees_masked.csv --vault-out employees_vault.csv
python -m egov_zip generate --procedure shutoku \
  --employees employees_masked.csv --vault employees_vault.csv \
  --config config.yaml --out output/
```

詳細は [docs/privacy.md](docs/privacy.md) を参照してください。

## MCPサーバー（AIエージェント向け）

`egov_zip_mcp.py` は依存ライブラリなしの stdio MCPサーバーです。
AIエージェント（Claude、ローカルLLM等）からツールとして呼べます。

```bash
python egov_zip_mcp.py   # stdio で待ち受け
```

| ツール | 内容 |
|---|---|
| `list_procedures` | 対応手続きの一覧（実装状況つき） |
| `generate_zip` | 従業員JSON（1件）＋設定ファイルから申請データZIPを生成 |
| `validate_zip` | 申請データZIPの構造・必須ファイル・kousei.xml を検証 |
| `mask_employees` | プライバシーモード: マスク済みとボールトへ分割 |
| `merge_employees` | プライバシーモード: ローカルでのマージ |

AIエージェント向けの手順書は [SKILL.md](SKILL.md) にあります。

## コントリビューションガイド（手続きの追加方法）

新しい手続きへの対応は、原則として「データ＋テンプレート」の追加で
済むように設計しています。大まかな手順:

1. **実ZIPを確保する**: 公式アプリで対象手続きを空のまま開き、
   「申請データを保存」で書き出す。
2. **IDを確定する**: ZIP内のフォルダ名（手続ID）と様式データXMLの
   ファイル名（様式データID）を確認する。推測でIDを埋めないこと。
3. **政府側ファイルを取り込む**: `python setup_templates.py 書き出し.zip
   --procedure <新しいキー>`（レジストリ登録後に判定できるようになります）。
4. **レジストリへ登録する**: `egov_zip/procedures.py` に `Procedure` /
   `FormPart` を追加する（フォルダ構成・様式名・共通部ID）。
5. **様式XMLビルダーを書く**: 空の様式データXML（`*_01.xml`、構造
   デフォルトのみで個人情報は入っていない）の構造を雛形に、
   `egov_zip/forms.py` へビルダー関数を追加し、レジストリの
   `builder` に関数名を設定、`implemented=True` にする。
6. **テストを書く**: ダミーデータと偽の政府側ファイルで生成→検証が
   通るテストを `tests/` に追加する。実データは絶対に入れないこと。
7. **セーフティチェックを通す**: `python scripts/safety_check.py` が
   OK であることを確認してからPRを送ってください。

複数様式の手続き（喪失届・離職票交付あり等）は kousei.xml の
申請書属性情報の持ち方が単一様式と異なるため、kousei生成の拡張が
別途必要です（`egov_zip/kousei.py` の TODO を参照）。

## 既知のTODO

- check.xml の XPath 定義に基づく様式データの全項目検証
  （現在は構造・必須ファイル・kousei必須タグ・様式IDの照合まで）
- 連記式・年金CSV方式の個人別CSV生成モジュール
  （仕様書は入手済み。総括票・シェルのみ実装済み）
- 初めて使う人向けの利用マニュアルは GitHub Wiki で組む
  （公開時の最終工程。下書きは docs/wiki/ に Markdown で用意し、
  公開時に wiki リポジトリへ移す）

## ライセンス注記

- 本ツールのコードは MIT ライセンスです（[LICENSE](LICENSE)）。
- **政府側ファイル（`*.xsl` / `*check.xml` / `*tagmapping.xml`）は
  本リポジトリに含まれません。** これらは e-Gov 公式アプリが
  書き出すファイルであり、再配布の根拠が明確でないためです。
  各利用者が、自分の公式アプリから書き出した申請データZIPを
  `setup_templates.py` で取り込んで使用してください。
- 本ツールはデジタル庁／e-Gov の公式ツールではありません。
  生成したZIPの内容は、公式アプリで読み込んだ際に必ず目視で
  確認してから提出してください。
