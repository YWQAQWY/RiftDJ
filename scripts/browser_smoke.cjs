// Optional developer verification. The application itself does not need Node.js.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.RIFTDJ_PLAYWRIGHT_PATH || 'playwright');

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.RIFTDJ_BROWSER || undefined,
    headless: true,
    args: ['--no-sandbox'],
  });
  const errors = [];
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  const base = process.env.RIFTDJ_URL || 'http://127.0.0.1:8765';
  const output = path.resolve(__dirname, '../artifacts');
  fs.mkdirSync(output, {recursive: true});
  try {
    await page.goto(base);
    await page.waitForFunction(() => !!state?.track);
    // This test switches its own local instance back to live before the demo.
    await page.locator('#live-mode').click();
    await page.waitForFunction(() => state.mode === 'live');
    assert.equal(await page.locator('#demo-controls').isVisible(), false);
    await page.screenshot({path: path.join(output, 'dashboard-live.png'), fullPage: true});
    await page.locator('#demo-mode').click();
    await page.waitForFunction(() => state.mode === 'demo' && state.mood === 'bp');
    assert.match(await page.locator('#source-badge').innerText(), /非真实对局/);
    await page.locator('#play-button').click();
    await page.waitForFunction(() => player.enabled && player.track?.id === 'draft' && player.nodes.size > 0);
    assert.equal(await page.evaluate(() => player.context.state), 'running');
    await page.screenshot({path: path.join(output, 'dashboard-demo.png'), fullPage: true});
    await page.getByRole('button', {name: '完成击杀', exact: true}).click();
    await page.waitForFunction(() => state.mood === 'triumph');
    await page.waitForFunction(() => player.track?.id === 'triumph', {timeout: 12000});
    await page.waitForTimeout(2800);
    assert.equal(await page.evaluate(() => player.nodes.size), 1, 'old audio decks must stop after crossfade');
    assert.equal(await page.evaluate(() => state.events.filter(e => e.title === '你完成击杀').length), 1);
    await page.getByRole('button', {name: '低血量', exact: true}).click();
    await page.waitForFunction(() => state.mood === 'danger' && player.track?.id === 'danger');
    await page.screenshot({path: path.join(output, 'dashboard-danger.png'), fullPage: true});
    await page.getByRole('button', {name: '玩家阵亡', exact: true}).click();
    await page.waitForFunction(() => state.mood === 'death' && player.track?.id === 'rest');
    await page.locator('#play-button').click();
    await page.waitForTimeout(500);
    assert.equal(await page.evaluate(() => player.nodes.size), 0);
    assert.equal(await page.evaluate(() => player.enabled), false);
    await page.locator('#settings-top').click();
    assert.equal(await page.locator('#settings').isVisible(), true);
    await page.locator('#close-settings').click();
    for (const width of [390, 768, 1024, 1440]) {
      await page.setViewportSize({width, height: 900});
      await page.waitForTimeout(100);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, `horizontal overflow at ${width}px`);
      if (width === 390) await page.screenshot({path: path.join(output, 'dashboard-mobile.png'), fullPage: true});
    }
    await page.locator('#live-mode').click();
    await page.waitForFunction(() => state.mode === 'live' && state.game_time === null);
    assert.equal(await page.locator('#demo-controls').isVisible(), false);
    assert.equal(await page.evaluate(() => state.events.some(e => e.title === '你完成击杀')), false);
    assert.deepEqual(errors, [], 'browser errors');
    const result = {ok: true, checks: ['live/demo separation', 'BP selection', 'WebAudio decoding and playback', 'kill response', 'crossfade cleanup', 'event deduplication', 'danger and death priority', 'pause cleanup', 'settings dialog', '390/768/1024/1440px layouts', 'mode reset'], browser: await browser.version()};
    fs.writeFileSync(path.join(output, 'browser-tests.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result, null, 2));
  } finally { await browser.close(); }
})().catch(e => {console.error(e);process.exitCode = 1;});
