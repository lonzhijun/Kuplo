// Browser regression helpers. Invoke from ego-browser nodejs with a managed Page.
// Requires an already-running local console; does not change backend data.
export async function checkStatusIdentity(page, base) {
  await page.goto(base + '/autopilot');
  await page.waitForFunction(() => document.querySelector('#app-content iframe:not(.app-frame-pending)')?.contentDocument.querySelector('#desks img'));
  await page.evaluate(() => {
    const w = document.querySelector('.app-frame:not(.app-frame-pending)').contentWindow, doc = w.document;
    w.identityProbe = {desk:doc.querySelector('#desks img'),lead:doc.querySelector('#lead img'),handled:null};
    const original = window.fetch;
    window.statusProbeFetch = original;
    window.fetch = async (...args) => {
      const response = await original(...args);
      if (args[0] !== '/api/status') return response;
      const data = await response.json(); data.duty.handled += 1; w.identityProbe.handled = data.duty.handled;
      return new Response(JSON.stringify(data), {status:200,headers:{'Content-Type':'application/json'}});
    };
  });
  await page.waitForFunction(() => {
    const w = document.querySelector('.app-frame:not(.app-frame-pending)').contentWindow;
    return w.identityProbe.handled !== null && w.document.querySelector('#lead dd').textContent === String(w.identityProbe.handled);
  });
  const kept = await page.evaluate(() => {
    const w = document.querySelector('.app-frame:not(.app-frame-pending)').contentWindow;
    window.fetch = window.statusProbeFetch; delete window.statusProbeFetch;
    return {desk:w.identityProbe.desk === w.document.querySelector('#desks img'),lead:w.identityProbe.lead === w.document.querySelector('#lead img'),coffee:!!w.document.querySelector('img[src*="coffee"]')};
  });
  if (!kept.desk || !kept.lead || kept.coffee) throw Error('Status identity regression: ' + JSON.stringify(kept));
  return kept;
}

export async function checkDossierStartup(page, base) {
  await page.goto(base + '/dossier');
  await page.waitForFunction(() => !!document.querySelector('#dossier-count')?.textContent);
  const loaded = await page.evaluate(() => typeof window.creatoropsClient?.request === 'function'
    && typeof window.creatoropsRefreshNeeds === 'function' && !!window.creatoropsHandoff);
  if (!loaded) throw Error('Dossier status and handoff controls did not initialize');
  return {dossierRuntime: true};
}

export async function checkShellNavigation(page, base) {
  await page.goto(base + '/rules');
  await page.waitForFunction(() => !!document.querySelector('.app-frame:not(.app-frame-pending)'));
  await page.evaluate(() => window.shellProbe = {rail:document.querySelector('.ui-rail'),origin:performance.timeOrigin});
  await page.click('[data-tab="manual"]');
  await page.waitForFunction(() => location.hash === '#manual');
  await page.click('.ui-task >> nth=0');
  await page.waitForFunction(() => location.pathname === '/' && location.hash.startsWith('#chat=') && !document.querySelector('.app-frame-pending'));
  await page.evaluate(() => history.back());
  await page.waitForFunction(() => location.pathname === '/rules' && location.hash === '#manual' && !document.querySelector('.app-frame-pending'));
  await page.click('loc=href:/autopilot');
  await page.waitForFunction(() => location.pathname === '/autopilot' && !document.querySelector('.app-frame-pending'));
  await page.evaluate(() => history.back());
  await page.waitForFunction(() => location.pathname === '/rules' && !document.querySelector('.app-frame-pending'));
  const kept = await page.evaluate(() => ({rail:window.shellProbe.rail === document.querySelector('.ui-rail'),document:window.shellProbe.origin === performance.timeOrigin,manual:document.querySelector('.app-frame').contentDocument.querySelector('[data-tab="manual"]').getAttribute('aria-pressed') === 'true'}));
  if (!kept.rail || !kept.document || !kept.manual) throw Error('Shell navigation regression: ' + JSON.stringify(kept));
  return kept;
}
