const statusEl = document.getElementById('status');
const itemCountEl = document.getElementById('item-count');
const fileCountEl = document.getElementById('file-count');
const itemsEl = document.getElementById('items');

function setStatus(text, isError = false) { statusEl.textContent = text || ''; statusEl.style.color = isError ? '#b91c1c' : '#0369a1'; }
function isSupportedBoothUrl(url) { return /https:\/\/(accounts\.booth\.pm|booth\.pm|[^/]+\.booth\.pm)\//.test(url || ''); }
function isMissingReceiverError(error) { return /Receiving end does not exist|Could not establish connection|Extension context invalidated|The message port closed/i.test(String(error?.message || error || '')); }
async function getActiveTab() { const tabs = await chrome.tabs.query({ active: true, currentWindow: true }); return tabs[0]; }
async function injectScanner(tabId) { await chrome.scripting.executeScript({ target: { tabId }, files: ['lib/booth-format.js', 'content/booth-scanner.js'] }); }
async function sendToActiveTab(type) {
  const tab = await getActiveTab();
  if (!tab?.id) throw new Error('アクティブタブを取得できませんでした。');
  if (!isSupportedBoothUrl(tab.url || '')) throw new Error('BOOTHのライブラリ・注文詳細・商品ページで実行してください。');
  try { return await chrome.tabs.sendMessage(tab.id, { type }); }
  catch (error) {
    if (!isMissingReceiverError(error)) throw error;
    await injectScanner(tab.id);
    await new Promise((r) => setTimeout(r, 120));
    return await chrome.tabs.sendMessage(tab.id, { type });
  }
}
async function saveEntries(entries) {
  const res = await chrome.runtime.sendMessage({ type: 'SAVE_SCAN_RESULTS', entries });
  if (res?.error) throw new Error(res.error);
  return res;
}
async function scan(autoScroll) {
  setStatus(autoScroll ? 'スクロールスキャン中...' : '現在ページをスキャン中...');
  const res = await sendToActiveTab(autoScroll ? 'AUTOSCROLL_SCAN_CURRENT_PAGE' : 'SCAN_CURRENT_PAGE');
  if (res?.error) throw new Error(res.error);
  const saved = await saveEntries(res.entries || []);
  await render();
  setStatus(`${(res.entries || []).length}件検出、保存済み ${saved.total} ファイル`);
}
async function render() {
  const res = await chrome.runtime.sendMessage({ type: 'GET_HISTORY' });
  if (res?.error) throw new Error(res.error);
  const data = res.exportData || { items: [], itemCount: 0, fileCount: 0 };
  itemCountEl.textContent = String(data.itemCount || 0);
  fileCountEl.textContent = String(data.fileCount || 0);
  itemsEl.innerHTML = '';
  for (const item of (data.items || []).slice(0, 50)) {
    const div = document.createElement('div');
    div.className = 'item';
    div.innerHTML = '<div class="title"></div><div class="meta"></div><div class="meta"></div>';
    div.children[0].textContent = item.productTitle || '(no title)';
    div.children[1].textContent = `${item.boothItemId} / ${item.files?.length || 0} files`;
    div.children[2].textContent = item.productUrl || '';
    itemsEl.appendChild(div);
  }
}
document.getElementById('scan-current').addEventListener('click', () => scan(false).catch((e) => setStatus(String(e.message || e), true)));
document.getElementById('scan-scroll').addEventListener('click', () => scan(true).catch((e) => setStatus(String(e.message || e), true)));
document.getElementById('export-json').addEventListener('click', async () => {
  try { const res = await chrome.runtime.sendMessage({ type: 'EXPORT_JSON' }); if (res?.error) throw new Error(res.error); setStatus(`${res.count}商品 / ${res.fileCount}ファイルを出力しました。`); }
  catch (e) { setStatus(String(e.message || e), true); }
});
document.getElementById('clear').addEventListener('click', async () => {
  if (!confirm('保存済み履歴を削除しますか？')) return;
  await chrome.runtime.sendMessage({ type: 'CLEAR_HISTORY' });
  await render(); setStatus('削除しました。');
});
render().catch((e) => setStatus(String(e.message || e), true));
