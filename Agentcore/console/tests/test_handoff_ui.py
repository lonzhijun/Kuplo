from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'),'Node required')
class HandoffUITests(unittest.TestCase):
    def test_resolution_actions_never_navigate_between_pending_lists(self):
        script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const notifications=[],requests=[],setup=[];
const window={addEventListener(){},creatoropsNotify:t=>notifications.push(t),creatoropsOpen:()=>{throw Error('Cannot fall back to list navigation')},creatoropsOnboarding:{open:async s=>setup.push(s)}};
let fail=false;
const context={window,document:{addEventListener(){}},AbortSignal,AbortController,setTimeout,clearTimeout,fetch:async(path,options)=>{requests.push({path,body:JSON.parse(options.body)});return {ok:!fail,json:async()=>fail?{error:'交接已变化'}:{kind:JSON.parse(options.body).kind,onboarding:JSON.parse(options.body).task_id==='inbox-setup:one'}};}};
vm.runInNewContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'client.js'),'utf8'),context);
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),context);
(async()=>{
 const manual=window.creatoropsHandoff.controls({kind:'browser_control',task_id:'manual-takeover'});
 assert.match(manual,/交还助手/);assert.doesNotMatch(manual,/去验证/);
 const lost=window.creatoropsHandoff.controls({kind:'browser_verification',chat_id:'one',task_id:'verify'});
 assert.match(lost,/查看原任务/);assert.doesNotMatch(lost,/data-handoff=/,'Missing targets must not offer a verification success path');
 await window.creatoropsHandoff.open({kind:'browser_verification',chat_id:null,task_id:'inbox-setup:one'});
 assert.equal(requests[0].path,'/api/handoffs/open');assert.equal(requests[0].body.task_id,'inbox-setup:one');assert.equal(setup[0].step,'inbox');
 await window.creatoropsHandoff.open({kind:'autopilot',id:'alice'});assert.equal(requests[1].body.id,'alice');
 const longReply='Hello from the other side '.repeat(12);
 const pending=window.creatoropsHandoff.controls({kind:'autopilot',id:'pending',requires_check:true,recipient:'攀攀',send_checks:[{id:'job-1',reply:longReply},{id:'job-2',reply:'second message'}]});
 assert.match(pending,/这条发出去了吗/);
 assert.match(pending,/data-check-job="job-1" data-check-outcome="sent"/);
 assert.match(pending,/data-check-job="job-1" data-check-outcome="not_sent"/);
 assert.match(pending,/还有 1 条/);
 assert.equal((pending.match(/handoff-primary/g)||[]).length,1,'One primary answer per question');
 assert.ok(!pending.includes(longReply.slice(0,130)),'Long messages are shortened in the row');
 const draft=window.creatoropsHandoff.controls({kind:'autopilot',id:'bob',job:'job-9',question:'几点开门？',draft:'九点',url:'https://example.com/t/1'});
 assert.equal((draft.match(/<button/g)||[]).length-(draft.match(/<button[^>]*menu-item/g)||[]).length,2,'Two visible buttons: confirm and skip');
 assert.match(draft,/确认回复/);assert.match(draft,/不用回/);
 fail=true;await assert.rejects(()=>window.creatoropsHandoff.open({kind:'browser_verification',task_id:'gone'}),/交接已变化/);
 assert.equal(notifications.at(-1),'交接已变化');
})().catch(e=>{console.error(e);process.exitCode=1});
'''
        result=subprocess.run([shutil.which('node'),'-e',script,str(Path(__file__).parents[1]/'static/handoff-actions.js')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
