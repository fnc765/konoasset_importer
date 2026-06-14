(() => {
  const ROOT = typeof globalThis !== 'undefined' ? globalThis : window;

  function pad2(n) { return String(n).padStart(2, '0'); }
  function formatTimestamp(date = new Date()) {
    return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`;
  }
  function parseBoothItemId(urlOrText) {
    const text = String(urlOrText || '');
    const match = text.match(/\/items\/(\d+)/);
    return match ? match[1] : '';
  }
  function normalizeBoothItemUrl(urlOrId) {
    const text = String(urlOrId || '').trim();
    const id = /^\d+$/.test(text) ? text : parseBoothItemId(text);
    if (!id) return text;
    try {
      if (/^https?:\/\//.test(text)) {
        const url = new URL(text);
        if (/\/items\/\d+/.test(url.pathname)) return url.href.split('#')[0];
      }
    } catch (_) {}
    return `https://booth.pm/ja/items/${id}`;
  }
  function normalizeEntry(raw, now = new Date()) {
    const boothItemId = String(raw.boothItemId || raw.boothID || raw.boothId || parseBoothItemId(raw.productUrl || raw.url || '') || '').trim();
    return {
      boothItemId,
      productTitle: String(raw.productTitle || raw.title || '').trim(),
      productUrl: normalizeBoothItemUrl(raw.productUrl || raw.url || boothItemId),
      shopName: String(raw.shopName || '').trim(),
      shopUrl: String(raw.shopUrl || '').trim(),
      imageUrl: String(raw.imageUrl || raw.thumbnailUrl || raw.productImageUrl || '').trim(),
      fileName: String(raw.fileName || raw.filename || '').trim(),
      source: raw.source || 'scan',
      scannedAt: raw.scannedAt || formatTimestamp(now)
    };
  }
  function entryKey(entry) { return `${entry.boothItemId}\n${entry.fileName}`; }
  function mergeEntries(existing, added) {
    const map = new Map();
    [...(existing || []), ...(added || [])].forEach((raw) => {
      const e = normalizeEntry(raw);
      if (!e.boothItemId || !e.fileName) return;
      const key = entryKey(e);
      const old = map.get(key);
      map.set(key, old ? { ...old, ...Object.fromEntries(Object.entries(e).filter(([, v]) => v !== '')) } : e);
    });
    return Array.from(map.values()).sort((a, b) => Number(a.boothItemId) - Number(b.boothItemId) || a.fileName.localeCompare(b.fileName));
  }
  function groupEntries(entries) {
    const map = new Map();
    for (const raw of entries || []) {
      const e = normalizeEntry(raw);
      if (!e.boothItemId) continue;
      if (!map.has(e.boothItemId)) {
        map.set(e.boothItemId, {
          boothItemId: e.boothItemId,
          productTitle: e.productTitle,
          productUrl: e.productUrl,
          shopName: e.shopName,
          shopUrl: e.shopUrl,
          imageUrl: e.imageUrl,
          files: []
        });
      }
      const item = map.get(e.boothItemId);
      if (!item.productTitle && e.productTitle) item.productTitle = e.productTitle;
      if (!item.productUrl && e.productUrl) item.productUrl = e.productUrl;
      if (!item.shopName && e.shopName) item.shopName = e.shopName;
      if (!item.shopUrl && e.shopUrl) item.shopUrl = e.shopUrl;
      if (!item.imageUrl && e.imageUrl) item.imageUrl = e.imageUrl;
      if (e.fileName && !item.files.some((f) => f.fileName === e.fileName)) {
        item.files.push({ fileName: e.fileName, source: e.source, scannedAt: e.scannedAt });
      }
    }
    return Array.from(map.values()).sort((a, b) => Number(a.boothItemId) - Number(b.boothItemId));
  }
  function buildExport(entries) {
    return {
      schema: 'booth-konoasset-scan-v1',
      exportedAt: new Date().toISOString(),
      itemCount: groupEntries(entries).length,
      fileCount: (entries || []).length,
      items: groupEntries(entries)
    };
  }
  function buildJsonDataUrl(data) {
    const json = JSON.stringify(data, null, 2);
    return `data:application/json;charset=utf-8,${encodeURIComponent(json)}`;
  }
  const api = { formatTimestamp, parseBoothItemId, normalizeBoothItemUrl, normalizeEntry, mergeEntries, groupEntries, buildExport, buildJsonDataUrl };
  ROOT.BoothKonoAssetFormat = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
