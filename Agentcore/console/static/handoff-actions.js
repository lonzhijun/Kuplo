/* A pending action opens its resolution surface; it never routes to another list. */
(() => {
  if(window.creatoropsHandoff)return;
  const api=(path,body,timeout=45000)=>window.creatoropsClient.request(path,body,{timeout});
  const notify=text=>window.creatoropsNotify?.(text);
  let busy=false;
  async function open(item){
    if(busy)return;
    busy=true;
    try{
      const result=await api('/api/handoffs/open',item);
      if(result.error)throw Error(result.error||'暂时无法打开，请重试');
      if(result.onboarding){
        const host=window.creatoropsOnboarding?window:window.parent;
        await host.creatoropsOnboarding?.open({step:'inbox'});
      }
      notify(result.kind==='autopilot'?'已在工作浏览器打开这段私信，处理完后可交还助手':'已打开对应的验证网页');
      return result;
    }catch(error){notify(error.message);throw error;}
    finally{busy=false;}
  }
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const sendCopy=job=>String(job.reply||'消息正文请查看档案。');
  const sendJobs=new Map();
  const drafts=new Map();
  const sendChecks=(item)=>{
    const jobs=Array.isArray(item.send_checks)?item.send_checks:[];
    if(!jobs.length)return '';
    sendJobs.set(item.id,jobs);
    const count=jobs.length;
    return `<button type="button" class="send-check-trigger" data-send-preview="${esc(item.id)}" data-send-recipient="${esc(item.recipient||'')}" data-send-channel="${esc(item.channel||jobs[0].channel||'')}" data-send-count="${count}" aria-haspopup="dialog" aria-label="待核对 ${count} 条消息" title="查看完整消息并记录发送结果"><span class="send-check-dot" aria-hidden="true"></span><span>待核对</span>${count>1?`<span class="send-check-count">${count} 条</span>`:''}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg></button>`;
  };
  function controls(item){
    if(item.kind==='browser_control'){
      const target=esc(JSON.stringify({chat_id:item.chat_id,task_id:item.task_id}));
      return `<div class="handoff-controls"><button type="button" class="handoff-action handoff-primary" data-browser-decision="resume" data-browser-handoff="${target}">交还助手</button><a class="handoff-action handoff-quiet" href="/static/workbench.html?view=connections">查看浏览器</a></div>`;
    }
    const more=items=>items.length?`<details class="handoff-more"><summary aria-label="更多处理操作" title="更多操作"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></svg></summary><div class="handoff-menu">${items.join('')}</div></details>`:'';
    if(item.kind==='browser_verification'){
      const target=esc(JSON.stringify({kind:item.kind,chat_id:item.chat_id,task_id:item.task_id}));
      const action=(decision,label,style='quiet')=>`<button type="button" class="handoff-action handoff-${style}" data-browser-decision="${decision}" data-browser-handoff="${target}">${label}</button>`;
      const primary=item.url?`<a class="handoff-action handoff-primary" href="/static/workbench.html?view=connections" data-handoff="${target}">去验证</a>`:`<a class="handoff-action handoff-primary" href="${item.chat_id?'/#chat='+encodeURIComponent(item.chat_id):'/static/workbench.html?view=connections'}">${item.chat_id?'查看原任务':'查看浏览器'}</a>`;
      return `<div class="handoff-controls">${primary}${action('resume','已完成')}${!item.parked&&item.chat_id&&item.task_id?more([action('park','稍后再说','menu-item')]):''}</div>`;
    }
    if(item.kind!=='autopilot')return '';
    const id=esc(item.id),button=(action,label,style='quiet')=>`<button type="button" class="handoff-action handoff-${style}" data-decision="${action}" data-key="${id}">${label}</button>`;
    const openDm=item.url?`<a class="handoff-action handoff-menu-item" href="${esc(item.url)}" data-handoff="${esc(JSON.stringify({kind:'autopilot',id:item.id}))}">打开私信看看</a>`:'';
    const pause=button('defer','暂停这段对话','menu-item');
    if(item.requires_check){
      // One question per pending send: show the message, answer in place.
      const job=(Array.isArray(item.send_checks)?item.send_checks:[])[0];
      if(!job)return `<div class="handoff-controls"><a class="handoff-action handoff-primary" href="/dossier?key=${encodeURIComponent(item.id)}">核对发送结果</a></div>`;
      const rest=item.send_checks.length-1;
      return `<div class="handoff-proposal"><p class="handoff-question">这条发出去了吗？${rest?`<span class="handoff-rest">还有 ${rest} 条</span>`:''}</p><p class="handoff-draft">${esc(String(job.reply||'').length>120?String(job.reply).slice(0,120)+'…':String(job.reply||''))}</p></div>
        <div class="handoff-controls"><button type="button" class="handoff-action handoff-primary" data-check-job="${esc(job.id)}" data-check-outcome="sent">发出去了</button><button type="button" class="handoff-action handoff-quiet" data-check-job="${esc(job.id)}" data-check-outcome="not_sent">没发出去</button>${more([openDm].filter(Boolean))}</div>`;
    }
    const search=['contact_not_found','contact_lookup_timeout'].includes(item.blocker);
    if(search){
      return `<div class="handoff-controls">${button('search_global','全局搜索','primary')}${button('skip','不用回')}${more([button('note','账号不对，告诉助手','menu-item'),pause])}</div>`;
    }
    drafts.set(item.job||item.id,item);
    const tier=item.tier==='must'?'<span class="handoff-tier handoff-tier-must">必须你来</span>':'';
    const brief=`<div class="handoff-proposal">${tier}${item.question?`<p class="handoff-question">${esc(item.question)}</p>`:''}${item.draft?`<p class="handoff-draft"><span>建议回复</span>${esc(item.draft)}</p>`:''}${item.holding_sent?`<p class="handoff-holding">已先回复对方：${esc(item.holding_sent)}</p>`:''}</div>`;
    const primary=`<button type="button" class="handoff-action handoff-primary" data-approve="${esc(item.job||item.id)}" data-approve-key="${id}">${item.draft?'确认回复':'写回复'}</button>`;
    return `${item.question||item.draft||item.holding_sent||tier?brief:''}<div class="handoff-controls">${primary}${button('skip','不用回')}${more([openDm,button('note','让助手按我的意思重写','menu-item'),pause].filter(Boolean))}</div>`;
  }
  const sendTime=job=>{
    const value=job.updated||job.created;
    if(!value)return '';
    const date=new Date(value);
    if(Number.isNaN(date.getTime()))return '';
    return new Intl.DateTimeFormat('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}).format(date);
  };
  function renderSend(dialog){
    const jobs=dialog._jobs||[];
    const index=Math.max(0,Math.min(dialog._index||0,jobs.length-1));
    const job=jobs[index]||{};
    dialog._index=index;
    dialog.dataset.job=job.id||'';
    dialog.querySelector('.send-check-name').textContent=dialog._name?`@${dialog._name}`:'这段会话';
    const count=jobs.length;
    dialog.querySelector('#send-check-title').textContent=count>2?'这几条消息都发出去了吗？':count===2?'两条消息都发出去了吗？':'这条消息发出去了吗？';
    const sendLabel=dialog.querySelector('[data-send-outcome="sent"]'),rejectLabel=dialog.querySelector('[data-send-outcome="not_sent"]');
    sendLabel.textContent=count>1?`第 ${index+1} 条已发送`:'确认已发送';
    rejectLabel.textContent=count>1?`第 ${index+1} 条未发送`:'确认未发送';
    const context=dialog.querySelector('.send-check-context');
    context.textContent=[dialog._channel,count>1?`${count} 条待核对`:'待核对'].filter(Boolean).join(' · ');
    dialog.querySelector('.send-check-avatar').textContent=(String(dialog._name||'?')[0]||'?').toUpperCase();
    const tabs=dialog.querySelector('.send-check-tabs');
    tabs.hidden=count<2;
    tabs.innerHTML=count>1?jobs.map((item,i)=>`<button type="button" role="tab" class="send-check-tab" data-send-index="${i}" aria-selected="${i===index}">第 ${i+1} 条${sendTime(item)?`<span>${sendTime(item)}</span>`:''}</button>`).join(''):'';
    tabs.querySelectorAll('[data-send-index]').forEach(tab=>{const active=Number(tab.dataset.sendIndex)===index;tab.classList.toggle('is-active',active);tab.tabIndex=active?0:-1;});
    dialog.querySelector('.send-check-message').textContent=sendCopy(job);
    const error=dialog.querySelector('.send-check-error');error.hidden=true;error.textContent='';
  }
  function sendPreviewDialog(){
    let dialog=document.querySelector('#send-check-dialog');
    if(dialog)return dialog;
    dialog=document.createElement('dialog');
    dialog.id='send-check-dialog';
    dialog.className='send-check-dialog';
    dialog.setAttribute('aria-labelledby','send-check-title');
    dialog.innerHTML=`<div class="send-check-panel">
      <header class="send-check-head">
        <div class="send-check-heading">
          <span class="send-check-kicker"><i aria-hidden="true"></i>发送结果</span>
          <h2 id="send-check-title">这条消息发出去了吗？</h2>
        </div>
        <button type="button" class="send-check-close" data-send-dismiss aria-label="关闭">×</button>
      </header>
      <div class="send-check-body">
        <div class="send-check-person">
          <span class="send-check-avatar" aria-hidden="true">?</span>
          <div class="send-check-person-copy">
            <strong class="send-check-name">@</strong>
            <span class="send-check-context">待核对</span>
          </div>
        </div>
        <div class="send-check-tabs" role="tablist" aria-label="待核对消息" hidden></div>
        <p class="send-check-message"></p>
        <p class="send-check-note">先在网页确认这条消息的实际状态，再记录结果。记录后值班继续；确认未发出时，助手会重新处理这段私信，不会原样重发。</p>
        <p class="send-check-error" role="alert" hidden></p>
      </div>
      <footer class="send-check-foot">
        <button type="button" class="send-check-quiet" data-send-dismiss>关闭</button>
        <span class="send-check-spacer" aria-hidden="true"></span>
        <button type="button" class="send-check-reject" data-send-outcome="not_sent">确认未发送</button>
        <button type="button" class="send-check-primary" data-send-outcome="sent">确认已发送</button>
      </footer>
    </div>`;
    dialog.querySelectorAll('[data-send-dismiss]').forEach(button=>button.addEventListener('click',()=>dialog.close()));
    dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close();});
    dialog.addEventListener('close',()=>{const error=dialog.querySelector('.send-check-error');if(error){error.hidden=true;error.textContent='';}});
    document.body.append(dialog);
    return dialog;
  }
  function previewSend(trigger){
    const dialog=sendPreviewDialog();
    const itemId=trigger.dataset.sendPreview||'';
    let jobs=sendJobs.get(itemId);
    if(!jobs||!jobs.length){
      let text='';
      try{text=decodeURIComponent(trigger.dataset.sendText||'');}catch{}
      jobs=text?[{id:itemId,reply:text}]:[];
    }
    dialog._jobs=jobs;
    dialog._index=0;
    dialog._name=String(trigger.dataset.sendRecipient||'').replace(/^@/,'').trim();
    dialog._channel=String(trigger.dataset.sendChannel||'').trim();
    dialog.dataset.sendItem=itemId;
    renderSend(dialog);
    if(!dialog.open)dialog.showModal();
    dialog.querySelector('.send-check-close').focus();
  }
  async function recordSendCheck(job,outcome,button){
    const dialog=button?.closest('#send-check-dialog');
    const error=dialog?.querySelector('.send-check-error');
    const wasDisabled=!!button?.disabled;
    if(button)button.disabled=true;
    try{
      const result=await api('/api/autopilot/verify-send',{job,outcome},15000);
      if(result.error)throw Error(result.error||'记录失败，请重试');
      notify(outcome==='sent'?'已记录：这条消息确认已发出，值班继续':'已记录：这条消息没有发出，助手会重新处理这段私信');
      const itemKey=dialog?.dataset.sendItem;
      const jobs=sendJobs.get(itemKey);
      if(jobs){const at=jobs.findIndex(entry=>entry.id===job);if(at>=0)jobs.splice(at,1);if(!jobs.length)sendJobs.delete(itemKey);}
      window.dispatchEvent(new Event('kuplo:handoff-changed'));
      if(dialog?.open)dialog.close();
    }catch(errorValue){
      if(error){error.textContent=errorValue.message;error.hidden=false;}
      else notify(errorValue.message);
    }finally{if(button)button.disabled=wasDisabled;}
  }
  const closeMenus=except=>document.querySelectorAll('.handoff-more[open]').forEach(menu=>{if(menu!==except)menu.open=false;});
  document.addEventListener('click',event=>{
    const trigger=event.target.closest('[data-send-preview]');
    if(trigger){event.preventDefault();closeMenus();previewSend(trigger);return;}
    const menu=event.target.closest('.handoff-more');closeMenus(event.target.closest('button,a')?null:menu);
  });
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'){
      const open=document.querySelector('.handoff-more[open]');
      if(open){event.preventDefault();open.open=false;open.querySelector('summary').focus();}
    }
  });

  async function decide(key,decision,note='',remember=false){
    const path=decision==='takeover'?'/api/browser/take-control':'/api/autopilot/resolve';
    const result=await api(path,{key,decision,note,remember,status:['defer','ignore'].includes(decision)?'paused':'active'});
    if(result.error)throw Error(result.error||'处理失败，请重试');
    notify(decision==='takeover'?'自动操作已停止，控制权已交给你':result.status==='handoff'?(result.handoff_reason||'请先核对发送结果'):{resume:'已交还助手',note:'已把你的话交给助手',search_global:'已允许助手在该平台全局搜索',defer:'已暂停这段对话，可在私信档案中恢复',skip:'好的，这条不回了，之后的消息助手照常处理',ignore:'已忽略，不再自动处理这段会话'}[decision]);
    window.dispatchEvent(new Event('kuplo:handoff-changed'));
    return result;
  }
  function noteDialog(key){
    let dialog=document.querySelector('#handoff-note-dialog');
    if(!dialog){
      dialog=document.createElement('dialog');dialog.id='handoff-note-dialog';dialog.className='ui-chat-dialog';
      dialog.innerHTML='<form><header><h2>给助手捎句话</h2></header><div class="dialog-body"><label for="handoff-note">补充信息或调整要求</label><textarea id="handoff-note" rows="4" maxlength="2000" required placeholder="例如：账号名字写错了，请改搜…"></textarea><label class="handoff-remember"><input type="checkbox" name="remember"> 存进知识库，以后同类问题直接用</label><p role="alert" hidden></p></div><footer><button type="button" data-dismiss>取消</button><button type="submit" class="wb-primary">交给助手</button></footer></form>';
      dialog.querySelectorAll('[data-dismiss]').forEach(b=>b.onclick=()=>dialog.close());
      document.body.append(dialog);
    }
    dialog.querySelector('textarea').value='';dialog.querySelector('[name=remember]').checked=false;dialog.querySelector('[role=alert]').hidden=true;
    dialog.querySelector('form').onsubmit=async event=>{
      event.preventDefault();const submit=dialog.querySelector('[type=submit]');submit.disabled=true;
      try{await decide(key,'note',dialog.querySelector('textarea').value,dialog.querySelector('[name=remember]').checked);dialog.close();}
      catch(error){const message=dialog.querySelector('[role=alert]');message.textContent=error.message;message.hidden=false;}
      finally{submit.disabled=false;}
    };
    dialog.showModal();dialog.querySelector('textarea').focus();
  }
  document.addEventListener('click',async event=>{
    const control=event.target.closest('[data-browser-decision]');if(!control||control.disabled)return;
    event.preventDefault();closeMenus();control.disabled=true;
    try{
      const decision=control.dataset.browserDecision;
      const result=await api(decision==='park'?'/api/browser/park-handoff':'/api/browser/resume',JSON.parse(control.dataset.browserHandoff));if(result.error)throw Error(result.error||'处理失败，请重试');
      notify(decision==='park'?'已暂存验证任务，可稍后继续':'控制权已交还助手');
      window.dispatchEvent(new Event('kuplo:handoff-changed'));
      window.creatoropsRefreshTasks?.();
    }catch(error){notify(error.message);}finally{control.disabled=false;}
  });
  function approveDialog(key,job){
    const item=drafts.get(job)||drafts.get(key)||{};
    let dialog=document.querySelector('#handoff-approve-dialog');
    if(!dialog){
      dialog=document.createElement('dialog');dialog.id='handoff-approve-dialog';dialog.className='ui-chat-dialog';
      dialog.innerHTML='<form><header><h2>确认回复</h2></header><div class="dialog-body"><p class="handoff-approve-context"></p><p class="handoff-question"></p><label for="handoff-approve-text">发给对方的内容（可以修改）</label><textarea id="handoff-approve-text" rows="5" maxlength="4000" required></textarea><label class="handoff-remember"><input type="checkbox" name="remember"> 存进知识库，以后同类问题直接这样回</label><p role="alert" hidden></p></div><footer><button type="button" data-dismiss>取消</button><button type="submit" class="wb-primary">确认并发送</button></footer></form>';
      dialog.querySelectorAll('[data-dismiss]').forEach(b=>b.onclick=()=>dialog.close());
      document.body.append(dialog);
    }
    dialog.querySelector('.handoff-approve-context').textContent=[item.recipient?`@${item.recipient}`:'',item.last_in?`对方：${item.last_in}`:''].filter(Boolean).join(' · ');
    const question=dialog.querySelector('.handoff-question');question.textContent=item.question||'';question.hidden=!item.question;
    const area=dialog.querySelector('textarea');area.value=item.draft||'';
    dialog.querySelector('[name=remember]').checked=false;dialog.querySelector('[role=alert]').hidden=true;
    dialog.querySelector('form').onsubmit=async event=>{
      event.preventDefault();const submit=dialog.querySelector('[type=submit]');submit.disabled=true;
      try{
        if(/【待确认[:：]/.test(area.value))throw Error('还有【待确认】的内容，请先补全');
        const result=await api('/api/autopilot/approve',{key,job:item.job||'',text:area.value,remember:dialog.querySelector('[name=remember]').checked});
        if(result.error)throw Error(result.error||'处理失败，请重试');
        notify(result.remembered?'已确认，助手会按节奏发出，并已存进知识库':'已确认，助手会按节奏发出');
        dialog.close();window.dispatchEvent(new Event('kuplo:handoff-changed'));
      }catch(error){const message=dialog.querySelector('[role=alert]');message.textContent=error.message;message.hidden=false;}
      finally{submit.disabled=false;}
    };
    dialog.showModal();area.focus();
  }
  document.addEventListener('click',event=>{
    const button=event.target.closest('[data-approve]');if(!button)return;
    event.preventDefault();event.stopPropagation();closeMenus();approveDialog(button.dataset.approveKey,button.dataset.approve);
  });
  document.addEventListener('click',async event=>{
    const button=event.target.closest('[data-decision]');if(!button||button.disabled)return;
    event.preventDefault();event.stopPropagation();
    if(button.dataset.decision==='note'){closeMenus();noteDialog(button.dataset.key);return;}
    closeMenus();
    button.disabled=true;
    try{await decide(button.dataset.key,button.dataset.decision);}catch(error){notify(error.message);}finally{button.disabled=false;}
  });
  document.addEventListener('click',event=>{
    const tab=event.target.closest('#send-check-dialog [data-send-index]');if(!tab)return;
    const dialog=tab.closest('#send-check-dialog');if(!dialog)return;
    event.preventDefault();dialog._index=Number(tab.dataset.sendIndex)||0;renderSend(dialog);
  });
  document.addEventListener('click',async event=>{
    const button=event.target.closest('#send-check-dialog [data-send-outcome]');if(!button||button.disabled)return;
    event.preventDefault();
    const dialog=button.closest('dialog');
    await recordSendCheck(dialog.dataset.job,button.dataset.sendOutcome,button);
  });
  document.addEventListener('click',async event=>{
    const button=event.target.closest('[data-send-check]');if(!button||button.disabled)return;
    event.preventDefault();
    if(!window.confirm('请先在网页核对这条消息。确认后会记录结果并继续值班，是否继续？'))return;
    await recordSendCheck(button.dataset.sendCheck,button.dataset.sendOutcome,button);
  });
  document.addEventListener('click',async event=>{
    const button=event.target.closest('[data-check-job]');if(!button||button.disabled)return;
    event.preventDefault();event.stopPropagation();
    await recordSendCheck(button.dataset.checkJob,button.dataset.checkOutcome,button);
  });
  window.creatoropsHandoff={open,controls,decide};
  if(window.dispatchEvent&&typeof Event==='function')window.dispatchEvent(new Event('kuplo:handoff-ready'));
  document.addEventListener('click',async event=>{
    const control=event.target.closest('[data-handoff]');
    if(!control||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    event.preventDefault();event.stopPropagation();
    if(busy||control.getAttribute('aria-busy')==='true')return;
    const prior=control.textContent;control.setAttribute('aria-busy','true');control.textContent='正在打开…';
    try{await open(JSON.parse(control.dataset.handoff));}
    catch{}finally{control.removeAttribute('aria-busy');control.textContent=prior;}
  },true);
})();
