const test = require('node:test');
const assert = require('node:assert/strict');
const fmt = require('../lib/booth-format.js');

test('parse booth item id', () => {
  assert.equal(fmt.parseBoothItemId('https://booth.pm/ja/items/123'), '123');
  assert.equal(fmt.normalizeBoothItemUrl('123'), 'https://booth.pm/ja/items/123');
});

test('merge and group entries', () => {
  const merged = fmt.mergeEntries([], [
    { boothItemId: '1', productTitle: 'A', productUrl: 'https://booth.pm/ja/items/1', fileName: 'a.zip' },
    { boothID: '1', title: 'A', url: 'https://booth.pm/ja/items/1', filename: 'b.zip' },
    { boothID: '1', title: 'A', url: 'https://booth.pm/ja/items/1', filename: 'b.zip' }
  ]);
  assert.equal(merged.length, 2);
  const exp = fmt.buildExport(merged);
  assert.equal(exp.itemCount, 1);
  assert.equal(exp.fileCount, 2);
  assert.deepEqual(exp.items[0].files.map((f) => f.fileName).sort(), ['a.zip', 'b.zip']);
});


test('build json data url without blob url', () => {
  const url = fmt.buildJsonDataUrl({ hello: 'こんにちは', count: 2 });
  assert.ok(url.startsWith('data:application/json;charset=utf-8,'));
  const decoded = decodeURIComponent(url.split(',', 2)[1]);
  const parsed = JSON.parse(decoded);
  assert.deepEqual(parsed, { hello: 'こんにちは', count: 2 });
});
