importScripts('lib/booth-format.js');

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    if (message?.type === 'SAVE_SCAN_RESULTS') {
      const old = (await chrome.storage.local.get(['entries'])).entries || [];
      const entries = globalThis.BoothKonoAssetFormat.mergeEntries(old, message.entries || []);
      await chrome.storage.local.set({ entries });
      sendResponse({ total: entries.length, added: (message.entries || []).length });
      return;
    }
    if (message?.type === 'GET_HISTORY') {
      const entries = (await chrome.storage.local.get(['entries'])).entries || [];
      sendResponse({ entries, exportData: globalThis.BoothKonoAssetFormat.buildExport(entries) });
      return;
    }
    if (message?.type === 'CLEAR_HISTORY') {
      await chrome.storage.local.set({ entries: [] });
      sendResponse({ ok: true });
      return;
    }
    if (message?.type === 'EXPORT_JSON') {
      const entries = (await chrome.storage.local.get(['entries'])).entries || [];
      const data = globalThis.BoothKonoAssetFormat.buildExport(entries);
      // Manifest V3 の Service Worker では URL.createObjectURL が使えない環境があるため、
      // Blob URL ではなく data URL を chrome.downloads.download に渡す。
      const url = globalThis.BoothKonoAssetFormat.buildJsonDataUrl(data);
      await chrome.downloads.download({ url, filename: `booth-scan-${new Date().toISOString().slice(0, 10)}.json`, saveAs: true });
      sendResponse({ count: data.itemCount, fileCount: data.fileCount });
      return;
    }
  })().catch((e) => sendResponse({ error: String(e.message || e) }));
  return true;
});
