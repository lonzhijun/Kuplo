"""Home greeting priority, time boundaries and stable random selection."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class HomeGreetingTests(unittest.TestCase):
    def test_priority_time_boundaries_and_stability(self):
        script = r'''
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const window = {};
if (fs.existsSync(process.argv[1])) vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), {window});
const make = window.creatoropsHomeGreeting || (() => ({update: () => '', reset() {}}));
assert.equal(make(() => .5).update({pendingCount: 4}), '老大，这有 4 条私信超纲了');
let draws = 0;
const greeting = make(() => {draws++; return draws % 2 ? 0 : .999;});
const day = new Date(2026, 10, 29, 6), lateDay = new Date(2026, 10, 29, 22, 59);
const night = new Date(2026, 10, 29, 23), early = new Date(2026, 10, 29, 5, 59);
let state = {pendingCount: 2, browserReady: false, dutyOn: true};
assert.equal(greeting.update(state, day), '现在有 2 条对话等你拍板呢！', 'Handoffs outrank browser and duty');
assert.equal(greeting.update({...state}, day), '现在有 2 条对话等你拍板呢！');
assert.equal(draws, 1, 'Identical polling must not choose again');
state.pendingCount = 3;
assert.equal(greeting.update(state, day), '这 3 条超出剧本了！', 'Count changes update the greeting');
state.pendingCount = 0;
assert.equal(greeting.update(state, day), '连上浏览器，马上就能开工');
state.browserReady = true;
assert.equal(greeting.update(state, day), '我在值班，放心做别的事');
assert.equal(greeting.update(state, lateDay), '我在值班，放心做别的事');
assert.equal(greeting.update(state, night), '夜深了老大，休息休息');
assert.equal(greeting.update(state, early), '夜深了老大，休息休息');
state.dutyOn = false;
assert.equal(greeting.update(state, early), '准备收工了吗？夜班随时能开');
assert.equal(greeting.update(state, day), '今天想跟进私信吗？');
assert.equal(greeting.update({...state}, lateDay), '今天想跟进私信吗？');
greeting.reset();
assert.equal(greeting.update(state, day), '我准备好了', 'Reentering home can select a fresh line');
'''
        source = Path(__file__).parents[1] / 'static' / 'home-greeting.js'
        result = subprocess.run([shutil.which('node'), '-e', script, str(source)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_hung_status_request_recovers_without_reshuffling(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map(), intervals=[], deadlines=[];
function element(key){
 if(!nodes.has(key))nodes.set(key,{textContent:'',value:'',style:{},dataset:{},hidden:false,
 classList:{add(){},remove(){},toggle(){},contains(){return false;}},
 addEventListener(){},setAttribute(){},querySelector(s){return element(key+' '+s);},
 querySelectorAll(){return [];},replaceChildren(){},focus(){}});
 return nodes.get(key);
}
let overviewCalls=0,pending=0;
const window={creatoropsHomeGreeting:null,creatoropsTask:{read(k,f){return f;},save(){},write(){}},
 addEventListener(){},creatoropsBrowserPanel(){}};
const context=vm.createContext({window,document:{querySelector:element,body:element('body'),hidden:false,addEventListener(){}},
 Date,Math,JSON,URLSearchParams,AbortController,queueMicrotask,location:{hash:'',pathname:'/'},
 sessionStorage:{getItem(){return null;}},setInterval(fn,ms){if(ms===5000)intervals.push(fn);},
 clearInterval(){},setTimeout(fn,ms){deadlines.push({fn,ms,active:true});return deadlines.length;},clearTimeout(id){if(deadlines[id-1])deadlines[id-1].active=false;},
 fetch:async(path,options)=>{
  if(path==='/api/status'){
   overviewCalls++;
   if(overviewCalls===1)return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(Error('timeout'))));
   return {ok:true,json:async()=>({overview:{metrics:{needsHuman:pending},handoffs:[]},duty:{config:{on:false,channels:[]}},browser:{state:'ready'}})};
  }
  const data=path==='/api/autopilot'?{config:{on:false,channels:[]}}:path==='/api/browser'?{state:'ready'}:path==='/api/setup'?{model:true}:{};
  return {ok:true,json:async()=>data};
 }});
vm.runInContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[2]),'client.js'),'utf8'),context);
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),context);
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 await flush();intervals[0]();assert.equal(overviewCalls,1,'Do not overlap a pending status batch');
 deadlines.find(d=>d.active&&d.ms===12000).fn();await flush();
 assert.ok(element('.greeting').textContent,'Timeout must release the initial blank headline');
 pending=2;intervals[0]();await flush();
 assert.match(element('.greeting').textContent,/2/,'Later polling must recover and reflect handoffs');
 const title=element('.greeting').textContent;
 intervals[0]();await flush();assert.equal(element('.greeting').textContent,title);
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        static = Path(__file__).parents[1] / 'static'
        result = subprocess.run([shutil.which('node'), '-e', script, str(static / 'home-greeting.js'), str(static / 'web.js')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
