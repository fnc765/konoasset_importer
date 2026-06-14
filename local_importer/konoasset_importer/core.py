from __future__ import annotations

import html
import json
import mimetypes
import os
import re
import shutil
import time
import uuid
import zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ARCHIVE_EXT_RE = re.compile(r"\.(tar\.gz|zip|7z|rar|tgz|gz|unitypackage|package|pdf)$", re.I)
VERSION_RE = re.compile(r"(?:^|[\s._-])v(?:er(?:sion)?)?\s*\d+(?:[._-]\d+)*", re.I)
GENERIC_TOKENS = {
    'v', 'ver', 'version', 'free', 'full', 'unity', 'package', 'booth', 'download',
    'asset', 'assets', 'data', 'metadata', 'meta', 'readme', 'manual', 'doc', 'docs',
    'document', 'documents', 'license', 'licence', 'material', 'materials', 'mat',
    'texture', 'textures', 'tex', 'image', 'images', 'img', 'picture', 'pictures',
    'prefab', 'prefabs', 'fbx', 'model', 'models', 'mesh', 'meshes', 'shader',
    'shaders', 'script', 'scripts', 'editor', 'resources', 'scene', 'scenes',
    'animation', 'animations', 'animator', 'avatar', 'avatars', 'jp', 'ja', 'en',
    'vrchat', 'vrc', 'import', 'first', 'psd', 'png', 'jpg', 'jpeg', 'blend'
}

METADATA_FILES = {
    'Avatar': 'avatars.json',
    'AvatarWearable': 'avatarWearables.json',
    'WorldObject': 'worldObjects.json',
    'OtherAsset': 'otherAssets.json',
}
DEFAULT_TAGS = ['アバター関連アセット', 'BOOTH']
DEFAULT_ASSET_TYPE = 'AvatarWearable'
DEFAULT_CATEGORY = 'BOOTH一括移行'

@dataclass
class BoothFile:
    file_name: str
    source: str = ''
    scanned_at: str = ''

@dataclass
class BoothItem:
    booth_item_id: str
    product_title: str
    product_url: str
    shop_name: str = ''
    shop_url: str = ''
    image_url: str = ''
    files: List[BoothFile] = field(default_factory=list)

@dataclass
class LocalCandidate:
    relative_path: str
    absolute_path: str
    folder_name: str
    direct_files: List[str] = field(default_factory=list)
    significant_path_name: str = ''
    manual: bool = False

@dataclass
class MatchCandidate:
    local: LocalCandidate
    score: int
    reason: str

@dataclass
class MatchRow:
    booth: BoothItem
    candidates: List[MatchCandidate]
    selected_indices: List[int] = field(default_factory=list)
    adopted: bool = False
    asset_type: str = DEFAULT_ASSET_TYPE
    category: str = DEFAULT_CATEGORY
    tags: List[str] = field(default_factory=lambda: list(DEFAULT_TAGS))
    memo: str = ''

    @property
    def selected(self) -> Optional[MatchCandidate]:
        selected = self.selected_candidates
        return selected[0] if selected else None

    @property
    def selected_candidates(self) -> List[MatchCandidate]:
        out: List[MatchCandidate] = []
        for idx in self.selected_indices:
            if 0 <= idx < len(self.candidates):
                out.append(self.candidates[idx])
        return out

    @property
    def selected_index(self) -> int:
        return self.selected_indices[0] if self.selected_indices else -1


def _base_name(path: str) -> str:
    return re.split(r"[\\/]", str(path or '').strip())[-1]


def remove_extension(name: str) -> str:
    return ARCHIVE_EXT_RE.sub('', str(name or ''))


def split_camel_digits(text: str) -> str:
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    text = re.sub(r'([A-Za-z])([0-9])', r'\1 \2', text)
    text = re.sub(r'([0-9])([A-Za-z])', r'\1 \2', text)
    return text


