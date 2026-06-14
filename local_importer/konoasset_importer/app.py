from __future__ import annotations

import json
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import (
    DEFAULT_ASSET_TYPE,
    DEFAULT_CATEGORY,
    DEFAULT_TAGS,
    add_manual_folder,
    apply_manual_selection,
    candidate_relation,
    create_local_candidate_from_path,
    create_konoasset_import_package,
    cross_row_selection_conflicts,
    export_plan,
    load_booth_scan,
    match_items,
    remove_selected_candidate,
    scan_local_folders,
    summarize_rows,
)

ASSET_TYPE_LABELS = {
    'AvatarWearable': 'アバター関連',
    'Avatar': 'アバター',
    'WorldObject': 'ワールド小物',
    'OtherAsset': 'その他',
}

class KonoAssetBulkImporter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('BOOTH → KonoAsset Bulk Importer')
        self.geometry('1240x820')
        self.minsize(1060, 680)
        self.booth_json_path = tk.StringVar()
        self.local_root_path = tk.StringVar()
        self.output_dir_path = tk.StringVar()
        self.category_var = tk.StringVar(value=DEFAULT_CATEGORY)
        self.tags_var = tk.StringVar(value=', '.join(DEFAULT_TAGS))
        self.asset_type_var = tk.StringVar(value=DEFAULT_ASSET_TYPE)
        self.fetch_thumbnails_var = tk.BooleanVar(value=True)
        self.make_zip_var = tk.BooleanVar(value=False)
        self.rows = []
        self._build_ui()

    def _build_ui(self):
        root = ttk.Frame(self, padding=10)
        root.pack(fill='both', expand=True)

        top = ttk.LabelFrame(root, text='1. 入力')
        top.pack(fill='x')
        ttk.Label(top, text='booth-scan.json').grid(row=0, column=0, sticky='w', padx=4, pady=4)
        ttk.Entry(top, textvariable=self.booth_json_path).grid(row=0, column=1, sticky='ew', padx=4)
        ttk.Button(top, text='選択', command=self.select_booth_json).grid(row=0, column=2, padx=4)
        ttk.Label(top, text='ローカルアセットルート').grid(row=1, column=0, sticky='w', padx=4, pady=4)
        ttk.Entry(top, textvariable=self.local_root_path).grid(row=1, column=1, sticky='ew', padx=4)
        ttk.Button(top, text='選択', command=self.select_local_root).grid(row=1, column=2, padx=4)
        ttk.Button(top, text='読み込み & 自動照合', command=self.load_and_match).grid(row=2, column=1, sticky='e', padx=4, pady=6)
        top.columnconfigure(1, weight=1)

        controls = ttk.LabelFrame(root, text='2. 採用設定')
        controls.pack(fill='x', pady=(8, 0))
        ttk.Label(controls, text='一括カテゴリ').grid(row=0, column=0, sticky='w', padx=4, pady=4)
        ttk.Entry(controls, textvariable=self.category_var, width=24).grid(row=0, column=1, padx=4)
        ttk.Label(controls, text='一括タグ').grid(row=0, column=2, sticky='w', padx=4)
        ttk.Entry(controls, textvariable=self.tags_var, width=34).grid(row=0, column=3, padx=4)
        ttk.Label(controls, text='一括タイプ').grid(row=0, column=4, sticky='w', padx=4)
        ttk.Combobox(controls, textvariable=self.asset_type_var, values=list(ASSET_TYPE_LABELS.keys()), state='readonly', width=18).grid(row=0, column=5, padx=4)
        ttk.Button(controls, text='一括適用', command=self.apply_bulk_fields).grid(row=0, column=6, padx=4)
        ttk.Button(controls, text='高スコアのみ採用', command=self.adopt_high_score).grid(row=0, column=7, padx=4)
        ttk.Button(controls, text='すべて非採用', command=self.unadopt_all).grid(row=0, column=8, padx=4)

        mid = ttk.PanedWindow(root, orient='horizontal')
        mid.pack(fill='both', expand=True, pady=(8, 0))
        left = ttk.Frame(mid)
        right = ttk.Frame(mid, width=420)
        mid.add(left, weight=4)
        mid.add(right, weight=2)

        cols = ('adopted', 'score', 'paths', 'booth_id', 'title', 'local', 'type', 'category')
        self.tree = ttk.Treeview(left, columns=cols, show='headings', selectmode='browse')
        headings = {
            'adopted': '採用', 'score': 'Score', 'paths': 'Folders', 'booth_id': 'BOOTH ID', 'title': '商品名',
            'local': '採用ローカル', 'type': 'タイプ', 'category': 'カテゴリ'
        }
        widths = {'adopted': 48, 'score': 58, 'paths': 62, 'booth_id': 90, 'title': 250, 'local': 330, 'type': 100, 'category': 140}
        for c in cols:
            self.tree.heading(c, text=headings[c])
            self.tree.column(c, width=widths[c], anchor='w')
        self.tree.pack(side='left', fill='both', expand=True)
        yscroll = ttk.Scrollbar(left, orient='vertical', command=self.tree.yview)
        yscroll.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.bind('<<TreeviewSelect>>', lambda _e: self.on_row_select())
        self.tree.bind('<Double-1>', lambda _e: self.toggle_adopted())

        detail = ttk.LabelFrame(right, text='手動候補選択 / 複数フォルダ指定')
        detail.pack(fill='both', expand=True)
        self.detail_title = ttk.Label(detail, text='商品を選択してください', wraplength=390)
        self.detail_title.pack(fill='x', padx=6, pady=6)
        ttk.Label(detail, text='候補一覧（✓=追加済み / ↳=親フォルダに含まれる / ⊃=追加すると子を置換 / ダブルクリックで追加・解除）').pack(fill='x', padx=6)
        self.candidate_list = tk.Listbox(detail, height=12)
        self.candidate_list.pack(fill='both', expand=True, padx=6, pady=4)
        self.candidate_list.bind('<Double-1>', lambda _e: self.toggle_candidate_selection())
        btns = ttk.Frame(detail)
        btns.pack(fill='x', padx=6, pady=6)
        ttk.Button(btns, text='候補を追加', command=self.add_candidate).pack(side='left', padx=2)
        ttk.Button(btns, text='候補から外す', command=self.remove_candidate).pack(side='left', padx=2)
        ttk.Button(btns, text='実フォルダを追加', command=self.add_real_folder).pack(side='left', padx=2)
        btns2 = ttk.Frame(detail)
        btns2.pack(fill='x', padx=6, pady=(0, 6))
        ttk.Button(btns2, text='採用/非採用切替', command=self.toggle_adopted).pack(side='left', padx=2)
        ttk.Button(btns2, text='非採用', command=self.set_unadopt_current).pack(side='left', padx=2)
        self.detail_text = tk.Text(detail, height=11, wrap='word')
        self.detail_text.pack(fill='both', expand=True, padx=6, pady=4)

        bottom = ttk.LabelFrame(root, text='3. KonoAssetインポートフォルダ作成')
        bottom.pack(fill='x', pady=(8, 0))
        ttk.Label(bottom, text='出力フォルダ').grid(row=0, column=0, sticky='w', padx=4, pady=4)
        ttk.Entry(bottom, textvariable=self.output_dir_path).grid(row=0, column=1, sticky='ew', padx=4)
        ttk.Button(bottom, text='選択', command=self.select_output_dir).grid(row=0, column=2, padx=4)
        ttk.Button(bottom, text='計画JSON保存', command=self.save_plan).grid(row=0, column=3, padx=4)
        ttk.Checkbutton(bottom, text='サムネイル取得', variable=self.fetch_thumbnails_var).grid(row=0, column=4, padx=4)
        ttk.Checkbutton(bottom, text='zipも作る', variable=self.make_zip_var).grid(row=0, column=5, padx=4)
        ttk.Button(bottom, text='KonoAssetフォルダ作成', command=self.build_package).grid(row=0, column=6, padx=4)
        bottom.columnconfigure(1, weight=1)

        self.status = tk.StringVar(value='準備完了')
        ttk.Label(root, textvariable=self.status).pack(fill='x', pady=(6, 0))

    def _tags(self):
        tags = [x.strip() for x in self.tags_var.get().split(',') if x.strip()]
        return tags or list(DEFAULT_TAGS)

    def select_booth_json(self):
        path = filedialog.askopenfilename(title='booth-scan.jsonを選択', filetypes=[('JSON', '*.json'), ('All files', '*.*')])
        if path:
            self.booth_json_path.set(path)
            out = Path(path).with_name('konoasset-import-package')
            self.output_dir_path.set(str(out))

    def select_local_root(self):
        path = filedialog.askdirectory(title='ローカルアセットルートを選択')
        if path:
            self.local_root_path.set(path)

    def select_output_dir(self):
        path = filedialog.askdirectory(title='KonoAssetインポートフォルダの出力先を選択')
        if path:
            self.output_dir_path.set(str(Path(path) / 'konoasset-import-package'))

    def load_and_match(self):
        try:
            booth_path = self.booth_json_path.get().strip()
            root_path = self.local_root_path.get().strip()
            if not booth_path or not root_path:
                messagebox.showwarning('入力不足', 'booth-scan.json とローカルアセットルートを指定してください。')
                return
            self.status.set('BOOTH JSON読み込み中...')
            self.update_idletasks()
            items = load_booth_scan(booth_path)
            self.status.set('ローカルフォルダスキャン中...')
            self.update_idletasks()
            locals_ = scan_local_folders(root_path, max_depth=6)
            self.status.set('照合中...')
            self.update_idletasks()
            self.rows = match_items(items, locals_)
            self.apply_bulk_fields(refresh=False)
            self.refresh_tree()
            summary = summarize_rows(self.rows)
            self.status.set(f"照合完了: {summary['total']}商品 / 採用 {summary['adopted']} / 複数フォルダ {summary['multiPath']} / 未一致 {summary['unmatched']}")
        except Exception as e:
            messagebox.showerror('エラー', str(e))
            self.status.set(f'エラー: {e}')

    def _row_display(self, row):
        selected = row.selected_candidates
        max_score = max((c.score for c in selected), default=(row.candidates[0].score if row.candidates else 0))
        locals_text = ' / '.join(c.local.relative_path for c in selected[:3])
        if len(selected) > 3:
            locals_text += f' / 他{len(selected)-3}'
        return (
            '✅' if row.adopted else '—', max_score, len(selected), row.booth.booth_item_id,
            row.booth.product_title, locals_text,
            ASSET_TYPE_LABELS.get(row.asset_type, row.asset_type), row.category
        )

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(self.rows):
            self.tree.insert('', 'end', iid=str(i), values=self._row_display(row))
        if self.rows:
            sel = self.tree.selection()
            idx = sel[0] if sel else '0'
            if idx not in self.tree.get_children():
                idx = '0'
            self.tree.selection_set(idx)
            self.on_row_select()

    def current_index(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def on_row_select(self):
        idx = self.current_index()
        if idx is None or idx >= len(self.rows):
            return
        row = self.rows[idx]
        self.detail_title.config(text=f"{row.booth.product_title}\n{row.booth.product_url}")
        self.candidate_list.delete(0, 'end')
        selected_set = set(row.selected_indices)
        for n, c in enumerate(row.candidates):
            relation = candidate_relation(row, n)
            state = relation.get('state')
            suffix = ''
            if n in selected_set:
                prefix = '✓ '
            elif state == 'coveredByParent':
                prefix = '↳ '
                suffix = f" / 親フォルダに含まれます: {relation.get('parentPath')}"
            elif state == 'coversSelectedChildren':
                prefix = '⊃ '
                child_count = len(relation.get('childPaths') or [])
                suffix = f" / 追加すると子フォルダ{child_count}件を親フォルダに置換"
            else:
                prefix = '  '
            manual = ' / manual' if c.local.manual else ''
            self.candidate_list.insert('end', f"{prefix}{c.score:3d} | {c.local.relative_path} | {c.reason}{manual}{suffix}")
        if row.candidates:
            focus_idx = row.selected_indices[0] if row.selected_indices else 0
            self.candidate_list.selection_set(focus_idx)
        self.detail_text.delete('1.0', 'end')
        info = {
            'boothItemId': row.booth.booth_item_id,
            'files': [f.file_name for f in row.booth.files],
            'selectedFolders': [c.local.relative_path for c in row.selected_candidates],
            'candidateCount': len(row.candidates),
            'assetType': row.asset_type,
            'category': row.category,
            'tags': row.tags,
        }
        self.detail_text.insert('1.0', json.dumps(info, ensure_ascii=False, indent=2))

    def _update_one_row(self, idx: int):
        self.tree.item(str(idx), values=self._row_display(self.rows[idx]))
        self.on_row_select()

    def _selected_candidate_index(self):
        cand_sel = self.candidate_list.curselection()
        return int(cand_sel[0]) if cand_sel else None

    def _confirm_cross_row_conflicts(self, row_index: int, abs_path: str, display_path: str) -> bool:
        conflicts = cross_row_selection_conflicts(self.rows, row_index, abs_path)
        if not conflicts:
            return True
        lines = [
            f'追加対象: {display_path}',
            '',
            'この追加を続けると、次の商品の選択済みフォルダが外れます。',
            '',
        ]
        for conflict in conflicts:
            title = conflict['productTitle'] or '(商品名なし)'
            paths = conflict.get('paths') or []
            path_text = ', '.join(path['relativePath'] for path in paths[:3])
            if len(paths) > 3:
                path_text += f', 他{len(paths) - 3}件'
            lines.append(f"・{conflict['boothItemId']} | {title}")
            lines.append(f"  外れるフォルダ: {path_text}")
        lines.extend(['', '続行しますか？'])
        return messagebox.askyesno('他行の選択が外れます', '\n'.join(lines))

    def toggle_candidate_selection(self):
        idx = self.current_index()
        cand_idx = self._selected_candidate_index()
        if idx is None or cand_idx is None:
            return
        row = self.rows[idx]
        relation = candidate_relation(row, cand_idx)
        state = relation.get('state')
        if state == 'selected':
            self.remove_candidate()
            return
        if state == 'coveredByParent':
            self.status.set(f"親フォルダが追加済みのため、子フォルダは追加不要です: {relation.get('parentPath')}")
            return
        self.add_candidate()

    def add_candidate(self):
        idx = self.current_index()
        cand_idx = self._selected_candidate_index()
        if idx is None or cand_idx is None:
            return
        try:
            relation = candidate_relation(self.rows[idx], cand_idx)
            if relation.get('state') == 'coveredByParent':
                self.status.set(f"親フォルダが追加済みのため、子フォルダは追加しません: {relation.get('parentPath')}")
                return
            candidate = self.rows[idx].candidates[cand_idx]
            if not self._confirm_cross_row_conflicts(idx, candidate.local.absolute_path, candidate.local.relative_path):
                self.status.set(f"候補追加をキャンセルしました: {candidate.local.relative_path}")
                return
            apply_manual_selection(self.rows, idx, cand_idx, add=True)
            self.refresh_tree()
            self.tree.selection_set(str(idx))
            self.on_row_select()
        except Exception as e:
            messagebox.showerror('候補追加エラー', str(e))

    def remove_candidate(self):
        idx = self.current_index()
        cand_idx = self._selected_candidate_index()
        if idx is None or cand_idx is None:
            return
        try:
            relation = candidate_relation(self.rows[idx], cand_idx)
            if relation.get('state') == 'coveredByParent':
                self.status.set(f"この子フォルダは親フォルダに含まれています。外す場合は親フォルダを選択してください: {relation.get('parentPath')}")
                return
            remove_selected_candidate(self.rows, idx, cand_idx)
            self.refresh_tree()
            self.tree.selection_set(str(idx))
            self.on_row_select()
        except Exception as e:
            messagebox.showerror('候補解除エラー', str(e))

    def add_real_folder(self):
        idx = self.current_index()
        if idx is None:
            return
        path = filedialog.askdirectory(title='この商品に追加する実フォルダを選択')
        if not path:
            return
        try:
            root = self.local_root_path.get().strip() or None
            local = create_local_candidate_from_path(path, root=root, manual=True)
            if not self._confirm_cross_row_conflicts(idx, local.absolute_path, local.relative_path):
                self.status.set(f"実フォルダ追加をキャンセルしました: {local.relative_path}")
                return
            add_manual_folder(self.rows, idx, path, root=root)
            self.refresh_tree()
            self.tree.selection_set(str(idx))
            self.on_row_select()
        except Exception as e:
            messagebox.showerror('実フォルダ追加エラー', str(e))

    def toggle_adopted(self):
        idx = self.current_index()
        if idx is None:
            return
        row = self.rows[idx]
        if not row.selected_candidates:
            return
        row.adopted = not row.adopted
        self._update_one_row(idx)

    def set_unadopt_current(self):
        idx = self.current_index()
        if idx is None:
            return
        self.rows[idx].adopted = False
        self._update_one_row(idx)

    def apply_bulk_fields(self, refresh=True):
        for row in self.rows:
            row.category = self.category_var.get().strip() or DEFAULT_CATEGORY
            row.asset_type = self.asset_type_var.get().strip() or DEFAULT_ASSET_TYPE
            row.tags = self._tags()
        if refresh:
            self.refresh_tree()

    def adopt_high_score(self):
        for row in self.rows:
            row.adopted = bool(row.selected_candidates and max(c.score for c in row.selected_candidates) >= 82)
        self.refresh_tree()

    def unadopt_all(self):
        for row in self.rows:
            row.adopted = False
        self.refresh_tree()

    def save_plan(self):
        if not self.rows:
            messagebox.showwarning('未照合', '先に読み込み & 自動照合を実行してください。')
            return
        path = filedialog.asksaveasfilename(title='計画JSON保存先', defaultextension='.json', filetypes=[('JSON', '*.json')])
        if not path:
            return
        try:
            export_plan(self.rows, path)
            self.status.set(f'計画JSONを保存しました: {path}')
        except Exception as e:
            messagebox.showerror('保存エラー', str(e))

    def build_package(self):
        if not self.rows:
            messagebox.showwarning('未照合', '先に読み込み & 自動照合を実行してください。')
            return
        out = self.output_dir_path.get().strip()
        if not out:
            self.select_output_dir()
            out = self.output_dir_path.get().strip()
        if not out:
            return
        adopted = sum(1 for r in self.rows if r.adopted)
        if adopted == 0:
            messagebox.showwarning('採用なし', '採用された行がありません。')
            return
        zip_note = '\nzipも作成します。' if self.make_zip_var.get() else '\nzip圧縮は行いません。'
        if not messagebox.askyesno('確認', f'{adopted}件のアセットをコピーしてKonoAssetインポートフォルダを作成します。容量が大きい場合は時間がかかります。{zip_note}\n\n続行しますか？'):
            return
        def worker():
            try:
                def progress(msg):
                    self.after(0, lambda: self.status.set(msg))
                result = create_konoasset_import_package(
                    self.rows,
                    out,
                    copy_files=True,
                    progress=progress,
                    make_zip=self.make_zip_var.get(),
                    fetch_thumbnails=self.fetch_thumbnails_var.get(),
                )
                msg = f"作成しました:\n{result['outputDir']}\n\nAssets: {result['assetCount']}\nFiles: {result['fileCount']}\nThumbnails: {result['thumbnailCount']}"
                if result.get('outputZip'):
                    msg += f"\nZip: {result['outputZip']}"
                self.after(0, lambda: messagebox.showinfo('完了', msg))
                self.after(0, lambda: self.status.set(f"完了: {result['outputDir']}"))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror('作成エラー', str(e)))
                self.after(0, lambda: self.status.set(f'エラー: {e}'))
        threading.Thread(target=worker, daemon=True).start()


def main():
    app = KonoAssetBulkImporter()
    app.mainloop()

if __name__ == '__main__':
    main()
