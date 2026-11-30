"""Navigation must expose initialized pages even when a decorative image hangs."""
from pathlib import Path
import shutil
import subprocess
import unittest

@unittest.skipUnless(shutil.which('node'),'Node required')
class ShellLoadingTests(unittest.TestCase):
    def test_dom_ready_frame_commits_without_image_load_or_decode(self):
        script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const waits=[],frames=[];let committed=false;
const cl={add(){},remove(){committed=true;}};
const childDoc={readyState:'complete',querySelector(s){return s==='main'?{}:{};},
 documentElement:{dataset:{}},images:[{decode:()=>new Promise(()=>{})}]};
const host={setAttribute(){},removeAttribute(){},append(f){frames.push(f);}};
const document={body:{dataset:{},classList:cl},documentElement:{dataset:{theme:'light'}},
 querySelector:s=>s==='dialog:modal'?null:host,querySelectorAll:()=>[],addEventListener(){},createElement(){return {
 classList:cl,setAttribute(){},removeAttribute(){},remove(){},
 contentDocument:childDoc,contentWindow:{location:{pathname:'/',search:'',href:'http://localhost/'},postMessage(){}}
 };}};
const location={href:'http://localhost/',origin:'http://localhost'};
const window={addEventListener(){}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{document,window,location,URL,
 history:{replaceState(){},pushState(){}},MutationObserver:class{observe(){}},
 setTimeout(fn){waits.push(fn);return waits.length;},clearTimeout(){},setInterval(fn){waits.push(fn);return waits.length;},clearInterval(){}});
(async()=>{
 for(let i=0;i<6;i++){waits.splice(0).forEach(fn=>fn());await new Promise(r=>setImmediate(r));}
 assert.ok(frames.length,'Navigation should create a frame');
 assert.ok(committed,'A DOM-ready frame must become visible without waiting for decorative images');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        p=Path(__file__).parents[1]/'static'/'shell.js'
        r=subprocess.run([shutil.which('node'),'-e',script,str(p)],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
