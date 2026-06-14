# KonoAsset format notes

KonoAssetのデータ移行向けに、以下のルート構造を生成します。

```text
root/
  data/
  images/
  metadata/
```

metadataファイルは次の4つです。

```text
metadata/avatars.json
metadata/avatarWearables.json
metadata/worldObjects.json
metadata/otherAssets.json
```

各metadataは次の形式です。

```json
{
  "version": 3,
  "data": []
}
```

デフォルトでは `AvatarWearable` として `avatarWearables.json` にレコードを作ります。

## 複数フォルダ

KonoAssetモデル上は1アセットが1つのID、1つのdescriptionを持つため、同じBOOTH商品に紐づく複数フォルダは1アセットIDの `data/<uuid>/` 下へまとめます。

```text
data/<uuid>/
  folderA/
  folderB/
```

metadataは1レコードだけです。元のローカルパス一覧はmemoに追記します。
