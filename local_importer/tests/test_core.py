import json
import zipfile
from pathlib import Path
import tempfile
import unittest

from konoasset_importer.core import (
    DEFAULT_ASSET_TYPE,
    DEFAULT_TAGS,
    add_manual_folder,
    apply_manual_selection,
    candidate_relation,
    create_konoasset_import_package,
    load_booth_scan,
    match_items,
    scan_local_folders,
    score_string_pair,
)

class CoreTests(unittest.TestCase):
    def test_score_zip_stem_to_folder(self):
        self.assertGreaterEqual(score_string_pair('Airi_JerseyTenshi_v1.0.0.zip', 'Airi_JerseyTenshi'), 90)
        self.assertEqual(score_string_pair('Airi_JerseyTenshi_v1.0.0.zip', 'en'), 0)

    def test_match_one_local_one_product(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'Airi_JerseyTenshi').mkdir(parents=True)
            (root / 'Airi_JerseyTenshi' / 'readme.txt').write_text('x')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({
                'schema': 'booth-konoasset-scan-v1',
                'items': [
                    {'boothItemId': '1', 'productTitle': 'Wrong Tenshi', 'productUrl': 'https://booth.pm/ja/items/1', 'files': [{'fileName': 'Tenshi.zip'}]},
                    {'boothItemId': '2', 'productTitle': 'Airi Jersey Tenshi', 'productUrl': 'https://booth.pm/ja/items/2', 'files': [{'fileName': 'Airi_JerseyTenshi_v1.0.0.zip'}]},
                ]
            }), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root))
            adopted = [r for r in rows if r.adopted]
            self.assertEqual(len(adopted), 1)
            self.assertEqual(adopted[0].booth.booth_item_id, '2')
            self.assertEqual(adopted[0].asset_type, DEFAULT_ASSET_TYPE)
            self.assertIn('アバター関連アセット', adopted[0].tags)

    def test_multi_folder_one_product(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            for name in ['CuteCostume_Chiffon', 'CuteCostume_Lime']:
                (root / name).mkdir(parents=True)
                (root / name / f'{name}.unitypackage').write_text('dummy')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({
                'schema': 'booth-konoasset-scan-v1',
                'items': [
                    {
                        'boothItemId': '10',
                        'productTitle': 'Cute Costume',
                        'productUrl': 'https://booth.pm/ja/items/10',
                        'files': [
                            {'fileName': 'CuteCostume_Chiffon.zip'},
                            {'fileName': 'CuteCostume_Lime.zip'},
                        ],
                    },
                ]
            }), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root))
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0].adopted)
            self.assertGreaterEqual(len(rows[0].selected_candidates), 2)
            out = Path(td) / 'konoasset-import-folder'
            result = create_konoasset_import_package(rows, out, fetch_thumbnails=False)
            self.assertTrue((out / 'metadata' / 'avatarWearables.json').exists())
            self.assertIsNone(result['outputZip'])
            meta = json.loads((out / 'metadata' / 'avatarWearables.json').read_text(encoding='utf-8'))
            self.assertEqual(len(meta['data']), 1)
            asset_id = meta['data'][0]['id']
            self.assertTrue((out / 'data' / asset_id / 'CuteCostume_Chiffon').is_dir())
            self.assertTrue((out / 'data' / asset_id / 'CuteCostume_Lime').is_dir())

    def test_manual_real_folder_add(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'ManualOnly').mkdir(parents=True)
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({'items': [{'boothItemId': '99', 'productTitle': 'Manual', 'productUrl': 'https://booth.pm/ja/items/99', 'files': [{'fileName': 'x.zip'}]}]}), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root))
            add_manual_folder(rows, 0, root / 'ManualOnly', root=root)
            self.assertTrue(rows[0].adopted)
            self.assertEqual(rows[0].selected_candidates[0].local.relative_path, 'ManualOnly')

    def test_create_konoasset_folder_package_with_thumbnail(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'CuteCostume').mkdir(parents=True)
            (root / 'CuteCostume' / 'asset.unitypackage').write_text('dummy')
            thumb = Path(td) / 'thumb.jpg'
            thumb.write_bytes(b'fakejpg')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({
                'schema': 'booth-konoasset-scan-v1',
                'items': [
                    {
                        'boothItemId': '123',
                        'productTitle': 'Cute Costume',
                        'productUrl': 'https://booth.pm/ja/items/123',
                        'shopName': 'Shop',
                        'imageUrl': thumb.as_uri(),
                        'files': [{'fileName': 'CuteCostume.zip'}],
                    },
                ]
            }), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root))
            self.assertTrue(rows[0].adopted)
            out = Path(td) / 'konoasset-folder'
            result = create_konoasset_import_package(rows, out, fetch_thumbnails=True)
            self.assertEqual(result['assetCount'], 1)
            self.assertTrue(out.exists())
            self.assertIsNone(result['outputZip'])
            self.assertEqual(result['thumbnailCount'], 1)
            meta = json.loads((out / 'metadata' / 'avatarWearables.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['version'], 3)
            self.assertEqual(meta['data'][0]['description']['boothItemId'], 123)
            self.assertEqual(meta['data'][0]['description']['tags'], DEFAULT_TAGS)
            self.assertTrue(meta['data'][0]['description']['imageFilename'])
            self.assertTrue((out / 'images' / meta['data'][0]['description']['imageFilename']).exists())
            self.assertTrue(any(p.name == 'asset.unitypackage' for p in (out / 'data').rglob('*')))


    def test_parent_folder_covers_child_and_prevents_duplicate_selection(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'CuteCostume' / 'Chiffon').mkdir(parents=True)
            (root / 'CuteCostume' / 'Chiffon' / 'asset.unitypackage').write_text('dummy')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({
                'items': [{
                    'boothItemId': '777',
                    'productTitle': 'Cute Costume',
                    'productUrl': 'https://booth.pm/ja/items/777',
                    'files': [{'fileName': 'CuteCostume_Chiffon.zip'}],
                }]
            }), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root, max_depth=4), threshold=999)
            row = rows[0]
            parent_idx = next(i for i, c in enumerate(row.candidates) if c.local.relative_path == 'CuteCostume')
            child_idx = next(i for i, c in enumerate(row.candidates) if c.local.relative_path == 'CuteCostume/Chiffon')
            apply_manual_selection(rows, 0, parent_idx, add=True)
            self.assertIn(parent_idx, row.selected_indices)
            self.assertEqual(candidate_relation(row, child_idx)['state'], 'coveredByParent')
            apply_manual_selection(rows, 0, child_idx, add=True)
            self.assertEqual([row.candidates[i].local.relative_path for i in row.selected_indices], ['CuteCostume'])

    def test_adding_parent_replaces_selected_child(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'CuteCostume' / 'Chiffon').mkdir(parents=True)
            (root / 'CuteCostume' / 'Chiffon' / 'asset.unitypackage').write_text('dummy')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({
                'items': [{
                    'boothItemId': '778',
                    'productTitle': 'Cute Costume',
                    'productUrl': 'https://booth.pm/ja/items/778',
                    'files': [{'fileName': 'CuteCostume_Chiffon.zip'}],
                }]
            }), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root, max_depth=4), threshold=999)
            row = rows[0]
            parent_idx = next(i for i, c in enumerate(row.candidates) if c.local.relative_path == 'CuteCostume')
            child_idx = next(i for i, c in enumerate(row.candidates) if c.local.relative_path == 'CuteCostume/Chiffon')
            apply_manual_selection(rows, 0, child_idx, add=True)
            self.assertIn(child_idx, row.selected_indices)
            self.assertEqual(candidate_relation(row, parent_idx)['state'], 'coversSelectedChildren')
            apply_manual_selection(rows, 0, parent_idx, add=True)
            selected_paths = [row.candidates[i].local.relative_path for i in row.selected_indices]
            self.assertEqual(selected_paths, ['CuteCostume'])

    def test_optional_zip_creation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'Assets'
            (root / 'CuteCostume').mkdir(parents=True)
            (root / 'CuteCostume' / 'asset.unitypackage').write_text('dummy')
            scan = Path(td) / 'booth.json'
            scan.write_text(json.dumps({'items': [{'boothItemId': '123', 'productTitle': 'Cute Costume', 'productUrl': 'https://booth.pm/ja/items/123', 'files': [{'fileName': 'CuteCostume.zip'}]}]}), encoding='utf-8')
            rows = match_items(load_booth_scan(scan), scan_local_folders(root))
            out_zip = Path(td) / 'konoasset.zip'
            result = create_konoasset_import_package(rows, out_zip, make_zip=True, fetch_thumbnails=False)
            self.assertTrue(out_zip.exists())
            self.assertTrue(result['outputZip'])
            with zipfile.ZipFile(out_zip) as zf:
                names = set(zf.namelist())
                self.assertIn('metadata/avatarWearables.json', names)

if __name__ == '__main__':
    unittest.main()
