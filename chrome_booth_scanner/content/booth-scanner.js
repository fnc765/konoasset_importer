(() => {
  if (globalThis.__BOOTH_KONOASSET_SCANNER_INSTALLED__) return;
  globalThis.__BOOTH_KONOASSET_SCANNER_INSTALLED__ = true;

  const { parseBoothItemId, normalizeBoothItemUrl, formatTimestamp } = globalThis.BoothKonoAssetFormat;

  function textOf(el) { return el ? (el.textContent || '').replace(/\s+/g, ' ').trim() : ''; }
  function absUrl(href) { try { return new URL(href || '', location.href).href.split('#')[0]; } catch (_) { return href || ''; } }
  function looksLikeFileName(text) {
    if (!text) return false;
    if (/ダウンロード|download|購入|カート|BOOTH|利用規約|注文番号/i.test(text)) return false;
    if (/\.(zip|unitypackage|rar|7z|blend|fbx|tar\.gz|pdf|txt)$/i.test(text)) return true;
    return text.length >= 3 && text.length <= 220;
  }
  function getDownloadButtons(root = document) {
    return Array.from(root.querySelectorAll(
      '.js-download-button[data-href*="booth.pm/downloadables/"], a[href*="booth.pm/downloadables/"], button[data-href*="booth.pm/downloadables/"]'
    ));
  }
  function closestCandidates(button) {
    return [
      button.closest('.mt-16'),
      button.closest('li'),
      button.closest('[class*="download"]'),
      button.parentElement,
      button.closest('[class*="item"]')
    ].filter(Boolean);
  }
  function findFileName(button) {
    const selectors = [
      'div.min-w-0.break-words.whitespace-pre-line > div.text-14',
      '.min-w-0 .text-14',
      '.text-14',
      'b',
      '[class*="filename"]',
      '[class*="file-name"]'
    ];
    for (const container of closestCandidates(button)) {
      for (const selector of selectors) {
        const txt = textOf(container.querySelector(selector));
        if (looksLikeFileName(txt)) return txt;
      }
      const near = textOf(container);
      const m = near.match(/[\w\-.\[\]()（）【】ぁ-んァ-ヶ一-龠ー]+\.(?:zip|unitypackage|rar|7z|blend|fbx|tar\.gz|pdf|txt)/i);
      if (m) return m[0];
    }
    return '';
  }
  function findProductInfo(button) {
    const containers = [
      button.closest('.mb-16.bg-white.p-16'),
      button.closest('.sheet'),
      button.closest('[class*="item"]'),
      document
    ].filter(Boolean);
    let title = '';
    let productUrl = '';
    let shopName = '';
    let shopUrl = '';
    let imageUrl = '';
    for (const container of containers) {
      const link = container.querySelector('a[href*="/items/"]');
      if (link) {
        productUrl = absUrl(link.href || link.getAttribute('href'));
        const linkText = textOf(link);
        if (linkText && !/items\/\d+/.test(linkText)) title = linkText;
      }
      const titleEl = container.querySelector('h1, h2, .font-bold.text-16.break-all, b a[href*="/items/"], [class*="title"]');
      const titleText = textOf(titleEl);
      if (titleText && !/ダウンロード|download/i.test(titleText)) title = titleText;
      const shopLink = container.querySelector('a[href*=".booth.pm"]:not([href*="/items/"])');
      if (shopLink) { shopUrl = absUrl(shopLink.href); shopName = textOf(shopLink); }
      const img = container.querySelector('img[src], img[data-src]');
      if (img) imageUrl = absUrl(img.getAttribute('src') || img.getAttribute('data-src') || '');
      if (productUrl || title) break;
    }
    if (!productUrl) {
      const id = parseBoothItemId(location.href);
      if (id) productUrl = normalizeBoothItemUrl(location.href);
    }
    if (!title) {
      const og = document.querySelector('meta[property="og:title"], meta[name="twitter:title"]');
      title = (og?.content || document.title || '').replace(/\s*-\s*BOOTH\s*$/i, '').trim();
    }
    if (!imageUrl) {
      const ogImage = document.querySelector('meta[property="og:image"], meta[name="twitter:image"]');
      imageUrl = ogImage?.content || '';
    }
    const boothItemId = parseBoothItemId(productUrl || location.href);
    return { boothItemId, productTitle: title, productUrl: normalizeBoothItemUrl(productUrl || boothItemId), shopName, shopUrl, imageUrl };
  }
  function scanBoothPage(root = document) {
    const scannedAt = formatTimestamp(new Date());
    const seen = new Set();
    const entries = [];
    for (const button of getDownloadButtons(root)) {
      const fileName = findFileName(button);
      const info = findProductInfo(button);
      if (!info.boothItemId || !fileName) continue;
      const key = `${info.boothItemId}\n${fileName}`;
      if (seen.has(key)) continue;
      seen.add(key);
      entries.push({ ...info, fileName, source: location.href.includes('/orders/') ? 'order' : location.href.includes('/library') ? 'library' : 'item_page', scannedAt });
    }
    return entries;
  }
  async function autoScrollAndScan() {
    const collected = new Map();
    let lastHeight = -1;
    let stableCount = 0;
    window.scrollTo({ top: 0, behavior: 'auto' });
    await new Promise((r) => setTimeout(r, 400));
    for (let i = 0; i < 60; i += 1) {
      for (const entry of scanBoothPage(document)) collected.set(`${entry.boothItemId}\n${entry.fileName}`, entry);
      window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
      await new Promise((r) => setTimeout(r, 800));
      const height = document.body.scrollHeight;
      if (height === lastHeight) stableCount += 1; else stableCount = 0;
      lastHeight = height;
      if (stableCount >= 3) break;
    }
    return Array.from(collected.values());
  }
  function installInlineButton() {
    if (document.getElementById('booth-konoasset-scan-button')) return;
    const isTarget = location.href.includes('accounts.booth.pm/library') || location.href.includes('accounts.booth.pm/orders/') || /\/items\/\d+/.test(location.href);
    if (!isTarget) return;
    const btn = document.createElement('button');
    btn.id = 'booth-konoasset-scan-button';
    btn.textContent = 'BOOTH scan';
    Object.assign(btn.style, {
      position: 'fixed', right: '16px', bottom: '16px', zIndex: 2147483647,
      padding: '10px 14px', border: '0', borderRadius: '999px', background: '#334155', color: '#fff',
      fontSize: '13px', fontWeight: '700', boxShadow: '0 4px 14px rgba(0,0,0,.22)', cursor: 'pointer'
    });
    btn.addEventListener('click', async () => {
      btn.disabled = true; btn.textContent = 'scanning...';
      try {
        const entries = location.href.includes('/library') ? await autoScrollAndScan() : scanBoothPage(document);
        const res = await chrome.runtime.sendMessage({ type: 'SAVE_SCAN_RESULTS', entries });
        if (res?.error) throw new Error(res.error);
        btn.textContent = `${entries.length} found / ${res.total} saved`;
      } catch (e) {
        console.error(e); btn.textContent = `error: ${String(e.message || e).slice(0, 40)}`;
      } finally {
        setTimeout(() => { btn.disabled = false; btn.textContent = 'BOOTH scan'; }, 2500);
      }
    });
    document.documentElement.appendChild(btn);
  }
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === 'SCAN_CURRENT_PAGE') { sendResponse({ entries: scanBoothPage(document) }); return true; }
    if (message?.type === 'AUTOSCROLL_SCAN_CURRENT_PAGE') {
      autoScrollAndScan().then((entries) => sendResponse({ entries })).catch((error) => sendResponse({ error: String(error) })); return true;
    }
    return undefined;
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', installInlineButton); else installInlineButton();
  globalThis.BoothKonoAssetScanner = { scanBoothPage, autoScrollAndScan };
})();
