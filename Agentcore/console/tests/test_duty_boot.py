"""The duty board recovers even when its controller never starts downloading."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required for client loading checks')
class DutyBootTests(unittest.TestCase):
    def test_failed_or_stalled_controller_download_recovers(self):
        html = (Path(__file__).parents[1] / 'static' / 'autopilot.html').read_text()
        scripts = re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>', html, re.S)
        boot = '\n'.join(scripts)
        script = r'''
const vm = require('node:vm'), assert = require('node:assert/strict');
const boot = process.argv[1];
for (const mode of ['error', 'stalled', 'manual']) {
  const nodes = new Map(), timers = new Map(), downloads = [];
  let serial = 0;
  const node = key => {
    if (!nodes.has(key)) nodes.set(key, {hidden: key === '#ap-load-error', disabled: true, textContent: ''});
    return nodes.get(key);
  };
  const window = {};
  const context = {
    window,
    document: {
      querySelector: node,
      createElement: () => ({remove() {}}),
      body: {append(script) {downloads.push(script);}},
    },
    setTimeout(fn, delay) {timers.set(++serial, {fn, delay}); return serial;},
    clearTimeout(id) {timers.delete(id);},
  };
  vm.runInNewContext(boot, context);
  const nextTimer = () => {
    const entry = [...timers].sort((a,b) => a[1].delay-b[1].delay)[0];
    assert.ok(entry, 'A stalled startup needs a recovery deadline');
    timers.delete(entry[0]); entry[1].fn();
  };
  const finishDependency = () => {
    const script = downloads.at(-1);
    if (script?.src.includes('dom-patch.js')) {window.creatoropsPatch = () => {}; script.onload();}
  };
  finishDependency();
  assert.ok(downloads.at(-1)?.src.includes('autopilot.js'), 'The page must start its controller');
  const first = downloads.at(-1);
  if (mode === 'error' || mode === 'manual') first.onerror(); else nextTimer();
  assert.equal(node('#ap-loading').hidden, true);
  assert.equal(node('#ap-load-error').hidden, false, 'Startup failures must expose recovery');
  assert.equal(node('#ap-toggle').disabled, true); // Bootstrap must not enable unknown duty controls.
  if (mode === 'manual') node('#ap-retry').onclick(); else nextTimer();
  finishDependency();
  const recovered = downloads.at(-1);
  assert.notEqual(recovered, first, 'A failed download must be attempted again');
  window.creatoropsDutyLoaded = true;
  recovered.onload();
  assert.equal(node('#ap-load-error').hidden, true);
  first.onerror(); // Late callbacks from failed attempts must not undo recovery.
  assert.equal(node('#ap-load-error').hidden, true);
  assert.equal(timers.size, 0, 'Successful startup must stop bootstrap retries');
}
'''
        result = subprocess.run([shutil.which('node'), '-e', script, boot],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
