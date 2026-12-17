/* Editable resources and guided tasks share the existing console API. */
const actionDialog = document.createElement('dialog');
actionDialog.className = 'wb-action-dialog';
actionDialog.setAttribute('aria-labelledby','action-dialog-title');
document.body.append(actionDialog);
function showForm(title, body, submit, label='保存') {
  actionDialog.innerHTML = `<form><header><h2 id="action-dialog-title">${esc(title)}</h2></header><section class="form-grid">${body}<p class="action-error" role="alert"></p></section><footer><button type="button" class="wb-button" data-dismiss>取消</button><button class="wb-primary">${esc(label)}</button></footer></form>`;
  actionDialog.dataset.kind=actionDialog.querySelector('[name="content"]')?'document':'form';
  actionDialog.querySelectorAll('[data-dismiss]').forEach(b=>b.onclick=()=>actionDialog.close());
  actionDialog.querySelector('form').onsubmit=async e=>{
    e.preventDefault();const button=e.submitter;button.disabled=true;
    try { await submit(Object.fromEntries(new FormData(e.target))); actionDialog.close(); }
    catch(error) { actionDialog.querySelector('.action-error').textContent=error.message; }
    finally {button.disabled=false;}
  };
  actionDialog.showModal();
}
function field(name,label,value='',multiline=false,required=true) {
  return `<label class="${multiline||name==='name'?'field-wide':''}"><span>${esc(label)}${required?'':'<small>选填</small>'}</span>${multiline?`<textarea name="${name}" rows="5" ${required?'required':''}>${esc(value)}</textarea>`:`<input name="${name}" value="${esc(value)}" ${required?'required':''}>`}</label>`;
}
async function editKnowledge(name='',kind='knowledge',content='') {
  const saved=window.creatoropsTask.read('document_draft');if(saved&&saved.original===name&&saved.kind===kind){content=saved.content;}
  if(name && !content)content=(await api('/api/doc?kind='+kind+'&name='+encodeURIComponent(name))).content;
  showForm(name?'编辑文档':'新建知识文档',field('name','文档名称',name)+field('content','文档内容',content,true),async values=>{await api('/api/doc',{...values,kind});if(name && name !== values.name && name !== values.name+'.md')await api('/api/doc',{name,kind,delete:true});await window.creatoropsTask.save('document_draft',null);await load();});
  const editor=actionDialog.querySelector('[name="content"]');editor.placeholder='写下品牌资料、合作规则或回复要点…';
  const tabs=document.createElement('div');tabs.className='editor-tabs';tabs.innerHTML='<span class="seg"><button type="button" aria-pressed="true">编辑</button><button type="button" aria-pressed="false">预览</button></span><span>支持 Markdown</span>';
  actionDialog.querySelector('form').addEventListener('input',()=>window.creatoropsTask.save('document_draft',{original:name,kind,name:actionDialog.querySelector('[name=name]').value,content:editor.value}));
  if(saved&&saved.original===name&&saved.kind===kind)actionDialog.querySelector('[name=name]').value=saved.name;
  editor.addEventListener('invalid',()=>tabs.querySelector('button').click());
  editor.before(tabs);const preview=document.createElement('div');preview.className='document-preview rich-text';preview.hidden=true;editor.after(preview);
  [...tabs.querySelectorAll('button')].forEach((button,i)=>button.onclick=()=>{tabs.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));editor.hidden=i===1;preview.hidden=i===0;preview.innerHTML=window.creatoropsRichText(editor.value)||'<p>写入内容后在这里预览。</p>';});
}
async function configureTemplate(index) {
  const template=templates[index];
  const selected=window.creatoropsTask.read('discovery',{}).selected||[];
  const brand=await api('/api/config');
  const prompt=`${template.prompt}\n当前已选创作者 ID：${selected.join(',')||'无'}。已保存的品牌条件：${JSON.stringify(brand)}。沿用当前任务和品牌知识，只询问真正缺少的条件。能直接检索、筛选、整理和保存草稿的步骤请连续完成；外发需明确授权。`;
  if(parentOrigin&&window.parent!==window)tellParent({type:'creatorops:draft',text:prompt,execute:true});
  else await window.creatoropsTask.submit(prompt);
}
// Capture before the legacy delegated click handler so template cards never jump immediately.
document.addEventListener('click',event=>{
  const button=event.target.closest('[data-template]');if(!button)return;
  event.preventDefault();event.stopImmediatePropagation();button.disabled=true;configureTemplate(Number(button.dataset.template)).catch(error=>{$('#count').textContent=error.message;}).finally(()=>button.disabled=false);
},true);
if(view==='library') {
  $('.wb-heading-actions').insertAdjacentHTML('beforeend', `
    <button type="button" class="wb-button" id="import-trigger">导入文件</button>
    <button type="button" class="wb-primary" id="new-doc">新建文档</button>
    <input id="import-doc" type="file" accept=".md,.txt" hidden multiple>`);
  $('#new-doc').onclick=()=>editKnowledge();
  $('#import-trigger').onclick=()=>$('#import-doc').click();
  $('#import-doc').onchange=async event=>{
    try {for(const file of event.target.files)await api('/api/doc',{name:file.name.replace(/\.txt$/i,'.md'),content:await file.text(),kind:'knowledge'});await load();}
    catch(error){$('#count').hidden=false;$('#count').textContent=error.message;}
    event.target.value='';
  };
  const edit=document.createElement('button');edit.className='wb-primary';edit.textContent='编辑文档';
  const remove=document.createElement('button');remove.className='handoff-action handoff-danger';remove.textContent='删除文档';
  const more=document.createElement('details');more.className='handoff-more';more.innerHTML='<summary aria-label="更多文档操作" title="更多操作">···</summary><div class="handoff-menu"></div>';
  $('#copy-document').className='handoff-action';more.querySelector('.handoff-menu').append($('#copy-document'),remove);
  $('#document footer').append(edit,more);
  let selected;
  document.addEventListener('click',event=>{const row=event.target.closest('[data-doc]');if(row)selected={name:row.dataset.doc,kind:row.dataset.kind};});
  edit.onclick=()=>{if(!selected)return;$('#document').close();editKnowledge(selected.name,selected.kind);};
  remove.onclick=()=>{
    if(!selected)return;
    const target={...selected};
    showForm('删除文档',`<p>删除「${esc(target.name)}」后，助手将不再引用它。</p>`,async()=>{await api('/api/doc',{...target,delete:true});$('#document').close();await load();},'删除');
  };
}
if(['library','connections'].includes(view)) {
  const assistant=document.createElement('section');assistant.className='wb-assistant';
  assistant.innerHTML=`<header><div><h2>${view==='library'?'让助手整理资料':'让助手帮你填写'}</h2><p>直接说想完成什么，它会沿用当前任务和已保存的资料</p></div></header><form class="wb-composer"><textarea aria-label="与助手对话" placeholder="比如：把押金规则整理成一份 FAQ" rows="3" required></textarea><div class="wb-composer-bar"><a href="/">继续当前任务</a><button class="wb-primary btn-sm">交给助手<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5 M6 11l6-6 6 6"/></svg></button></div></form><p class="assistant-error" role="alert"></p>`;
  $('.wb-heading').after(assistant);
  const input=assistant.querySelector('textarea');input.value=window.creatoropsTask.read('input','');
  input.addEventListener('input',()=>window.creatoropsTask.write('input',input.value));
  window.kuploAssistant(assistant);
  assistant.querySelector('form').onsubmit=async event=>{
    event.preventDefault();const text=input.value.trim();if(!text)return;
    const button=event.submitter||event.target.querySelector('.wb-primary');button.disabled=true;
    assistant.querySelector('[role=alert]').textContent='';
    try{await window.creatoropsTask.submit(`${view==='library'?'请结合已保存知识文档':'请结合已保存品牌资料'}完成：${text}。不要重复询问已知事实；能直接整理和保存为草稿的步骤请连续完成。`);}
    catch(error){assistant.querySelector('[role=alert]').textContent=error.message;}
    finally{button.disabled=false;}
  };
}
if(view==='monitor'){
 const read=document.createElement('button');read.className='wb-primary';read.textContent='处理网页消息';$('.wb-heading-actions').append(read);
 read.onclick=async()=>{read.disabled=true;try{await window.creatoropsTask.submit('请使用 browser-workspace 的 Playwright 会话读取当前浏览器里相关网站的私信或消息。沿用当前任务，核实会话对象和上下文，保存实际读到的会话并起草待处理回复；网站不限于 Instagram，也可以是 X 或任何有网页消息功能的网站。遇到登录或验证就转交用户，完成后继续原任务。没有明确授权不得外发。');}catch(error){$('#count').textContent=error.message;}finally{read.disabled=false;}};
 const browser=document.createElement('section');browser.className='browser-monitor-intro';$('.wb-heading').after(browser);window.creatoropsBrowserPanel(browser,{compact:true});
 setInterval(()=>{if(!document.querySelector('dialog[open]'))load();},5000);
}
if(view==='connections'){
 const layout=document.createElement('div');layout.className='wb-settings-layout';$('.wb-tools').before(layout);layout.append($('#settings'));
 const sections=document.createElement('nav');sections.className='settings-sections wb-tabs';sections.setAttribute('aria-label','设置分类');sections.innerHTML='<button type="button" aria-pressed="true" data-settings="channels">浏览器</button><button type="button" aria-pressed="false" data-settings="brand">品牌资料</button><button type="button" aria-pressed="false" data-settings="model">模型服务</button><button type="button" aria-pressed="false" data-settings="keys">API 连接</button><button type="button" aria-pressed="false" data-settings="sources">数据来源</button>';
 $('.wb-heading').after(sections);document.body.dataset.settings='channels';
 sections.querySelectorAll('button').forEach(button=>button.onclick=()=>{document.body.dataset.settings=button.dataset.settings;sections.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));});
 const browser=document.createElement('section');browser.id='browser-settings';sections.after(browser);window.creatoropsBrowserPanel(browser);
 const model=document.createElement('section');model.className='wb-model-settings';model.innerHTML='<div class="wb-section-head"><h2>模型服务</h2><p id="model-copy">密钥只保存在这个 Kuplo 里，不会读取其他程序留下的密钥。</p></div><div class="key-saved" id="model-saved" hidden><div><span>已保存的密钥</span><code id="model-preview"></code><small id="model-storage"></small></div><div class="key-saved-actions"><button type="button" class="wb-button btn-sm" id="model-test-saved">测试连接</button><button type="button" class="wb-button btn-sm" id="model-replace">更换密钥</button></div></div><form id="model-form"><label><span>API Key</span><input name="key" type="password" autocomplete="off" placeholder="sk-…" required></label><button class="wb-primary">保存并继续</button><button type="button" class="wb-button" id="test-model">测试连接</button><p role="status"></p></form>';
 browser.after(model);
 const storageText=kind=>kind==='keychain'?'已加密保存在 macOS 钥匙串':'保存在本机（仅你可读）';
 const loadModel=()=>api('/api/model').then(status=>{
   const saved=model.querySelector('#model-saved'),form=model.querySelector('#model-form');
   saved.hidden=!status.configured;form.hidden=!!status.configured;
   model.querySelector('#model-preview').textContent=status.preview||'••••';
   model.querySelector('#model-storage').textContent=storageText(status.storage)+(status.updated?` · ${String(status.updated).slice(0,10)}`:'');
   model.querySelector('[role=status]').textContent=status.configured?'':'这个 Kuplo 还没有密钥，保存后才能开始';
 }).catch(()=>{});
 loadModel();
 model.querySelector('#model-replace').onclick=()=>{model.querySelector('#model-form').hidden=false;model.querySelector('[name=key]').focus();};
 model.querySelector('form').onsubmit=async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{await api('/api/model',Object.fromEntries(new FormData(event.target)));event.target.reset();model.querySelector('[role=status]').textContent='已保存';loadModel();if(sessionStorage.getItem('creatorops.resumeTask'))window.creatoropsOpen('/');}catch(error){model.querySelector('[role=status]').textContent=error.message;}finally{button.disabled=false;}};
 model.querySelector('form').addEventListener('invalid',event=>{event.preventDefault();model.querySelector('[role=status]').textContent='请输入模型 API Key';},true);
 model.querySelector('#model-test-saved').onclick=async event=>{
   // The form (and its status line) is hidden while a key is saved; report here.
   const button=event.target,note=model.querySelector('#model-storage');button.disabled=true;note.textContent='正在测试连接…';
   try{const result=await api('/api/model/test',{});note.textContent='连接成功，可用模型：'+result.models.join('、');}
   catch(error){note.textContent=error.message;}finally{button.disabled=false;}
 };
 model.querySelector('#test-model').onclick=async event=>{
   const button=event.target;button.disabled=true;model.querySelector('[role=status]').textContent='正在测试连接…';
   try{const result=await api('/api/model/test',{key:model.querySelector('[name=key]').value});model.querySelector('[role=status]').textContent='连接成功，可用模型：'+result.models.join('、')+'。这次仅验证连接，未修改配置。';}
   catch(error){model.querySelector('[role=status]').textContent=error.message;}finally{button.disabled=false;}
 };
 const keys=document.createElement('section');keys.className='wb-model-settings wb-keys';
 keys.innerHTML='<div class="wb-section-head"><h2>API 连接</h2><p>想让助手接入某个服务的官方 API（X、邮件、表格、CRM……），直接在对话里告诉它并给出 key，它会存在这里并自己写好调用工具。也可以在这里手动添加。</p></div><div class="key-list" id="key-list"></div><form id="key-form"><label><span>名称</span><input name="name" placeholder="X_API_KEY" required pattern="[A-Za-z][A-Za-z0-9_]+"></label><label><span>密钥</span><input name="value" type="password" autocomplete="off" required></label><label><span>用途</span><input name="note" placeholder="X 官方 API"></label><button class="wb-primary">保存</button><p role="status"></p></form>';
 model.after(keys);
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const loadKeys=()=>api('/api/secrets').then(d=>{const list=keys.querySelector('#key-list');list.innerHTML=(d.items.length?`<p class="key-storage">${esc(storageText(d.storage))}，这里只显示前后几位</p>`:'')+(d.items.length?d.items.map(k=>`<div class="key-row"><code>${esc(k.name)}</code><span>${esc(k.note||'')}</span><small class="key-mask">${esc(k.preview)}</small><button type="button" class="text-btn btn-sm btn-danger" data-key="${esc(k.name)}">删除</button></div>`).join(''):'<p class="key-empty">还没有保存的 API 密钥</p>');list.querySelectorAll('[data-key]').forEach(b=>b.onclick=async()=>{if(!confirm('删除 '+b.dataset.key+'？助手将无法再使用它。'))return;await api('/api/secrets/delete',{name:b.dataset.key});loadKeys();});}).catch(()=>{});
 loadKeys();
 keys.querySelector('form').onsubmit=async event=>{event.preventDefault();const status=keys.querySelector('[role=status]');try{await api('/api/secrets',Object.fromEntries(new FormData(event.target)));event.target.reset();status.textContent='已保存';loadKeys();}catch(error){status.textContent=error.message;}};
 const sources=document.createElement('section');sources.className='wb-model-settings wb-sources';
 sources.innerHTML='<div class="wb-section-head"><h2>数据来源</h2><p>YouTube 和演示名单不用密钥。Apify 和 Modash 使用已有的连接接口，密钥只保存在本机。</p></div><form id="apify-form"><h3>Apify</h3><label><span>APIFY_TOKEN</span><input name="APIFY_TOKEN" type="password" autocomplete="off"></label><button class="wb-primary">保存 Apify</button><button type="button" class="wb-button" data-test="apify">测试配置</button><p data-for="apify" role="status"></p></form><form id="modash-form"><h3>Modash</h3><label><span>MODASH_API_KEY</span><input name="MODASH_API_KEY" type="password" autocomplete="off"></label><label><span>MODASH_API_URL</span><input name="MODASH_API_URL" autocomplete="off" placeholder="https://"></label><button class="wb-primary">保存 Modash</button><button type="button" class="wb-button" data-test="modash">测试配置</button><p data-for="modash" role="status"></p></form>';
 sources.insertAdjacentHTML('afterbegin', '<form id="monid-form"><h3>Monid · 创作者搜索</h3><label><span>API Key</span><input name="MONID_API_KEY" type="password" autocomplete="off" required></label><button class="wb-primary">保存密钥</button><button type="button" class="wb-button" data-test="monid">测试连接</button><button type="button" class="wb-button" id="disconnect-monid">断开</button><p data-for="monid" role="status"></p></form>');
 const monidStatus=sources.querySelector('[data-for=monid]');
 api('/api/providers').then(d=>monidStatus.textContent=d.providers.some(p=>p.name==='monid'&&p.available)?'已配置 · 仅主动搜索时计费':'未配置').catch(()=>{});
 sources.querySelector('#disconnect-monid').onclick=async()=>{try{await api('/api/connections',{provider:'monid',disconnect:true});monidStatus.textContent='已断开';}catch(e){monidStatus.textContent=e.message;}};
 keys.after(sources);
 const saveSource=(provider,form)=>form.onsubmit=async event=>{event.preventDefault();const status=form.querySelector('[role=status]');try{const values=Object.fromEntries(new FormData(form));await api('/api/connections',{provider,values});form.reset();status.textContent='已保存';}catch(error){status.textContent=error.message;}};
 saveSource('monid',sources.querySelector('#monid-form'));
 saveSource('apify',sources.querySelector('#apify-form'));
 saveSource('modash',sources.querySelector('#modash-form'));
 sources.querySelectorAll('[data-test]').forEach(button=>button.onclick=async()=>{const status=sources.querySelector(`[data-for="${button.dataset.test}"]`);status.textContent='正在检查…';try{const result=await api('/api/connections/test',{provider:button.dataset.test});status.textContent=result.message||'配置完整';}catch(error){status.textContent=error.message;}});
 const section=new URLSearchParams(location.search).get('section');if(['brand','model','keys','sources'].includes(section))sections.querySelector(`[data-settings="${section}"]`).click();
 $('.wb-tools').hidden=true;$('#count').hidden=true;$('#content').hidden=true;
}
