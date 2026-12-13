// check_page.js <file> <outdir> — open the page at desktop and phone width, report errors, exercise the player.
const { chromium } = require('playwright'); const path = require('path');
(async () => {
  const file = path.resolve(process.argv[2]); const out = path.resolve(process.argv[3]);
  const b = await chromium.launch();
  for (const [name, vw, vh, dsf] of [['desktop', 1280, 900, 1], ['phone', 390, 800, 2]]) {
    const ctx = await b.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: dsf });
    const p = await ctx.newPage(); const errs = [];
    p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); p.on('pageerror', e => errs.push('pageerror: ' + e.message));
    await p.goto('file://' + file); await p.waitForTimeout(2500);
    const info = await p.evaluate(() => ({
      imgs: document.images.length, broken: [...document.images].filter(i => !i.complete || i.naturalWidth === 0).length,
      player: !!document.querySelector('#player .ap-player'), chapters: document.querySelectorAll('[data-marker]').length,
      overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth, height: document.documentElement.scrollHeight }));
    console.log(name, JSON.stringify(info), 'errors:', errs.length ? errs.slice(0, 3) : 'none');
    if (name === 'desktop') {
      await p.screenshot({ path: path.join(out, 'd-top.png') });
      await p.click('[data-marker="11"]'); await p.waitForTimeout(3500);
      const t = await p.evaluate(() => window.__player.getCurrentTime());
      console.log('after clicking chapter 11: player time', Math.round(await t), 's');
      await p.locator('#screencast').screenshot({ path: path.join(out, 'd-player.png') });
      await p.evaluate(() => window.__player.pause());
      for (const [i, sel] of [['mech', '.mech'], ['diagram', '.diagram'], ['opinion', '.opinion']]) await p.locator(sel).first().screenshot({ path: path.join(out, 'd-' + i + '.png') });
      const y = await p.evaluate(() => document.querySelector('table:not(.mech)').closest('section').getBoundingClientRect().top + scrollY);
      await p.evaluate(yy => scrollTo(0, yy), y); await p.screenshot({ path: path.join(out, 'd-checks.png') });
    } else {
      await p.screenshot({ path: path.join(out, 'm-top.png') });
      const y = await p.evaluate(() => document.querySelector('.shots').getBoundingClientRect().top + scrollY - 80);
      await p.evaluate(yy => scrollTo(0, yy), y); await p.screenshot({ path: path.join(out, 'm-shots.png') });
    }
    await ctx.close();
  }
  await b.close();
})();
