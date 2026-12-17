"""Successful decisions in a frame refresh both shell badges without polling."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required for client behavior checks')
class NeedsBadgeTests(unittest.TestCase):
    def test_frame_decisions_refresh_badges_and_ignore_stale_reads(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ui=fs.readFileSync(process.argv[1],'utf8');
const client=fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'client.js'),'utf8');
const badges=[{hidden:true,textContent:''},{hidden:true,textContent:''}];
const host=new EventTarget(), requests=[];
host.parent=host;
const doc=Object.assign(new EventTarget(),{hidden:false,createElement:()=>({})});
const dm={dataset:{},append(tag){this.tag=tag;}};
const contextRoot={window:host,document:doc,Event,AbortController,queueMicrotask,
  rail:{querySelector:s=>s==='#rail-needs-count'?badges[0]:dm},peek:{querySelector:()=>badges[1]},
  routes:{monitor:'/autopilot'},paintArchives(){},
  fetch:(path,options)=>options?.method==='POST'?Promise.resolve({ok:!failed,json:async()=>failed?{error:'failed'}:{status:stillHandoff?'handoff':'active'}}):new Promise(resolve=>requests.push(resolve)),
  setInterval(){},clearInterval(){},setTimeout,clearTimeout,
};
vm.runInNewContext(client,contextRoot);
const block=ui.slice(ui.indexOf('  /* The page is always reachable;'),ui.indexOf("  fetch('/api/config')"));
vm.runInNewContext(block,contextRoot);
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const reply=(resolve,n)=>resolve({ok:true,json:async()=>({overview:{metrics:{needsHuman:n},handoffs:Array(n).fill({})},duty:{config:{on:n>0}}})});
const parent=Object.assign(host,{creatoropsShell:{},creatoropsNotify(){}});
const child=Object.assign(new EventTarget(),{parent});
let failed=false, stillHandoff=false;
const document={head:null,body:{dataset:{view:'dashboard'},classList:{add(){}}},
  referrer:'',querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){}};
const context={window:child,parent,document,URLSearchParams,URL,Event,AbortSignal,
  location:{search:'',pathname:'/overview'},
};
vm.runInNewContext(client,context);
vm.runInNewContext(ui,context);
vm.runInNewContext(fs.readFileSync(process.argv[2],'utf8'),context);
(async()=>{
  reply(requests.shift(),4);await flush();
  assert.equal(badges[0].textContent,4);
  await child.creatoropsHandoff.decide('test','ignore');
  assert.equal(requests.length,1,'A successful frame decision must refresh the shell immediately');
  reply(requests.shift(),3);await flush();
  for(const b of badges){assert.equal(b.textContent,3);assert.equal(b.hidden,false);}
  await child.creatoropsHandoff.decide('test2','defer');
  const stale=requests.shift();
  await child.creatoropsHandoff.decide('test3','resume');
  assert.equal(requests.length,0,'A decision must queue a fresh read behind the pending request');
  reply(stale,2);await flush();
  assert.equal(badges[0].textContent,3,'The stale read must not overwrite the last confirmed count');
  reply(requests.shift(),0);await flush();
  for(const b of badges){assert.equal(b.hidden,true);assert.equal(b.textContent,'');}
  assert.equal(dm.dataset.duty,'off','One status response must update both duty and badge');
  assert.equal(dm.tag.textContent,'已关闭');
  failed=true;
  await assert.rejects(child.creatoropsHandoff.decide('test','ignore'));
  assert.equal(requests.length,0,'A rejected decision must not change the count');
  failed=false;stillHandoff=true;
  await child.creatoropsHandoff.decide('test','resume');
  reply(requests.shift(),1);await flush();
  for(const b of badges){assert.equal(b.hidden,false);assert.equal(b.textContent,1);}
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        static = Path(__file__).parents[1] / 'static'
        result = subprocess.run([shutil.which('node'), '-e', script,
                                 str(static / 'ui.js'), str(static / 'handoff-actions.js')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
