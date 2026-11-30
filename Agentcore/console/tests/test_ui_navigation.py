"""Shell navigation must leave rules form clicks to their native controls."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required for client behavior checks')
class NavigationTests(unittest.TestCase):
    def test_rules_panels_do_not_cancel_form_clicks(self):
        script = r'''
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
let click;
const navigations = [];
const parent = {postMessage: message => navigations.push(message.view)};
const document = {
  body: {dataset: {view: 'rules'}, classList: {add() {}}},
  referrer: '',
  addEventListener: (type, handler) => { if (type === 'click') click = handler; },
};
const window = {parent};
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), {
  window, parent, document, URL, URLSearchParams,
  location: {search: '?parent=https://host.example', pathname: '/rules'},
});
function fire(panel, modifiers = {}) {
  const node = {dataset: {panel}};
  let cancelled = false;
  click({target: {closest: () => node}, ...modifiers,
    preventDefault() { cancelled = true; }});
  return cancelled;
}
for (const panel of ['goal', 'scenes', 'style', 'manual']) {
  assert.equal(fire(panel), false, `Native clicks inside ${panel} were cancelled`);
}
assert.deepEqual(navigations, []);
assert.equal(fire('library'), true);
assert.deepEqual(navigations, ['library']);
assert.equal(fire('library', {ctrlKey: true}), false);
assert.deepEqual(navigations, ['library']);
'''
        source = Path(__file__).parents[1] / 'static' / 'ui.js'
        result = subprocess.run([shutil.which('node'), '-e', script, str(source)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
