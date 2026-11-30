"""Task status follows real state and each finished turn keeps its own receipt."""
from pathlib import Path
import subprocess
import shutil
import unittest

@unittest.skipUnless(shutil.which('node'),'Node required')
class TaskActivityTests(unittest.TestCase):
    def test_elapsed_estimate_and_per_turn_receipts(self):
        script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),window={};
if(fs.existsSync(process.argv[1]))vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window,Date,Math});
const api=window.creatoropsActivity||{describe:()=>({}),receipts:()=>[]};
const data={id:'x',status:'running',turn_id:'new',timing:{started_at:100},tools:[],messages:[{role:'user',text:'Hi'}],runs:[]};
let view=api.describe(data,112000);assert.equal(view.elapsed,12);assert.match(view.label,/想|琢磨|理/);
assert.match(view.estimate,/预计.*大致/,'Cold estimate must be labeled as approximate');
data.status='waiting';view=api.describe(data,112000);assert.match(view.label,/等你/);assert.equal(view.estimate,'');
data.status='running';data.browser_handoff=true;assert.match(api.describe(data,112000).label,/验证/);
data.browser_handoff=false;data.tools=[{name:'read',status:'running'}];assert.match(api.describe(data,112000).label,/读|资料/);
data.status='done';data.timing.total_ms=12400;assert.equal(api.describe(data,900000).elapsed,12);
data.messages=[{role:'user',text:'one'},{role:'assistant',text:'answer one'},{role:'user',text:'two'},{role:'assistant',text:'answer two'}];
data.runs=[{turn_id:'a',status:'done',message_end:2,timing:{total_ms:12400},tools:[{id:'a'}]},
 {turn_id:'b',status:'error',message_end:4,timing:{total_ms:2500},tools:[{id:'b'}]}];
const receipts=api.receipts(data);assert.equal(receipts.length,2);
assert.equal(receipts[0].after,1);assert.equal(receipts[1].after,3);
assert.equal(receipts[0].run.tools[0].id,'a');assert.equal(receipts[1].run.status,'error');
data.runs.forEach(r=>delete r.message_end);data.status='running';data.messages.push({role:'user',text:'three'});
assert.deepEqual(Array.from(api.receipts(data),r=>r.after),[1,3],'A new active turn cannot move legacy signatures');
data.status='done';data.browser_handoff=true;assert.match(api.describe(data).label,/验证/);assert.equal(api.describe(data).animated,false);
'''
        p=Path(__file__).parents[1]/'static'/'task-activity.js'
        r=subprocess.run([shutil.which('node'),'-e',script,str(p)],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
