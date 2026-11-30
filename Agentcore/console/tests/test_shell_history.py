"""Desktop navigation follows committed application views, not iframe loads."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class ShellHistoryTests(unittest.TestCase):
    def test_back_forward_branching_and_failed_navigation(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const location={href:'http://localhost/',origin:'http://localhost'};
const listeners={},native=[];let fail=false,parentModal=null;
const root={classList:{contains:()=>false},dataset:{theme:'light'}};
const host={setAttribute(){},removeAttribute(){},append(frame){queueMicrotask(()=>frame.onload());}};
const history={replaceState(state,_,url){this.state=state;location.href=String(url);},pushState(state,_,url){this.state=state;location.href=String(url);}};
const document={body:{dataset:{},classList:{add(){},remove(){}},style:{setProperty(){}}},documentElement:root,
 querySelector:s=>s==='dialog:modal'?parentModal:host,querySelectorAll:()=>[],addEventListener(){},createElement(){
  const frame={classList:{remove(){}},setAttribute(){},removeAttribute(){},remove(){}};
  Object.defineProperty(frame,'src',{set(value){
   const url=new URL(value);frame.contentWindow={location:url,history:{replaceState(_,__,u){frame.contentWindow.location=new URL(u);}},dispatchEvent(){},HashChangeEvent:class{},postMessage(){}};
   frame.contentDocument={querySelector:s=>s==='dialog:modal'?null:fail&&s==='main'?null:{},images:[],body:{},documentElement:{dataset:{}},title:'Kuplo'};
  }});return frame;
 }};
const window={addEventListener(type,fn){listeners[type]=fn;},webkit:{messageHandlers:{kuploNavigation:{postMessage:data=>native.push(data)}}}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window,document,location,history,URL,
 MutationObserver:class{observe(){}disconnect(){}},setInterval:()=>1,clearInterval(){},setTimeout:()=>2,clearTimeout(){}});
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 await flush();const shell=window.creatoropsShell;
 assert.equal(native.at(-1).theme,'light','Native toolbar must receive the product theme on startup');
 root.dataset.theme='dark';listeners['creatorops:theme']();
 assert.equal(native.at(-1).theme,'dark','Theme changes must repaint the native toolbar immediately');
 root.dataset.theme='light';listeners['creatorops:theme']();
 assert.equal(native.at(-1).theme,'light','Switching back must restore dark icons on the light toolbar');
 assert.equal(typeof shell.back,'function','Desktop toolbar needs app-level back navigation');
 await shell.navigate('/rules');await shell.navigate('/autopilot');
 await shell.back();assert.equal(new URL(location.href).pathname,'/rules');
 await shell.back();assert.equal(new URL(location.href).pathname,'/');
 await shell.back();assert.equal(new URL(location.href).pathname,'/');
 await shell.forward();assert.equal(new URL(location.href).pathname,'/rules');
 await shell.navigate('/overview');await shell.forward();assert.equal(new URL(location.href).pathname,'/overview','New navigation truncates forward history');
 fail=true;await shell.navigate('/discovery');fail=false;
 await shell.back();assert.equal(new URL(location.href).pathname,'/rules','Failed navigation must not enter history');
 await shell.navigate('/#chat=one');shell.syncURL('/#chat=two');
 await shell.back();assert.equal(new URL(location.href).pathname,'/rules','Chat URL replacement must not insert an extra back step');
 parentModal={};const before=location.href;await shell.back();assert.equal(location.href,before,'Shell dialogs must block native navigation');
 shell.notifyNavigation();assert.equal(native.at(-1).blocked,true);parentModal=null;
 assert.ok(native.some(s=>s.canBack&&s.canForward),'Native toolbar receives both navigation states');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        result = subprocess.run([shutil.which('node'), '-e', script,
                                 str(Path(__file__).parents[1] / 'static/shell.js')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
