"""The needs-you page remains reachable independently of its badge count."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required for navigation checks')
class NeedsNavigationTests(unittest.TestCase):
    def test_page_entry_survives_empty_pending_and_failed_refreshes(self):
        script = r'''
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[1], 'utf8').replace(/import\('\/static\/archive-model\.js\?v=\d+'\)/,'Promise.resolve(archiveModel)');
const modelSource=fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'archive-model.js'),'utf8');
const archiveModel=vm.runInNewContext(modelSource.replaceAll('export ','')+';({channelLabel,channelButtons,filterContacts})',{URL});
// A small DOM boundary: run the complete shell script with controlled API responses.
class Element {
  constructor() {
    this.hidden = false; this.dataset = {}; this.value = ''; this.textContent = '';
    this.nodes = new Map();
    this.classList = {add() {}, remove() {}, toggle() {}, contains() {return false;}};
  }
  set innerHTML(html) {
    this.html = html;
    for (const tag of html.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)) {
      const node = this.querySelector('#' + tag[1]);
      node.hidden = /\shidden(?:[\s=>]|$)/.test(tag[0]);
      const href = tag[0].match(/\bhref="([^"]+)"/);
      if (href) node.href = href[1];
    }
  }
  get innerHTML() {return this.html || '';}
  querySelector(selector) {
    if (!this.nodes.has(selector)) this.nodes.set(selector, new Element());
    return this.nodes.get(selector);
  }
  setAttribute() {} addEventListener() {} prepend() {} append() {}
}
async function check(responses) {
  const body = new Element(); body.dataset.view = 'rules';
  const elements = [], intervals = new Map();let timerId=0;
  let release, index = 0;
  const pending = new Promise(resolve => release = resolve);
  const document = {body, documentElement: new Element(), referrer: '', hidden: false,
    createElement() {const el = new Element(); elements.push(el); return el;},
    querySelector() {return null;}, addEventListener() {}};
  const window = {addEventListener() {}}; window.parent = window;
  const context = {window, document, archiveModel, AbortController, queueMicrotask,
    navigator: {platform: 'Mac'}, URL, URLSearchParams,
    location: {pathname: '/rules', search: '', hash: '', assign() {}},
    localStorage: {getItem() {return null;}}, requestAnimationFrame() {},
    setInterval(fn, delay) {const id=++timerId;intervals.set(id,{fn,delay});return id;}, clearInterval(id) {intervals.delete(id);}, setTimeout() {}, clearTimeout() {},
    fetch: async path => {
      if (path !== '/api/status') return {ok:true,json:async()=>({})};
      if (!index) await pending;
      const data = responses[index++];
      return {ok: true, json: async () => ({overview:data instanceof Error?undefined:data,errors:data instanceof Error?{overview:data.message}:{},
        duty:{config:{on:false},conversations:[{key:'Custom:alice',recipient:'alice',channel:'客户自建社区'},
          {key:'Other:bob',recipient:'bob',url:'https://messages.unfamiliar.example/inbox'},
          ...Array.from({length:24},(_,i)=>({key:'Custom:'+i,recipient:'person'+i,channel:'客户自建社区'}))]},
        chats:{items:[{id:'user-chat',title:'User initiated',status:'done',updated:1},
          {id:'duty-error',title:'Internal failed scan',status:'error',updated:1,unattended:true},
          {id:'duty-handoff',title:'Internal verification',status:'waiting',updated:1,unattended:true,browser_handoff:true}]}
      })};
    },
  };
  vm.runInNewContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'client.js'),'utf8'),context);
  vm.runInNewContext(source, context);
  const rail = elements.find(el => el.className === 'ui-rail');
  const entry = rail.querySelector('#rail-needs'), badge = rail.querySelector('#rail-needs-count');
  assert.equal(entry.href, '/overview');
  assert.equal(entry.hidden, false, 'Page must be reachable before the API responds');
  const flush = () => new Promise(resolve => setImmediate(resolve));
  release(); await flush();
  assert.ok(rail.querySelector('#rail-tasks').innerHTML.includes('User initiated'));
  assert.ok(!rail.querySelector('#rail-tasks').innerHTML.includes('Internal failed scan'));
  assert.ok(!rail.querySelector('#rail-tasks').innerHTML.includes('Internal verification'));
  const archives=rail.querySelector('#rail-archives').innerHTML;
  assert.ok(archives.includes('客户自建社区'));
  assert.ok(archives.includes('messages.unfamiliar.example'));
  assert.ok(!archives.includes('@person23'),'Sidebar holds recent contacts; older ones live in the full directory');
  assert.equal((archives.match(/class="ui-archive"/g)||[]).length,8);
  assert.ok(archives.includes('更多'));
  assert.ok(!archives.includes('查看全部档案'), 'The full directory lives behind 更多');
  assert.equal(entry.hidden, false, 'Initial count or failure must not hide page');
  for (let i = 0; i < responses.length; i++) {
    if (i) {[...intervals.values()][0].fn(); await flush();}
    assert.equal(entry.hidden, false, 'Polling must never remove the page entry');
    const data = responses[i];
    if (!(data instanceof Error)) {
      const n = data.metrics?.needsHuman ?? data.handoffs.length;
      assert.equal(badge.hidden, n === 0, 'Only the count badge hides when empty');
      assert.equal(String(badge.textContent), n ? String(n) : '');
    }
  }
}
(async () => {
  await check([{metrics: {needsHuman: 0}, handoffs: []},
               {metrics: {needsHuman: 2}, handoffs: [{}, {}]},
               {metrics: {needsHuman: 0}, handoffs: []}, new Error('offline')]);
  await check([new Error('offline'), {handoffs: [{}]}, {handoffs: []}]);
})().catch(error => {console.error(error); process.exitCode = 1;});
'''
        source = Path(__file__).parents[1] / 'static' / 'ui.js'
        result = subprocess.run([shutil.which('node'), '-e', script, str(source)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
