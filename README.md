# BOOTH → KonoAsset Toolkit

AssetConnectを経由せず、BOOTH購入履歴のスキャン結果と既存ローカルフォルダを照合して、KonoAssetのデータ移行インポート用フォルダを作成するツールです。

## KonoAssetとの関係

- KonoAsset本体は [siloneco/KonoAsset](https://github.com/siloneco/KonoAsset) で公開されている、silonecoさんとcontributorsによる別プロジェクトです。
- このリポジトリは、KonoAssetのデータ移行機能向けフォルダを作成するための非公式補助ツールです。
- このリポジトリにはKonoAsset本体のソースコードやバイナリは含まれません。KonoAsset本体は別途、公式リポジトリまたはそのReleasesから入手してください。
- `KonoAsset` という名称は、対応先と互換用途を説明する目的でのみ使用しています。

## 構成

```text
chrome_booth_scanner/   BOOTHライブラリ・注文詳細・商品ページをスキャンして booth-scan.json を出力するChrome拡張
local_importer/         booth-scan.json とローカルフォルダから KonoAsset import folder を作るGUIツール
```

## 事前準備

- Chromeの拡張機能ページでデベロッパーモードをONにし、`chrome_booth_scanner/` を「パッケージ化されていない拡張機能を読み込む」で追加します。
- ローカルGUIツールは `python local_importer/main.py` で起動できます。Windows向けのexeが必要な場合は後述の `build_windows.bat` を使います。
- KonoAsset本体は別途 [siloneco/KonoAsset](https://github.com/siloneco/KonoAsset) から入手してください。

## 使い方

### 1. BOOTHページを開いてスキャンする

BOOTHのライブラリ、注文詳細、商品ページを開くと、右下に `BOOTH scan` ボタンが出ます。ライブラリページでは自動スクロールしながら一覧を回収し、注文詳細や商品ページではそのページに見えているダウンロード情報を回収します。

必要に応じて複数ページを回りながらスキャンして、保存済み履歴を増やしていきます。

![BOOTHライブラリ上のスキャンボタン](images/booth_scan.png)

### 2. 拡張ポップアップから `booth-scan.json` を出力する

Chrome拡張のポップアップでは、次の操作ができます。

- `現在ページをスキャン`: 開いているBOOTHページだけを取り込む
- `ライブラリをスクロールスキャン`: ライブラリを自動スクロールしてまとめて取り込む
- `booth-scan.json 出力`: 保存済みの履歴をJSONとして保存する
- `履歴削除`: 保存済み履歴を消す

保存済み件数が十分たまったら、`booth-scan.json 出力` を押してJSONを保存します。

![BOOTH Scannerポップアップ](images/booth_scan_export.png)

### 3. `booth-scan.json` とローカルアセット置き場を読み込む

`local_importer` のGUIで、Chrome拡張から出力した `booth-scan.json` と、展開済みアセットをまとめて置いている親フォルダを指定し、`読み込み & 自動照合` を押します。

左側の一覧には、BOOTH商品ごとの採用状態、スコア、候補フォルダ数、採用中のローカルフォルダが出ます。右側には現在選択中商品の候補一覧と、手動で追加したフォルダが出ます。

![KonoAsset Bulk Importer](images/local_importer.png)

### 4. 自動照合結果を確認して必要なら補正する

照合結果はそのまま使ってもよいですが、必要なら次の操作で補正できます。

- 一覧をダブルクリックして採用/非採用を切り替える
- `高スコアのみ採用` や `すべて非採用` で一括調整する
- 右側の候補一覧から `候補を追加` する
- 不要な候補は `候補から外す`
- 候補に出ていないフォルダは `実フォルダを追加` で直接指定する
- 1商品に複数フォルダを追加する
- 上部の一括カテゴリ、一括タグ、一括タイプを必要に応じて変更する

### 5. KonoAssetインポート用フォルダを作成する

出力先フォルダを指定し、必要なら `サムネイル取得` や `zipも作る` をONにして `KonoAssetフォルダ作成` を押します。
（zipで作るは重いので、無し推奨です）

### 6. KonoAssetの `データの移行` から読み込む

[KonoAsset](https://github.com/siloneco/KonoAsset) 側で `データの移行` を開き、手順5で作った内容に応じて次を選びます。

- フォルダをそのまま作成した場合: `フォルダからインポート`
- `zipも作る` をONにしてzipを作成した場合: `ZIPファイルからインポート`

読み込み前にバックアップ推奨の表示が出るので、必要なら先にバックアップを取ってから実行してください。

読み込み完了後、KonoAssetインポート用フォルダは削除してかまいません。

![KonoAssetのデータ移行画面](images/KonoAsset_inport.png)

## 複数ダウンロードファイル商品の扱い

1つのBOOTH商品に複数のダウンロードファイルがあり、複数のローカルフォルダに展開済みの場合は、KonoAsset上では **1商品 = 1アセットレコード** として扱います。

その1アセットの `data/<uuid>/` 内に複数フォルダをまとめてコピーします。

```text
BOOTH item 123
  Chiffon.zip
  Lime.zip

KonoAsset package
  data/<uuid>/
    Chiffon/
    Lime/
  metadata/avatarWearables.json に1レコード
```

同じBOOTH URL・商品名・サムネイル・タグで1つにまとまるため、KonoAsset上で重複商品になりにくいです。

## デフォルトタグ・タイプ

デフォルトはVRChat用途向けに以下です。

```text
assetType: AvatarWearable
category: BOOTH一括移行
tags: アバター関連アセット, BOOTH
```

必要ならGUI上部の一括設定で変更できます。

## サムネイル取得

GUIの `サムネイル取得` がONの場合、ローカルアプリ側でBOOTH商品ページまたはBOOTH JSONからメイン画像URLを取得し、`images/` に保存します。

Chrome拡張側で画像URLを取得できている場合は、それも利用します。

## Windows exeビルド

このリポジトリをWindows上で展開し、以下を実行します。

```bat
local_importer\build_windows.bat
```

生成物は `local_importer\portable\KonoAssetBulkImporter.exe` です。インストール不要のポータブル版として使えます。

## GitHub ActionsでWindowsポータブル版をドラフト公開

`.github/workflows/build-windows-portable-draft-release.yml` を使うと、GitHub Actions上で `local_importer\build_windows.bat` を実行し、その結果をドラフトリリースとして公開できます。

- 手動実行: GitHub の `Actions` から `Build Windows Portable Draft Release` を選んで `Run workflow`
- `tag_name`: `v0.3.1` のようなリリースタグ
- `release_name`: 空欄なら `KonoAssetBulkImporter <tag>` を自動使用
- `target_commitish`: 空欄なら実行時点のコミットを対象にする
- `prerelease`: 必要な場合だけON

ワークフローは次を自動で行います。

- `windows-latest` 上で `local_importer\build_windows.bat` を実行
- `KonoAssetBulkImporter-<tag>-windows-portable.zip` を作成
- `.sha256` を同時生成
- GitHub のドラフトリリースを新規作成、または同じタグのドラフトを更新
- リリース文に README 内の `## vX.Y.Z ...` セクションを見つけて先頭に差し込み、その後ろに GitHub の自動生成リリースノートを付与

また、`v*` タグを push した場合も同じワークフローが自動実行されます。

## テスト

```bash
cd chrome_booth_scanner
node --check background.js popup/popup.js content/booth-scanner.js lib/booth-format.js
node --test test/*.test.js

cd ../local_importer
python -m py_compile main.py konoasset_importer/*.py
PYTHONPATH=. python -m unittest discover -s tests -v
```

## v0.3.1 親子フォルダ重複防止

ローカルGUIの候補一覧では、次の表示を行います。

```text
✓  追加済み候補。ダブルクリックで外せます。
↳  親フォルダが追加済みのため、実質追加済みの子フォルダです。追加はされません。
⊃  この親フォルダを追加すると、既に追加されている子フォルダを置き換えます。
```

親フォルダが追加済みの場合、子フォルダは同じKonoAssetアセット内に重複コピーされないように追加をブロックします。
逆に子フォルダが追加済みの状態で親フォルダを追加した場合は、子フォルダを外して親フォルダ1つに置き換えます。

## License

このリポジトリはMIT Licenseで提供します。詳細は [LICENSE](LICENSE) を参照してください。

KonoAsset本体は別プロジェクトであり、上流側のMIT Licenseに従います。第三者プロジェクトとの関係は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にまとめています。
