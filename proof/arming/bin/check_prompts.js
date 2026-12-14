const { chromium } = require('playwright'); const path = require('path');
(async () => {
  const b = await chromium.launch();
  for (const [name, vw, dsf] of [['d', 1280, 1], ['m', 390, 2]]) {
    const ctx = await b.newContext({ viewport: { width: vw, height: 900 }, deviceScaleFactor: dsf }); const p = await ctx.newPage(); const errs = [];
    p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
    await p.goto('file://' + path.resolve(process.argv[2])); await p.waitForTimeout(2000);
    const info = await p.evaluate(() => ({ overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth, imgs: document.images.length, broken: [...document.images].filter(i => !i.naturalWidth).length, player: !!document.querySelector('#player .ap-player') }));
    console.log(name, JSON.stringify(info), 'errors:', errs.length ? errs.slice(0, 2) : 'none');
    await p.locator('#prompts').screenshot({ path: path.join(process.argv[3], name + '-prompts.png') });
    await ctx.close();
  }
  await b.close();
})();
