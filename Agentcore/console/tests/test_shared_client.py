"""Shell and page frames share reads without sharing their DOM lifetimes."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class SharedClientTests(unittest.TestCase):
    def test_shared_reads_refresh_races_errors_and_frame_disposal(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.existsSync(process.argv[1])?fs.readFileSync(process.argv[1],'utf8'):'';
const requests=[],timers=new Map();let timerId=0;
function frame(parent){
  const window=new EventTarget(),document=new EventTarget();document.hidden=false;
  window.parent=parent||window;
  vm.runInNewContext(source,{window,document,Event,AbortController,Date,JSON,Map,Set,Promise,queueMicrotask,
    fetch:(path,options)=>new Promise(resolve=>requests.push({path,options,resolve})),
    setTimeout:(fn,ms)=>setTimeout(fn,ms===12000?30:ms),clearTimeout,
    setInterval(fn,ms){const id=++timerId;timers.set(id,{fn,ms});return id;},
    clearInterval:id=>timers.delete(id),
  });
  return window;
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const reply=(request,data,ok=true)=>request.resolve({ok,json:async()=>data});
(async()=>{
  const shell=frame();
  assert.equal(typeof shell.creatoropsClient?.watch,'function','A shared state owner is required');
  const child=frame(shell),parentValues=[],childValues=[],errors=[];
  const first=shell.creatoropsClient.watch({interval:5000,next:d=>parentValues.push(d.on)});
  const second=child.creatoropsClient.watch({interval:2000,next:d=>{if(d.fail)throw Error('render failed');childValues.push(d.on);},error:e=>errors.push(e.message)});
  assert.equal(requests.length,1,'Frames must share an in-flight read');
  assert.equal(timers.size,1,'One endpoint owns one polling timer');
  assert.equal([...timers.values()][0].ms,2000,'The fastest subscriber controls the interval');
  const initial=requests.shift();
  first.refresh();second.refresh();
  reply(initial,{on:false});await flush();
  assert.deepEqual(parentValues,[],'A response predating a decision must never render');
  assert.equal(requests.length,1,'Concurrent invalidations coalesce into one fresh read');
  reply(requests.shift(),{on:true});await flush();
  assert.deepEqual(parentValues,[true]);assert.deepEqual(childValues,[true]);
  first.refresh();reply(requests.shift(),{on:false,fail:true});await flush();
  assert.equal(errors.at(-1),'render failed');assert.deepEqual(parentValues,[true,false],'One failed renderer must not break its siblings');
  [...timers.values()][0].fn();reply(requests.shift(),{on:false});await flush();
  assert.deepEqual(childValues,[true,false],'A failed render must recover on the next poll');
  child.dispatchEvent(Object.assign(new Event('pagehide'),{persisted:true}));
  assert.equal([...timers.values()][0].ms,2000,'A page kept for browser Back must retain its live subscription');
  first.refresh();reply(requests.shift(),{on:true});await flush();
  assert.deepEqual(childValues,[true,false,true],'Restored pages must continue receiving fresh status');
  child.dispatchEvent(new Event('pagehide'));
  assert.equal([...timers.values()][0].ms,5000,'Leaving a frame releases its polling demand');
  first.refresh();reply(requests.shift(),{on:true});await flush();
  assert.deepEqual(childValues,[true,false,true],'A removed page must never receive late updates');
  shell.dispatchEvent(new Event('kuplo:handoff-changed'));
  assert.equal(requests.length,1,'Decisions invalidate shared state immediately');
  const cancelled=requests.shift();first.stop();assert.equal(timers.size,0);
  assert.ok(cancelled.options.signal.aborted,'The last subscriber releases its network request');
  reply(cancelled,{on:false});await flush();
  const recovering=shell.creatoropsClient.watch({next:d=>parentValues.push(d.count),error:e=>errors.push(e.message)});
  const stalled=requests.shift();stalled.resolve({ok:true,json:()=>new Promise(()=>{})});
  await new Promise(resolve=>setTimeout(resolve,45));
  assert.match(errors.at(-1),/超时/,'A stalled response body must release the resource for retry');
  recovering.refresh();reply(requests.shift(),{count:7});await flush();
  assert.equal(parentValues.at(-1),7);recovering.stop();
  const mutation=shell.creatoropsClient.request('/api/config',{brand:'Local'});
  const write=requests.shift();assert.equal(write.options.method,'POST');assert.deepEqual(JSON.parse(write.options.body),{brand:'Local'});
  reply(write,{error:'还需要资料',fields:['offer']},false);
  await assert.rejects(mutation,e=>e.message==='还需要资料'&&e.fields[0]==='offer');
  const failedChat=shell.creatoropsClient.request('/api/agent/chat?id=one');
  reply(requests.shift(),{status:'error',error:'模型连接失败'});
  assert.equal((await failedChat).status,'error','A completed HTTP read may describe a failed task');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        source = Path(__file__).parents[1] / 'static' / 'client.js'
        result = subprocess.run([shutil.which('node'), '-e', script, str(source)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
