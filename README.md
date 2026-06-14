# BOOTH → KonoAsset Toolkit

AssetConnectを経由せず、BOOTH購入履歴のスキャン結果と既存ローカルフォルダを照合して、KonoAssetのデータ移行インポート用フォルダを作成するツールです。

## 構成

```text
chrome_booth_scanner/   BOOTHライブラリ・注文詳細・商品ページをスキャンして booth-scan.json を出力するChrome拡張
local_importer/         booth-scan.json とローカルフォルダから KonoAsset import folder を作るGUIツール
```

## 基本フロー

```text
Chrome拡張でBOOTHをスキャン
  ↓
booth-scan.json 出力
  ↓
ローカルGUIツールでローカルフォルダ照合
  ↓
採用/非採用・複数フォルダ・手動フォルダ指定を調整
  ↓
KonoAssetインポートフォルダを作成
  ↓
KonoAssetの「データの移行」からフォルダをインポート
```

## KonoAsset出力形式

デフォルトではzip圧縮せず、次のフォルダを直接作成します。

```text
konoasset-import-package/
  data/
    <asset-uuid>/
      ...アセット実体...
  images/
    <asset-uuid>.jpg など
  metadata/
    avatars.json
    avatarWearables.json
    worldObjects.json
    otherAssets.json
```

zip圧縮は時間がかかるため、GUIの「zipも作る」をONにした場合だけ実行します。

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

GUIの「サムネイル取得」がONの場合、ローカルアプリ側でBOOTH商品ページまたはBOOTH JSONからメイン画像URLを取得し、`images/` に保存します。

Chrome拡張側で画像URLを取得できている場合は、それも利用します。

## 手動フォルダ指定

ローカル候補に出ていないフォルダは、右側の「実フォルダを追加」から直接指定できます。1商品に複数フォルダを追加できます。

## Windows exeビルド

このリポジトリをWindows上で展開し、以下を実行します。

```bat
local_importer\build_windows.bat
```

生成物は `local_importer\portable\KonoAssetBulkImporter.exe` です。インストール不要のポータブル版として使えます。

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
