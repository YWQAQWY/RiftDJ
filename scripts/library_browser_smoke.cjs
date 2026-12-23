const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.RIFTDJ_PLAYWRIGHT_PATH || 'playwright');

(async () => {
  const browser = await chromium.launch({executablePath: process.env.RIFTDJ_BROWSER || undefined, headless:true,args:['--no-sandbox']});
  const page = await browser.newPage({viewport:{width:1440,height:1000}});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => {if(m.type()==='error') errors.push(m.text());});
  const url = process.env.RIFTDJ_URL || 'http://127.0.0.1:8766';
  const output = path.resolve(__dirname,'../artifacts');
  try {
    await page.goto(url);
    await page.waitForFunction(() => !!state?.music_scenes);
    assert.equal(await page.locator('.scene-tab').count(),10);
    await page.locator('#demo-mode').click();
    await page.waitForFunction(() => state.mood === 'bp');
    const audio = fs.readFileSync(path.resolve(__dirname,'../music/draft.wav'));
    await page.locator('#audio-files').setInputFiles([
      {name:'我的 BP 曲.wav',mimeType:'audio/wav',buffer:audio},
      {name:'我的休整曲.wav',mimeType:'audio/wav',buffer:audio},
    ]);
    await page.waitForFunction(() => !document.querySelector('#import-done').disabled);
    assert.match(await page.locator('#import-progress').innerText(),/已导入 2 \/ 2/);
    await page.locator('#import-done').click();
    await page.waitForFunction(() => state.library.filter(t => t.custom).length === 2);
    const ids = await page.evaluate(() => state.library.filter(t=>t.custom).map(t=>t.id));
    assert.equal(await page.evaluate(() => state.playlists.bp.tracks.length),2);
    await page.locator('#play-button').click();
    await page.waitForFunction(() => player.track?.custom && player.context.state === 'running');
    assert.equal(await page.evaluate(() => state.decision.pool_source),'custom');
    // Assign a different playlist to a second scene using the visible controls.
    await page.getByRole('button',{name:'阵亡 / 休整',exact:true}).click();
    await page.locator(`.managed-track[data-id="${ids[1]}"] input[type=checkbox]`).check();
    await page.locator('#playlist-save').click();
    await page.waitForFunction(id => state.playlists.death?.tracks[0]===id,ids[1]);
    await page.getByRole('button',{name:'玩家阵亡',exact:true}).click();
    await page.waitForFunction(id => player.track?.id===id,ids[1]);
    await page.getByRole('button',{name:'BP / 英雄选择',exact:true}).click();
    assert.equal(await page.locator('.managed-track input:checked').count(),2);
    await page.reload();
    await page.waitForFunction(() => state?.library.filter(t=>t.custom).length===2);
    assert.equal(await page.locator('.managed-track input:checked').count(),2);
    assert.equal(await page.evaluate(() => state.playlists.death.tracks.length),1);
    const card = page.locator(`.managed-track[data-id="${ids[0]}"]`);
    await card.getByRole('button',{name:'编辑',exact:true}).click();
    await page.locator('#edit-title').fill('重命名后的 BP 配乐');
    await page.getByRole('button',{name:'保存曲目信息',exact:true}).click();
    await page.waitForFunction(id => state.library.find(t=>t.id===id)?.title==='重命名后的 BP 配乐',ids[0]);
    await card.getByRole('button',{name:'试听',exact:true}).click();
    await page.waitForFunction(() => !document.querySelector('#preview-audio').paused);
    await page.locator('#close-preview').click();
    await page.locator('#library-search').fill('重命名后的');
    assert.equal(await page.locator('.managed-track').count(),1);
    await page.locator('#library-search').fill('');
    await page.locator('#custom-only').check();
    assert.equal(await page.locator('.managed-track').count(),2);
    await page.locator('#custom-only').uncheck();
    await page.locator('#library-section').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'library-custom-desktop.png'),fullPage:false});
    for (const width of [390,768,1024,1440]) {
      await page.setViewportSize({width,height:1000});
      await page.waitForTimeout(100);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,`overflow at ${width}`);
      if(width===390) await page.screenshot({path:path.join(output,'library-custom-mobile.png'),fullPage:true});
    }
    // Removing both imported tracks also removes every scene membership.
    for (const id of ids) {
      await page.locator(`.managed-track[data-id="${id}"]`).getByRole('button',{name:'删除',exact:true}).click();
      await page.locator('#delete-confirm').click();
      await page.waitForFunction(id => !state.library.some(t=>t.id===id),id);
    }
    assert.equal(await page.evaluate(()=>state.playlists.bp.tracks.length),0);
    assert.equal(await page.evaluate(()=>state.playlists.death.tracks.length),0);
    await page.getByRole('button',{name:'英雄选择',exact:true}).click();
    await page.waitForFunction(()=>state.mood==='bp' && state.decision.pool_source==='fallback');
    await page.locator('#playlist-default').click();
    await page.waitForFunction(()=>state.playlists.bp.mode==='auto');
    assert.deepEqual(errors,[]);
    const report={ok:true,checks:['batch import Chinese filenames','scene-specific selection','shared tracks','refresh persistence','custom WebAudio playback','edit','preview','search and filter','delete and fallback','restore defaults','390/768/1024/1440 layouts'],browser:await browser.version()};
    fs.writeFileSync(path.join(output,'library-browser-tests.json'),JSON.stringify(report,null,2));
    console.log(JSON.stringify(report,null,2));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
