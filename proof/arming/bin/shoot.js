// shoot.js <dir> — screenshot every <id>.html in dir to <id>.png at 2x, element #fig only.
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
(async () => {
  const dir = path.resolve(process.argv[2]); const only = process.argv[3];
  const b = await chromium.launch(); const ctx = await b.newContext({ deviceScaleFactor: 2, viewport: { width: 1500, height: 900 } });
  const p = await ctx.newPage();
  for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.html') && (!only || f.startsWith(only)))) {
    await p.goto('file://' + path.join(dir, f)); const el = await p.$('#fig');
    await el.screenshot({ path: path.join(dir, f.replace('.html', '.png')) }); console.log('shot', f);
  }
  await b.close();
})();
