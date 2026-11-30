import {channelLabel,channelButtons,filterContacts,platformIcon} from '/static/archive-model.js?v=2';
/* One archive view, selected correspondent in the URL; no page per person. */
(() => {
  const $ = s => document.querySelector(s);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const labels = {running:'运行中',waiting:'等待处理',stopping:'正在停止',done:'已完成',error:'已中断',stopped:'已停止'};
  const date = value => value ? new Date(typeof value==='number'?value*1000:value).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}) : '';
  const request = async path => { const r=await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(15000)}),data=await r.json();if(!r.ok)throw Error(data.error||'读取失败，请重试');return data; };
  let version=0, selected=null, contacts=[], page=1, refreshVersion=0, configuredChannels=[];
  const state=new URLSearchParams(location.search);
  let channel=state.get('channel')||'';
  $('#dossier-search').value=state.get('q')||'';
  $('#dossier-status').value=state.get('status')||'';
  const statuses={active:'跟进中',handoff:'需要你处理',achieved:'已达成',paused:'已暂停',archived:'仅归档'};
  const syncFilters = () => {
    const url=new URL(location.href);
    for(const [key,value] of [['channel',channel],['q',$('#dossier-search').value],['status',$('#dossier-status').value]]){if(value)url.searchParams.set(key,value);else url.searchParams.delete(key);}
    history.replaceState(null,'',url);
  };
  function paintDirectory() {
    const roster=[...configuredChannels,...contacts];
    const channels=[...new Set(roster.map(channelLabel))];
    $('#dossier-channels').innerHTML=channelButtons(channels,channel,roster);
    const strip=$('#dossier-channels'), active=strip.querySelector('[aria-pressed="true"]');
    if(active&&strip.scrollWidth>strip.clientWidth){const s=active.getBoundingClientRect(),r=strip.getBoundingClientRect();strip.scrollLeft+=(s.left+s.width/2)-(r.left+r.width/2);}
    const rows=filterContacts(contacts,{channel,query:$('#dossier-search').value,status:$('#dossier-status').value});
    const pages=Math.max(1,Math.ceil(rows.length/20));page=Math.min(page,pages);
    $('#dossier-count').textContent=`${rows.length} 位联系人`;
    $('#dossier-directory').innerHTML=rows.length ? rows.slice((page-1)*20,page*20).map(c=>`<a class="dossier-contact-row" href="/dossier?key=${encodeURIComponent(c.key)}" data-contact="${esc(c.key)}"><span class="dossier-initial" aria-hidden="true">${esc(Array.from(c.recipient||'?')[0])}</span><div class="dossier-contact-copy"><strong>@${esc(c.recipient)}${c.same_name?' · 同名档案':''}</strong><p>${esc(({group:'群聊 · 仅归档',suspected_group:'疑似群聊 · 暂不接管'})[c.conversation_type]||c.summary||c.last_received||'暂无对话摘要')}</p></div><span class="dossier-channel-mark" title="${esc(channelLabel(c))}" aria-label="${esc(channelLabel(c))}">${platformIcon(channelLabel(c),c.url)}</span><span class="dossier-contact-status">${esc(['group','suspected_group'].includes(c.conversation_type)?'仅归档':statuses[c.status]||c.status||'')}</span><time>${date(c.updated)}</time><span aria-hidden="true">›</span></a>`).join('') : `<div class="dossier-empty-state"><h2>${contacts.length?'没有找到匹配的档案':'还没有私信档案'}</h2><p>${contacts.length?'试试其他关键词，或调整收件箱与进展筛选。':'添加收件箱后，私信进展和运行记录会保存在这里。'}</p>${contacts.length?'<button type="button" class="btn-sm" id="dossier-clear">清除筛选</button>':'<a class="btn-sm" href="/autopilot">前往私信</a>'}</div>`;
    $('#dossier-pagination').hidden=pages<=1||Boolean(selected);
    $('#dossier-pagination').innerHTML=`<button type="button" class="btn-sm" data-page="${page-1}" ${page===1?'disabled':''}>上一页</button><span>${page} / ${pages}</span><button type="button" class="btn-sm" data-page="${page+1}" ${page===pages?'disabled':''}>下一页</button>`;
  }
  function showMode(key) {
    document.querySelectorAll('.dossier-toolbar,.dossier-channels,#dossier-directory').forEach(el=>el.hidden=Boolean(key));
    $('#dossier-pagination').hidden=Boolean(key)||$('#dossier-pagination').children.length===0;
    $('#dossier-back').hidden=!key;
    $('#dossier-content').hidden=!key;
    if(!key){document.title='私信档案 · Kuplo';paintDirectory();}
  }
  $('#dossier-back').onclick=()=>select(null);
  $('#dossier-search').oninput=()=>{page=1;syncFilters();paintDirectory();};
  $('#dossier-status').onchange=()=>{page=1;syncFilters();paintDirectory();};
  $('#dossier-channels').onclick=event=>{const b=event.target.closest('[data-archive-channel]');if(!b)return;channel=b.dataset.archiveChannel;page=1;syncFilters();paintDirectory();[...$('#dossier-channels').querySelectorAll('button')].find(x=>x.dataset.archiveChannel===channel)?.focus({preventScroll:true});};
  $('#dossier-pagination').onclick=event=>{const b=event.target.closest('[data-page]');if(!b)return;const direction=Number(b.dataset.page)>page?1:-1;page=Number(b.dataset.page);paintDirectory();const buttons=[...$('#dossier-pagination').querySelectorAll('button')];(buttons[direction>0?1:0].disabled?buttons.find(x=>!x.disabled):buttons[direction>0?1:0])?.focus({preventScroll:true});$('#dossier-directory').scrollIntoView({block:'start'});};
  $('#dossier-directory').onclick=event=>{
    if(event.target.closest('#dossier-clear')){channel='';$('#dossier-search').value='';$('#dossier-status').value='';page=1;syncFilters();paintDirectory();return;}
    const a=event.target.closest('[data-contact]');if(!a||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||event.button!==0)return;
    event.preventDefault();select(a.dataset.contact);
  };
  const keyFromURL = () => new URLSearchParams(location.search).get('key');
  const toolsHTML = tools => tools.map(t=>`<div class="dossier-tool"><strong>${esc(t.name)}</strong> · ${esc(labels[t.status] || ({done:'完成',error:'失败',running:'进行中'})[t.status] || t.status)}${t.duration_ms ? ` · ${(t.duration_ms/1000).toFixed(1)} 秒` : ''}<pre>${esc(typeof t.arguments==='string'?t.arguments:JSON.stringify(t.arguments,null,2))}</pre></div>`).join('');
  const sessionHTML = data => {
    const runs=data.runs || [],history=data.session_history || [];
    return `<p class="dossier-empty">${data.context_generation ? `第 ${data.context_generation} 段上下文 · ` : ''}${runs.length ? `保留 ${runs.length} 轮执行记录` : '历史运行记录'}${data.reasoning_effort ? ` · 思考强度 ${esc(data.reasoning_effort)}` : ''}</p>
      ${history.length ? `<details><summary>上下文继承记录 · ${history.length}</summary>${history.map(h=>`<p class="dossier-empty">${date(h.at)} · 已继承到下一段上下文</p>`).join('')}</details>` : ''}
      ${runs.length ? `<details><summary>查看每轮工具执行与耗时</summary>${runs.map((r,i)=>`<div class="dossier-run"><h3>第 ${i+1} 轮 · ${esc(labels[r.status]||r.status)}</h3><small>${date(r.timing?.started_at)}${r.timing?.total_ms ? ` · ${(r.timing.total_ms/1000).toFixed(1)} 秒` : ''}</small>${toolsHTML(r.tools||[])}</div>`).join('')}</details>` : toolsHTML(data.tools||[])}
      <details><summary>查看会话消息与任务输入 · ${(data.messages||[]).length} 条</summary>${(data.messages||[]).map(m=>`<article><h3>${m.role==='user'?'任务输入':'助手结果'}</h3><pre>${esc(m.text)}</pre></article>`).join('')}</details>
      <a href="/#chat=${encodeURIComponent(data.id)}">打开完整运行会话</a>`;
  };
  async function load(key) {
    const own=++version; selected=key; showMode(key); $('#dossier-error').hidden=true;
    document.querySelectorAll('.ui-archive').forEach(a=>{if(new URL(a.href).searchParams.get('key')===key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
    if(!key){$('#dossier-content').innerHTML='<p class="dossier-empty">选择一位联系人，查看对应档案。</p>';return;}
    $('#dossier-content').innerHTML='<p class="dossier-empty">正在读取档案…</p>';
    try {
      const data=await request('/api/autopilot/conversation?key='+encodeURIComponent(key));if(own!==version)return;
      const c=data.conversation;const kind=c.conversation_type||(/(?:群(?:聊)?\s*\d*|group\s+chat)\s*$/i.test(c.recipient)?'suspected_group':'unknown');$('#dossier-contact').value=c.key;
      if (c.key !== key) { selected=c.key;const url=new URL(location.href);url.searchParams.set('key',c.key);history.replaceState(null,'',url); };
      document.title=`@${c.recipient} · 私信档案 · Kuplo`;
      $('#dossier-content').innerHTML=`<section class="dossier-summary"><div class="dossier-person"><h2>@${esc(c.recipient)}</h2><small>${esc(c.channel)}</small><span class="pill">${esc(({active:'跟进中',handoff:'需要你处理',achieved:'已达成',paused:'已暂停',archived:'仅归档'})[c.status]||c.status)}</span></div>${['group','suspected_group'].includes(kind)?`<div class="dossier-room-note"><div><strong>${kind==='group'?'群聊 · 仅归档':'疑似群聊 · 暂不接管'}</strong><p>不会自动读取群历史、派单或发送回复。</p></div>${kind==='suspected_group'?'<button type="button" class="btn-sm" id="dossier-confirm-direct">这是单聊</button>':''}</div>`:''}${!['group','suspected_group'].includes(kind)?`<div class="handoff-controls">${c.status==='handoff'?'':`<button type="button" class="btn-sm" data-decision="${c.status==='paused'?'resume':'defer'}" data-key="${esc(c.key)}">${c.status==='paused'?'恢复跟进':'暂停跟进'}</button>`}</div>`:''}<div id="dossier-handoff"></div>${c.aliases?.length?`<p class="dossier-empty">也叫：${c.aliases.map(n=>'@'+esc(n)).join('、')}</p>`:''}<p>${esc(c.summary || c.last_received || '暂无对话摘要')}</p>${c.stage?`<p>当前进展：${esc(c.stage)}</p>`:''}${c.facts?.length?`<ul>${c.facts.map(f=>`<li>${esc(f)}</li>`).join('')}</ul>`:''}</section><div class="dossier-section-title"><h2>运行会话</h2><span>${data.sessions.length} 个会话</span></div><div>${data.sessions.length?data.sessions.map(s=>`<details class="dossier-session" data-session="${esc(s.id)}"><summary><div class="dossier-session-title"><strong>${esc(s.title||'值班会话')}</strong><small>${esc(s.roles.join(' / '))} · ${date(s.updated)} · ${s.turns} 轮</small></div><span class="pill">${esc(labels[s.status]||s.status)}</span></summary><div class="dossier-session-body"></div></details>`).join(''):'<p class="dossier-empty">该联系人的运行会话会集中显示在这里。</p>'}</div>`;
      const handoff=(await request('/api/overview')).handoffs.find(h=>h.kind==='autopilot'&&h.id===c.key);if(own!==version)return;if(handoff&&window.creatoropsHandoff)$('#dossier-handoff').innerHTML=window.creatoropsHandoff.controls(handoff);
      const confirmDirect=$('#dossier-confirm-direct');
      if(confirmDirect)confirmDirect.onclick=async()=>{
        confirmDirect.disabled=true;
        try{const response=await fetch('/api/autopilot/classify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key:c.key,conversation_type:'direct'}),signal:AbortSignal.timeout(15000)});const result=await response.json();if(!response.ok)throw Error(result.error||'保存失败');contacts=contacts.map(item=>item.key===c.key?{...item,conversation_type:'direct'}:item);await load(c.key);}
        catch(error){$('#dossier-error').textContent=error.message;$('#dossier-error').hidden=false;confirmDirect.disabled=false;}
      };
      document.querySelectorAll('[data-session]').forEach(el=>el.addEventListener('toggle',async()=>{
        if(!el.open || el.dataset.loaded)return;el.dataset.loaded='loading';const body=el.querySelector('.dossier-session-body');body.innerHTML='<p class="dossier-empty">正在读取运行过程…</p>';
        try { const chat=await request('/api/agent/chat?id='+encodeURIComponent(el.dataset.session));if(own!==version)return;body.innerHTML=sessionHTML(chat);el.dataset.loaded='true'; }
        catch(error){body.innerHTML=`<p class="dossier-empty">${esc(error.message)}，收起后重新展开可重试。</p>`;delete el.dataset.loaded;}
      }));
    } catch(error){if(own!==version)return;$('#dossier-content').innerHTML='';$('#dossier-error').textContent=error.message;$('#dossier-error').hidden=false;}
  }
  const select = key => { document.body.classList.remove('rail-open'); const url=new URL(location.href);if(key)url.searchParams.set('key',key);else url.searchParams.delete('key');history.pushState(null,'',url);load(key); };
  $('#dossier-contact').addEventListener('change',event=>select(event.target.value));
  document.addEventListener('click',event=>{
    const a=event.target.closest('a.ui-archive');if(!a || event.defaultPrevented || event.button!==0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)return;
    const url=new URL(a.href);if(url.origin!==location.origin || url.pathname!=='/dossier')return;event.preventDefault();select(url.searchParams.get('key'));
  });
  window.addEventListener('popstate',()=>{const state=new URLSearchParams(location.search);channel=state.get('channel')||'';$('#dossier-search').value=state.get('q')||'';$('#dossier-status').value=state.get('status')||'';page=1;load(keyFromURL());});
  const refresh = async () => {
    const button=$('#dossier-refresh');button.disabled=true;
    const own=++refreshVersion;
    try {
      const [data,duty]=await Promise.all([request('/api/autopilot/directory'),request('/api/autopilot').catch(()=>null)]);if(own!==refreshVersion)return;
      contacts=data.conversations||[];
      configuredChannels=(duty?.config?.channels||[]).filter(c=>c.url&&c.enabled!==false).map(c=>({channel:c.name||'',url:c.url}));
      $('#dossier-contact').innerHTML='<option value="">选择一位联系人</option>'+contacts.map(c=>`<option value="${esc(c.key)}">@${esc(c.recipient)} · ${esc(channelLabel(c))}</option>`).join('');
      paintDirectory();await load(keyFromURL());
    } catch(error) {$('#dossier-error').textContent='档案列表读取失败，点击刷新重试。';$('#dossier-error').hidden=false;}
    button.disabled=false;
  };
  window.addEventListener('kuplo:handoff-changed',refresh);
  $('#dossier-refresh').onclick=refresh;
  refresh();
})();
