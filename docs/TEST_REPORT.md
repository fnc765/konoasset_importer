# Test Report

実行日: 2026-06-13

## Chrome拡張

```text
node --check background.js
node --check popup/popup.js
node --check content/booth-scanner.js
node --check lib/booth-format.js
node --test test/*.test.js
```

結果:

```text
3 tests
3 pass
0 fail
```

確認内容:

- BOOTH item ID parse
- スキャン結果のmerge/group
- Manifest V3 Service Worker向けdata URL JSON出力

## ローカルGUI変換ツール

```text
python -m py_compile main.py konoasset_importer/*.py
PYTHONPATH=. python -m unittest discover -s tests -v
```

結果:

```text
6 tests
6 pass
0 fail
```

確認内容:

- zip stem と展開済みフォルダ名の照合
- `en/readme` 誤爆防止
- 1ローカルフォルダ=1商品割当
- 1商品=複数フォルダのKonoAssetパッケージ化
- 実フォルダ手動追加
- zip圧縮なしのフォルダ出力
- 任意のzip出力
- サムネイル取得と `images/` / `imageFilename` 設定


## v0.3.1追加テスト

- 追加済み親フォルダが子フォルダを包含表示すること
- 親フォルダ追加済み時に子フォルダの重複追加を防ぐこと
- 子フォルダ追加済み時に親フォルダを追加すると親に置換されること
- 追加済み候補のダブルクリック解除用ロジックの構文確認