def normalize_name(name: str) -> str:
    text = split_camel_digits(remove_extension(_base_name(name))).lower()
    text = VERSION_RE.sub(' ', text)
    text = re.sub(r'[\[\]【】()（）［］]', ' ', text)
    text = re.sub(r'^[\s._-]*\d{1,3}[\s._-]*', ' ', text)
    text = re.sub(r'[\s_\-+.・/\\]+', ' ', text)
    text = re.sub(r'[!"#$%&\'*,;:<=>?@`{|}~^]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def tokens(name: str) -> List[str]:
    result = []
    for token in normalize_name(name).split():
        if token.isdigit():
            continue
        if token in GENERIC_TOKENS:
            continue
        if token.isascii() and len(token) <= 2:
            continue
        if len(token) < 2:
            continue
        result.append(token)
    return result


def score_string_pair(a: str, b: str) -> int:
    ta = tokens(a)
    tb = tokens(b)
    if not ta or not tb:
        return 0
    na = ' '.join(ta)
    nb = ' '.join(tb)
    if na == nb:
        return 100
    if ''.join(ta) == ''.join(tb):
        return 96
    A = set(ta)
    B = set(tb)
    inter = len(A & B)
    if not inter:
        return 0
    coverage_a = inter / len(A)
    coverage_b = inter / len(B)
    score = round(100 * (0.55 * coverage_a + 0.45 * coverage_b))
    smaller = min(len(A), len(B))
    larger = max(len(A), len(B))
    if smaller == 1 and larger > 1:
        score = min(score, 72)
    if smaller >= 2 and (coverage_a == 1 or coverage_b == 1):
        score = max(score, 86)
    if coverage_a >= 0.8 and coverage_b >= 0.8:
        score = max(score, 88)
    return max(0, min(99, score))


def load_booth_scan(path: str | Path) -> List[BoothItem]:
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if isinstance(data, list):
        grouped: Dict[str, Dict[str, Any]] = {}
        for e in data:
            bid = str(e.get('boothItemId') or e.get('boothID') or e.get('boothId') or '')
            if not bid:
                continue
            item = grouped.setdefault(bid, {
                'boothItemId': bid,
                'productTitle': e.get('productTitle') or e.get('title') or '',
                'productUrl': e.get('productUrl') or e.get('url') or f'https://booth.pm/ja/items/{bid}',
                'shopName': e.get('shopName') or '',
                'shopUrl': e.get('shopUrl') or '',
                'imageUrl': e.get('imageUrl') or e.get('thumbnailUrl') or '',
                'files': [],
            })
            fn = e.get('fileName') or e.get('filename')
            if fn:
                item['files'].append({'fileName': fn, 'source': e.get('source') or '', 'scannedAt': e.get('scannedAt') or ''})
        items_raw = list(grouped.values())
    else:
        items_raw = data.get('items', [])
    items: List[BoothItem] = []
    for raw in items_raw:
        bid = str(raw.get('boothItemId') or raw.get('boothID') or raw.get('boothId') or '').strip()
        if not bid:
            continue
        files = []
        seen = set()
        for f in raw.get('files', []):
            fn = str(f.get('fileName') or f.get('filename') or '').strip()
            if not fn or fn in seen:
                continue
            seen.add(fn)
            files.append(BoothFile(fn, str(f.get('source') or ''), str(f.get('scannedAt') or '')))
        items.append(BoothItem(
            booth_item_id=bid,
            product_title=str(raw.get('productTitle') or raw.get('title') or '').strip(),
            product_url=str(raw.get('productUrl') or raw.get('url') or f'https://booth.pm/ja/items/{bid}').strip(),
            shop_name=str(raw.get('shopName') or '').strip(),
            shop_url=str(raw.get('shopUrl') or '').strip(),
            image_url=str(raw.get('imageUrl') or raw.get('thumbnailUrl') or raw.get('productImageUrl') or '').strip(),
            files=files,
        ))
    return items


def _is_generic_name(name: str) -> bool:
    return not tokens(name)


def scan_local_folders(root: str | Path, max_depth: int = 5) -> List[LocalCandidate]:
    root = Path(root).resolve()
    candidates: List[LocalCandidate] = []
    for dirpath, dirnames, filenames in os.walk(root):
        p = Path(dirpath)
        rel = p.relative_to(root).as_posix()
        depth = 0 if rel == '.' else len(Path(rel).parts)
        if depth == 0:
            continue
        if depth > max_depth:
            dirnames[:] = []
            continue
        name = p.name
        significant = [part for part in Path(rel).parts if not _is_generic_name(part)]
        candidates.append(LocalCandidate(
            relative_path=rel,
            absolute_path=str(p),
            folder_name=name,
            direct_files=sorted(filenames[:200]),
            significant_path_name=' '.join(significant[-3:]),
        ))
    return candidates


def create_local_candidate_from_path(folder_path: str | Path, root: str | Path | None = None, manual: bool = True) -> LocalCandidate:
    p = Path(folder_path).resolve()
    if not p.exists() or not p.is_dir():
        raise FileNotFoundError(f'フォルダが見つかりません: {p}')
    rel = p.name
    if root:
        try:
            rel = p.relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            rel = p.as_posix()
    filenames = sorted([x.name for x in p.iterdir() if x.is_file()])[:200]
    significant = [part for part in Path(rel).parts if not _is_generic_name(part)]
    return LocalCandidate(
        relative_path=rel,
        absolute_path=str(p),
        folder_name=p.name,
        direct_files=filenames,
        significant_path_name=' '.join(significant[-3:]),
        manual=manual,
    )


def score_booth_to_local(item: BoothItem, local: LocalCandidate) -> MatchCandidate:
    if local.manual:
        return MatchCandidate(local=local, score=100, reason='手動指定フォルダ')
    pairs: List[Tuple[int, str]] = []
    file_names = [f.file_name for f in item.files] or [item.product_title]
    for fn in file_names:
        pairs.append((score_string_pair(fn, local.folder_name), 'BOOTHファイル名 vs ローカルフォルダ名'))
        if local.significant_path_name:
            pairs.append((min(score_string_pair(fn, local.significant_path_name), 82), 'BOOTHファイル名 vs ローカルパス'))
        for direct in local.direct_files[:80]:
            pairs.append((min(score_string_pair(fn, direct), 92), 'BOOTHファイル名 vs フォルダ内ファイル'))
    pairs.append((min(score_string_pair(item.product_title, local.folder_name), 86), '商品名 vs ローカルフォルダ名'))
    if local.significant_path_name:
        pairs.append((min(score_string_pair(item.product_title, local.significant_path_name), 76), '商品名 vs ローカルパス'))
    pairs.sort(key=lambda x: x[0], reverse=True)
    score, reason = pairs[0] if pairs else (0, '比較対象なし')
    return MatchCandidate(local=local, score=score, reason=reason)


def _is_same_or_nested(a: str, b: str) -> bool:
    aa = Path(a).as_posix().strip('/')
    bb = Path(b).as_posix().strip('/')
    return aa == bb or aa.startswith(bb + '/') or bb.startswith(aa + '/')


def _is_parent_of(parent: str, child: str) -> bool:
    pp = Path(parent).as_posix().strip('/')
    cc = Path(child).as_posix().strip('/')
    return bool(pp and cc and cc.startswith(pp + '/'))


def candidate_relation(row: MatchRow, candidate_index: int) -> Dict[str, Any]:
    """Return display/action state for a candidate in a row.

    selected: the candidate itself is selected.
    coveredByParent: a selected parent folder already contains this candidate.
    coversSelectedChildren: this candidate is a parent of selected child folders.
    """
    if candidate_index < 0 or candidate_index >= len(row.candidates):
        return {'state': 'invalid'}
    candidate = row.candidates[candidate_index]
    c_path = candidate.local.relative_path
    if candidate_index in row.selected_indices:
        return {'state': 'selected'}
    for selected_index in row.selected_indices:
        if 0 <= selected_index < len(row.candidates):
            selected = row.candidates[selected_index]
            if _is_parent_of(selected.local.relative_path, c_path):
                return {
                    'state': 'coveredByParent',
                    'parentIndex': selected_index,
                    'parentPath': selected.local.relative_path,
                }
    child_indices = []
    child_paths = []
    for selected_index in row.selected_indices:
        if 0 <= selected_index < len(row.candidates):
            selected = row.candidates[selected_index]
            if _is_parent_of(c_path, selected.local.relative_path):
                child_indices.append(selected_index)
                child_paths.append(selected.local.relative_path)
    if child_indices:
        return {
            'state': 'coversSelectedChildren',
            'childIndices': child_indices,
            'childPaths': child_paths,
        }
    return {'state': 'available'}


def _candidate_sort_key(c: MatchCandidate):
    return (-c.score, len(c.local.relative_path), c.local.relative_path)


def match_items(items: List[BoothItem], locals_: List[LocalCandidate], threshold: int = 82) -> List[MatchRow]:
    raw: List[Tuple[BoothItem, List[MatchCandidate]]] = []
    for item in items:
        candidates = [score_booth_to_local(item, local) for local in locals_]
        candidates = [c for c in candidates if c.score > 0]
        candidates.sort(key=_candidate_sort_key)
        raw.append((item, candidates[:40]))

    # Each local folder can be assigned to at most one BOOTH item: the highest scoring item wins.
    best_by_local: Dict[str, Tuple[str, int]] = {}
    for item, candidates in raw:
        for c in candidates:
            path = c.local.relative_path
            old = best_by_local.get(path)
            if old is None or c.score > old[1]:
                best_by_local[path] = (item.booth_item_id, c.score)
    owner_by_local = {path: booth_id for path, (booth_id, _score) in best_by_local.items()}

    rows: List[MatchRow] = []
    for item, candidates in raw:
        filtered = [c for c in candidates if owner_by_local.get(c.local.relative_path) == item.booth_item_id]
        filtered.sort(key=_candidate_sort_key)
        selected_indices: List[int] = []
        for idx, c in enumerate(filtered[:40]):
            if c.score < threshold:
                continue
            # Avoid selecting both a parent and child folder automatically. If parent is selected,
            # it already contains the child; if child is better, it appears earlier and wins.
            if any(_is_same_or_nested(c.local.relative_path, filtered[j].local.relative_path) for j in selected_indices):
                continue
            selected_indices.append(idx)
        rows.append(MatchRow(booth=item, candidates=filtered[:40], selected_indices=selected_indices, adopted=bool(selected_indices)))
    return rows


def _dedupe_selected(row: MatchRow) -> None:
    seen = set()
    deduped = []
    for idx in row.selected_indices:
        if not (0 <= idx < len(row.candidates)):
            continue
        path = row.candidates[idx].local.absolute_path
        if path in seen:
            continue
        seen.add(path)
        deduped.append(idx)
    row.selected_indices = deduped
    if not deduped:
        row.adopted = False


def cross_row_selection_conflicts(rows: List[MatchRow], row_index: int, abs_path: str) -> List[Dict[str, Any]]:
    conflicts: List[Dict[str, Any]] = []
    for i, other in enumerate(rows):
        if i == row_index:
            continue
        matches = []
        for idx in other.selected_indices:
            if not (0 <= idx < len(other.candidates)):
                continue
            selected = other.candidates[idx]
            if _is_same_or_nested(selected.local.absolute_path, abs_path):
                matches.append({
                    'candidateIndex': idx,
                    'relativePath': selected.local.relative_path,
                    'absolutePath': selected.local.absolute_path,
                })
        if matches:
            conflicts.append({
                'rowIndex': i,
                'boothItemId': other.booth.booth_item_id,
                'productTitle': other.booth.product_title,
                'paths': matches,
            })
    return conflicts


def _remove_local_from_other_rows(rows: List[MatchRow], row_index: int, abs_path: str) -> None:
    for i, other in enumerate(rows):
        if i == row_index:
            continue
        before = list(other.selected_indices)
        other.selected_indices = [
            idx for idx in other.selected_indices
            if not (
                0 <= idx < len(other.candidates)
                and _is_same_or_nested(other.candidates[idx].local.absolute_path, abs_path)
            )
        ]
        if before != other.selected_indices and not other.selected_indices:
            other.adopted = False


def apply_manual_selection(rows: List[MatchRow], row_index: int, candidate_index: int, add: bool = True) -> None:
    if row_index < 0 or row_index >= len(rows):
        raise IndexError('row_index out of range')
    row = rows[row_index]
    if candidate_index < 0 or candidate_index >= len(row.candidates):
        raise IndexError('candidate_index out of range')
    candidate = row.candidates[candidate_index]
    if add:
        relation = candidate_relation(row, candidate_index)
        if relation.get('state') == 'coveredByParent':
            # The parent folder already includes this child. Keep only the parent to avoid
            # copying/registering duplicate nested folders under the same KonoAsset asset.
            return
        # If the user adds a parent folder while selected children exist, replace the
        # child selections with the parent. Parent contains children, so child entries
        # would be redundant in data/<uuid>/.
        if relation.get('state') == 'coversSelectedChildren':
            child_indices = set(relation.get('childIndices') or [])
            row.selected_indices = [idx for idx in row.selected_indices if idx not in child_indices]
        _remove_local_from_other_rows(rows, row_index, candidate.local.absolute_path)
        if candidate_index not in row.selected_indices:
            row.selected_indices.append(candidate_index)
    else:
        row.selected_indices = [idx for idx in row.selected_indices if idx != candidate_index]
    _dedupe_selected(row)
    row.adopted = bool(row.selected_indices)


def add_manual_folder(rows: List[MatchRow], row_index: int, folder_path: str | Path, root: str | Path | None = None) -> None:
    if row_index < 0 or row_index >= len(rows):
        raise IndexError('row_index out of range')
    row = rows[row_index]
    local = create_local_candidate_from_path(folder_path, root=root, manual=True)
    candidate = MatchCandidate(local=local, score=100, reason='手動指定フォルダ')
    existing = None
    for i, c in enumerate(row.candidates):
        if c.local.absolute_path == candidate.local.absolute_path:
            existing = i
            break
    if existing is None:
        row.candidates.insert(0, candidate)
        row.selected_indices = [idx + 1 for idx in row.selected_indices]
        existing = 0
    _remove_local_from_other_rows(rows, row_index, candidate.local.absolute_path)
    if existing not in row.selected_indices:
        row.selected_indices.append(existing)
    _dedupe_selected(row)
    row.adopted = True


def remove_selected_candidate(rows: List[MatchRow], row_index: int, candidate_index: int) -> None:
    apply_manual_selection(rows, row_index, candidate_index, add=False)


def _tags_from_any(value: Any) -> List[str]:
    if isinstance(value, list):
        tags = [str(x).strip() for x in value if str(x).strip()]
    else:
        tags = [x.strip() for x in str(value or '').split(',') if x.strip()]
    out = []
    for tag in tags or DEFAULT_TAGS:
        if tag not in out:
            out.append(tag)
    return out


def row_to_plan(row: MatchRow) -> Dict[str, Any]:
    selected = row.selected_candidates
    local_paths = [
        {
            'relativePath': c.local.relative_path,
            'absolutePath': c.local.absolute_path,
            'score': c.score,
            'reason': c.reason,
        }
        for c in selected
    ]
    first = selected[0] if selected else None
    return {
        'boothItemId': row.booth.booth_item_id,
        'productTitle': row.booth.product_title,
        'productUrl': row.booth.product_url,
        'shopName': row.booth.shop_name,
        'shopUrl': row.booth.shop_url,
        'imageUrl': row.booth.image_url,
        'files': [asdict(f) for f in row.booth.files],
        'adopted': row.adopted,
        'assetType': row.asset_type,
        'category': row.category,
        'tags': _tags_from_any(row.tags),
        'memo': row.memo,
        'localPaths': local_paths,
        # Backward-compatible aliases for older debug plans.
        'localRelativePath': first.local.relative_path if first else '',
        'localAbsolutePath': first.local.absolute_path if first else '',
        'score': first.score if first else 0,
        'reason': first.reason if first else '',
    }


def export_plan(rows: List[MatchRow], path: str | Path) -> None:
    data = {
        'schema': 'booth-konoasset-import-plan-v2',
        'exportedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'items': [row_to_plan(row) for row in rows],
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def load_plan(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _copy_dir_contents(src: Path, dst: Path, progress=None, prefix: str = '') -> int:
    count = 0
    dst.mkdir(parents=True, exist_ok=True)
    for dirpath, _dirnames, filenames in os.walk(src):
        sp = Path(dirpath)
        rel = sp.relative_to(src)
        dp = dst / rel
        dp.mkdir(parents=True, exist_ok=True)
        for fn in filenames:
            if fn in {'Thumbs.db', '.DS_Store'}:
                continue
            sfile = sp / fn
            dfile = dp / fn
            shutil.copy2(sfile, dfile)
            count += 1
            if progress and count % 25 == 0:
                progress(f'{prefix}コピー中: {count} files')
    return count


def _empty_metadata() -> Dict[str, Any]:
    return {filename: {'version': 3, 'data': []} for filename in METADATA_FILES.values()}


def _extract_meta_image(html_text: str, base_url: str) -> str:
    patterns = [
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html_text, flags=re.I)
        if m:
            return urljoin(base_url, html.unescape(m.group(1)))
    return ''


def _request_url(url: str, timeout: int = 15):
    req = Request(url, headers={
        'User-Agent': 'Mozilla/5.0 BOOTH-KonoAsset-BulkImporter/0.3',
        'Accept': 'text/html,application/json,image/*,*/*;q=0.8',
    })
    return urlopen(req, timeout=timeout)


def resolve_thumbnail_url(item: Dict[str, Any]) -> str:
    for key in ('imageUrl', 'thumbnailUrl', 'productImageUrl'):
        if item.get(key):
            return str(item[key])
    booth_id = str(item.get('boothItemId') or '').strip()
    product_url = str(item.get('productUrl') or '').strip()
    json_urls = []
    if booth_id:
        json_urls.append(f'https://booth.pm/ja/items/{booth_id}.json')
    if product_url and product_url.endswith('.json'):
        json_urls.append(product_url)
    for url in json_urls:
        try:
            with _request_url(url, timeout=10) as res:
                data = json.loads(res.read().decode('utf-8', errors='replace'))
            candidates = [
                data.get('image'), data.get('imageUrl'), data.get('thumbnailUrl'), data.get('thumbnail'),
                data.get('mainImage'), data.get('main_image'),
            ]
            images = data.get('images') if isinstance(data, dict) else None
            if isinstance(images, list) and images:
                first = images[0]
                if isinstance(first, str):
                    candidates.insert(0, first)
                elif isinstance(first, dict):
                    candidates.extend([first.get('original'), first.get('url'), first.get('src'), first.get('resized')])
            for c in candidates:
                if isinstance(c, str) and c.startswith('http'):
                    return c
        except Exception:
            pass
    if product_url:
        try:
            with _request_url(product_url, timeout=15) as res:
                content = res.read(2_000_000)
                charset = res.headers.get_content_charset() or 'utf-8'
                text = content.decode(charset, errors='replace')
            return _extract_meta_image(text, product_url)
        except Exception:
            return ''
    return ''


def _extension_from_response(url: str, content_type: str) -> str:
    ext = mimetypes.guess_extension((content_type or '').split(';')[0].strip()) or ''
    if ext == '.jpe':
        ext = '.jpg'
    if ext:
        return ext
    m = re.search(r'\.([a-zA-Z0-9]{3,5})(?:\?|$)', url)
    if m and m.group(1).lower() in {'jpg', 'jpeg', 'png', 'webp', 'gif'}:
        return '.' + m.group(1).lower()
    return '.jpg'


def download_thumbnail(item: Dict[str, Any], images_dir: Path, asset_id: str, progress=None) -> Optional[str]:
    url = resolve_thumbnail_url(item)
    if not url:
        return None
    try:
        if progress:
            progress(f'サムネイル取得: {item.get("productTitle") or item.get("boothItemId")}')
        with _request_url(url, timeout=20) as res:
            content = res.read(8_000_000)
            content_type = res.headers.get('Content-Type', '')
        ext = _extension_from_response(url, content_type)
        filename = f'{asset_id}{ext}'
        images_dir.mkdir(parents=True, exist_ok=True)
        (images_dir / filename).write_bytes(content)
        return filename
    except Exception as e:
        if progress:
            progress(f'サムネイル取得失敗: {e}')
        return None


def _metadata_record(item: Dict[str, Any], asset_id: str, created_at_ms: int, image_filename: Optional[str] = None) -> Dict[str, Any]:
    booth_id = None
    try:
        booth_id = int(str(item.get('boothItemId') or ''))
    except ValueError:
        booth_id = None
    memo_parts = []
    if item.get('productUrl'):
        memo_parts.append(f"BOOTH URL: {item.get('productUrl')}")
    local_paths = item.get('localPaths') or []
    if local_paths:
        memo_parts.append('Original local paths:')
        for lp in local_paths:
            memo_parts.append(f"- {lp.get('relativePath') or lp.get('absolutePath')}")
    elif item.get('localRelativePath'):
        memo_parts.append(f"Original local path: {item.get('localRelativePath')}")
    if item.get('memo'):
        memo_parts.append(str(item.get('memo')))
    return {
        'id': asset_id,
        'description': {
            'name': item.get('productTitle') or item.get('localRelativePath') or f'BOOTH {item.get("boothItemId", "")}',
            'creator': item.get('shopName') or '',
            'imageFilename': image_filename,
            'tags': _tags_from_any(item.get('tags') or DEFAULT_TAGS),
            'memo': '\n'.join(memo_parts) if memo_parts else None,
            'boothItemId': booth_id,
            'dependencies': [],
            'createdAt': created_at_ms,
            'publishedAt': None,
        },
        'category': item.get('category') or DEFAULT_CATEGORY,
    }


def _normalize_plan_items(plan_or_rows: Dict[str, Any] | List[MatchRow]) -> List[Dict[str, Any]]:
    if isinstance(plan_or_rows, list):
        return [row_to_plan(row) for row in plan_or_rows]
    return plan_or_rows.get('items', [])


def _selected_local_paths(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    paths = item.get('localPaths') or []
    if paths:
        return [p for p in paths if p.get('absolutePath')]
    if item.get('localAbsolutePath'):
        return [{
            'relativePath': item.get('localRelativePath') or Path(item['localAbsolutePath']).name,
            'absolutePath': item['localAbsolutePath'],
            'score': item.get('score') or 0,
            'reason': item.get('reason') or '',
        }]
    return []


def _prepare_output_dir(output_dir: Path) -> None:
    if output_dir.exists():
        # Safety: only auto-remove folders that look like our generated package.
        marker_names = {'data', 'images', 'metadata'}
        children = {p.name for p in output_dir.iterdir()}
        if children and not marker_names.issubset(children):
            raise FileExistsError(f'出力先が空ではなく、KonoAssetパッケージにも見えません: {output_dir}')
        shutil.rmtree(output_dir)
    (output_dir / 'data').mkdir(parents=True)
    (output_dir / 'images').mkdir(parents=True)
    (output_dir / 'metadata').mkdir(parents=True)


def create_konoasset_import_package(
    plan_or_rows: Dict[str, Any] | List[MatchRow],
    output_path: str | Path,
    copy_files: bool = True,
    progress=None,
    make_zip: bool = False,
    fetch_thumbnails: bool = True,
) -> Dict[str, Any]:
    items = _normalize_plan_items(plan_or_rows)
    adopted = [i for i in items if i.get('adopted') and _selected_local_paths(i)]
    output_path = Path(output_path).resolve()
    output_dir = output_path.with_suffix('') if make_zip and output_path.suffix.lower() == '.zip' else output_path
    _prepare_output_dir(output_dir)

    metadata = _empty_metadata()
    created_at_ms = int(time.time() * 1000)
    asset_count = 0
    file_count = 0
    for item in adopted:
        selected_paths = _selected_local_paths(item)
        existing_paths = []
        for lp in selected_paths:
            src = Path(lp['absolutePath'])
            if src.exists() and src.is_dir():
                existing_paths.append((lp, src))
            elif progress:
                progress(f"スキップ: {src} が見つかりません")
        if not existing_paths:
            continue
        asset_id = str(uuid.uuid4())
        asset_data_dir = output_dir / 'data' / asset_id
        asset_data_dir.mkdir(parents=True, exist_ok=True)
        multi = len(existing_paths) > 1
        if copy_files:
            for lp, src in existing_paths:
                if multi:
                    dst = asset_data_dir / src.name
                    file_count += _copy_dir_contents(src, dst, progress=progress, prefix=f'{src.name}: ')
                else:
                    file_count += _copy_dir_contents(src, asset_data_dir, progress=progress)
        else:
            for _lp, src in existing_paths:
                marker_dir = asset_data_dir / src.name if multi else asset_data_dir
                marker_dir.mkdir(parents=True, exist_ok=True)
                (marker_dir / '_source_path.txt').write_text(str(src), encoding='utf-8')

        image_filename = download_thumbnail(item, output_dir / 'images', asset_id, progress=progress) if fetch_thumbnails else None
        asset_type = item.get('assetType') or DEFAULT_ASSET_TYPE
        filename = METADATA_FILES.get(asset_type, 'avatarWearables.json')
        rec = _metadata_record(item, asset_id, created_at_ms, image_filename=image_filename)
        if asset_type == 'AvatarWearable':
            rec['supportedAvatars'] = []
        metadata[filename]['data'].append(rec)
        asset_count += 1
        if progress:
            progress(f"パッケージ化: {asset_count}/{len(adopted)}")

    for filename, data in metadata.items():
        (output_dir / 'metadata' / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    output_zip = None
    if make_zip:
        output_zip = output_path if output_path.suffix.lower() == '.zip' else output_path.with_suffix('.zip')
        if output_zip.exists():
            output_zip.unlink()
        with zipfile.ZipFile(output_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in output_dir.rglob('*'):
                zf.write(path, path.relative_to(output_dir).as_posix())
    return {
        'outputDir': str(output_dir),
        'outputZip': str(output_zip) if output_zip else None,
        'assetCount': asset_count,
        'fileCount': file_count,
        'thumbnailCount': sum(1 for p in (output_dir / 'images').glob('*') if p.is_file()),
    }


def summarize_rows(rows: List[MatchRow]) -> Dict[str, int]:
    return {
        'total': len(rows),
        'adopted': sum(1 for r in rows if r.adopted),
        'unmatched': sum(1 for r in rows if not r.selected_candidates),
        'multiPath': sum(1 for r in rows if len(r.selected_candidates) >= 2),
    }
