"""Logged-out inboxes can use QR/OTP dialogs without password fields."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node required')
class InboxScanTests(unittest.TestCase):
    def test_login_dialogs_are_not_missing_inboxes_or_security_challenges(self):
        script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
function scan({modal='',hidden=false,text='',title='抖音聊天',captcha=false,rows=[]}={}) {
 const node={innerText:modal,textContent:modal,getClientRects:()=>hidden?[]:[{}]};
 const document={title,body:{innerText:text||modal},querySelectorAll(selector){
   if(selector.includes('data-e2e'))return rows;
   if(selector.includes('iframe'))return captcha?[{getClientRects:()=>[{}]}]:[];
   if(selector.includes('[role=dialog]'))return modal?[node]:[];
   return [];
 }};
 return vm.runInNewContext('('+source+')()', {document,location:{href:'https://www.douyin.com/chat?isPopup=1',origin:'https://www.douyin.com'},URL,Set,getComputedStyle:()=>({visibility:'visible'})});
}
assert.equal(scan({modal:'登录后免费畅享高清视频 扫码登录 验证码登录 密码登录 请输入手机号'}).kind,'login');
assert.equal(scan({modal:'Sign in to continue Enter your email'}).kind,'login');
assert.notEqual(scan({modal:'扫码登录',hidden:true}).kind,'login');
assert.notEqual(scan({text:'消息：你试试扫码登录吧'}).kind,'login');
assert.equal(scan({modal:'验证码登录 请输入手机号',title:'验证码登录'}).kind,'login');
assert.equal(scan({modal:'扫码登录',captcha:true}).kind,'verification');
const row={getClientRects:()=>[{}],querySelector:s=>({textContent:s.includes('title')?'Alice':'Hello'}),__reactFiber$test:{memoizedProps:{},return:{memoizedProps:{virtualItem:{id:'1234567890123456789'}}}}};
const grouped={...row,getAttribute:key=>key==='data-is-group'?'true':null};assert.equal(scan({rows:[grouped]}).items[0].conversation_type,'group');
const suspected={...row,querySelector:s=>({textContent:s.includes('title')?'粉丝群':'Hello'})};assert.equal(scan({rows:[suspected]}).items[0].conversation_type,'suspected_group');
const listed=scan({rows:[row],title:''});assert.equal(listed.kind,'inbox');assert.equal(listed.items[0].recipient,'Alice');assert.equal(listed.items[0].conversation_id,'1234567890123456789');

'''
        result=subprocess.run([shutil.which('node'),'-e',script,str(Path(__file__).parents[1]/'inbox_scan.js')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
