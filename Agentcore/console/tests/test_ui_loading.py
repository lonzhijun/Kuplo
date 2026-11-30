"""Duty page polling recovers from render failures and keeps requests bounded."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required for client loading checks')
class DutyLoadingTests(unittest.TestCase):
    def run_scenario(self, mode):
        script = r'''
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const mode = process.argv[2], nodes = new Map(), intervals = [], listeners={},postPaths=[];
let failRender = mode === 'render', requests = 0, release;
class Element {
  constructor(key) {this.key = key; this.dataset = {}; this.workers = {}; this.hidden = false; this.style = {setProperty() {}};}
  set innerHTML(value) {
    if (this.key === '#lead' && failRender) {failRender = false; throw Error('temporary render failure');}
    this.html = value;
  }
  get innerHTML() {return this.html || '';}
  querySelector(key) {return element(this.key + ' ' + key);}
  setAttribute() {} addEventListener() {}
}
function element(key) {if (!nodes.has(key)) nodes.set(key, new Element(key)); return nodes.get(key);}
const snapshot = {config: {on: false, channels: [{name: 'Inbox', enabled: true}]},
  status: 'off', lead: null, queue: [], desks: [{slot: 0, job: null}], handled: 0,
  counts: {active: 0, achieved: 0}, conversations: [], recent: [], activity: []};
const pending = new Promise(resolve => release = resolve);
const window = {addEventListener(type,fn) {listeners[type]=fn;},dispatchEvent(event){listeners[event.type]?.(event);}, creatoropsPatch(host, html) {host.innerHTML = html;}};
const context = {
  window, document: {querySelector: element, querySelectorAll: () => [], addEventListener() {}, hidden: false},
  location: {hash: ''}, URLSearchParams, Date, JSON, Event, AbortController, setTimeout: (fn, ms) => setTimeout(fn, ms === 12000 ? 5 : ms), clearTimeout,
  queueMicrotask, clearInterval() {}, setInterval(fn) {intervals.push(fn);},
  fetch: async (path, options) => {requests++;
    if(options?.method==='POST'){
      postPaths.push(path);
      if(path==='/api/autopilot/toggle'){snapshot.config.on=JSON.parse(options.body).on;snapshot.status='watching';}
      if(path==='/api/browser/take-control'){snapshot.config.on=false;snapshot.status='off';snapshot.browser_handoff={kind:'browser_control',task_id:'manual-takeover',chat_id:null};}
      if(path==='/api/browser/resume')snapshot.browser_handoff=null;
    }
    const own=JSON.parse(JSON.stringify(snapshot)); if (mode === 'pending'||mode==='mutation'&&requests===1) await pending;
    if (mode === 'stalled' && requests === 1) return {ok:true,json:()=>new Promise(()=>{})};
    if (mode === 'timeout' && requests === 1) await new Promise((resolve, reject) => options.signal.addEventListener('abort', () => reject(Object.assign(Error('aborted'), {name: 'AbortError'})), {once: true}));
    return {ok: true, json: async () => path==='/api/status'?{duty:own}:own};},
};
vm.runInNewContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]), 'client.js'), 'utf8'), context);
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), context);
if (mode === 'duplicate') {
  vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), context);
  assert.equal(intervals.length, 1, 'Late controller downloads must not duplicate polling');
}
const flush = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  if (mode === 'duplicate') {
    await flush();
    assert.match(element('#lead').innerHTML, /值班长下班了/);
  } else if(mode==='primary'){
    await flush();
    const click=async()=>{await element('#ap-toggle').onclick();await flush();};
    assert.equal(element('#ap-toggle b').textContent,'开始值班');
    await click();assert.equal(element('#ap-toggle b').textContent,'停止并接管');
    await click();assert.equal(postPaths.at(-1),'/api/browser/take-control','Stopping duty must revoke browser automation');
    assert.equal(element('#ap-toggle b').textContent,'开始值班');
    await click();assert.deepEqual(postPaths.slice(-2),['/api/browser/resume','/api/autopilot/toggle'],'Starting after manual takeover must hand back the browser');
    snapshot.browser_handoff={kind:'browser_control',task_id:'manual-takeover'};snapshot.status='paused';
    listeners['kuplo:handoff-changed']();await flush();
    assert.equal(element('#ap-toggle b').textContent,'交还助手');
    await click();assert.equal(postPaths.at(-1),'/api/browser/resume');
    assert.doesNotMatch(element('#lead').innerHTML,/data-browser-decision="resume"/,'The lead must not duplicate the header action');
  } else if(mode==='mutation'){
    snapshot.config.on=true;snapshot.status='watching';
    listeners['kuplo:handoff-changed']();
    assert.equal(requests,1,'Mutation refresh waits for the pending read');
    release();await flush();
    assert.equal(requests,2,'A decision must queue an immediate fresh read');
    assert.match(element('#lead').innerHTML,/在盯着收件箱/,'The old response must not restore the previous state');
  } else if (mode === 'pending') {
    intervals[0](); intervals[0]();
    assert.equal(requests, 1, 'Polling must not stack requests while a response is pending');
    release(); await flush();
  } else if (mode === 'timeout' || mode === 'stalled') {
    await new Promise(resolve => setTimeout(resolve, 20));
    assert.equal(element('#ap-load-error').hidden, false, 'Timeout must show a recoverable error');
    assert.equal(element('#ap-toggle').disabled, true, 'Do not toggle duty before status is known');
    await element('#ap-retry').onclick();
    assert.equal(element('#ap-load-error').hidden, true, 'Retry must recover after a timeout');
    assert.equal(element('#ap-toggle').disabled, false);
  } else {
    await flush();
    assert.equal(element('#lead').innerHTML, '', 'Fixture must fail the first render');
    intervals[0](); await flush();
    assert.match(element('#lead').innerHTML, /值班长下班了/, 'Same snapshot must retry after a failed render');
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
'''
        source = Path(__file__).parents[1] / 'static' / 'autopilot.js'
        result = subprocess.run([shutil.which('node'), '-e', script, str(source), mode],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_same_snapshot_retries_after_render_failure(self):
        self.run_scenario('render')

    def test_polling_does_not_overlap_pending_requests(self):
        self.run_scenario('pending')

    def test_decision_during_a_pending_poll_reads_fresh_state(self):
        self.run_scenario('mutation')

    def test_one_primary_button_starts_stops_and_returns_browser_control(self):
        self.run_scenario('primary')

    def test_timed_out_load_can_be_retried(self):
        self.run_scenario('timeout')

    def test_stalled_response_body_releases_loading_for_retry(self):
        self.run_scenario('stalled')

    def test_late_controller_download_does_not_start_another_poll(self):
        self.run_scenario('duplicate')
