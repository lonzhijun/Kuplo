document.addEventListener('click',event=>{const row=event.target.closest('[data-archive-key]');if(!row)return;event.preventDefault();event.stopImmediatePropagation();window.creatoropsOpen('/dossier?key='+encodeURIComponent(row.dataset.archiveKey));},true);
/* Product resources use the same console API as the operating dashboard. */
const $ = selector => document.querySelector(selector);
const params = new URLSearchParams(location.search);
const view = params.get('view') || 'library';
const parentOrigin = params.get('parent');
document.body.dataset.view = view;
if (window.parent !== window) document.body.classList.add('embed');
const glyph = path => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
const icons = {chev:'m9 6 6 6-6 6',arrow:'M7 17 17 7 M8 7h9v9',tool:'M14.5 6.5a4 4 0 0 0 5 5L13 18a2.1 2.1 0 0 1-3-3z M9.5 14.5 4 20 M3 3l3 3',chat:'M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.2A8 8 0 1 1 20 12z',find:'M10 17a7 7 0 1 0 0-14 7 7 0 0 0 0 14m5-2 6 6',doc:'M5 3h10l4 4v14H5z M9 11h6 M9 15h6',mail:'M3 5h18v14H3z M3 6l9 7 9-7',clock:'M12 8v4l3 2 M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',link:'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2 M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2'};
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pages = {
  library: ['KNOWLEDGE', '知识库', '把品牌资料、产品信息和常见问题放在这里，供助手回复时参考。', '搜索文档标题或文件名'],
  templates: ['PLAYBOOKS', '任务模板', '选一个起点，把重复的工作交给助手', '搜索任务、场景或关键词'],
  records: ['ACTIVITY', '操作记录', '任务、知识与连接的每一次改动', '搜索日志事件'],
  monitor: ['MONITOR', '私信', '每次最多四段沟通同时处理，其余排队', '搜索收件人'],
  connections: ['CONNECTIONS', '工作环境', '模型、浏览器、收件箱与 API 密钥', '搜索设置'],
};
const templates = [
  { title:'发现合适的创作者', group:'发现', icon:'◎', note:'按城市、领域与粉丝量建立候选名单', prompt:'请先确认我的目标地区、创作者领域和粉丝范围，再帮我寻找合适的创作者。列出推荐理由与信息来源。' },
  { title:'评估合作匹配度', group:'发现', icon:'◇', note:'结合品牌需求，比较候选人的内容与受众', prompt:'根据当前项目的品牌资料，比较短名单中创作者的内容方向、地区、粉丝量与合作匹配度。缺少的数据请明确标注。' },
  { title:'起草合作邀约', group:'沟通', icon:'↗', note:'根据品牌权益，写一条自然的合作私信', prompt:'为短名单中的创作者起草英文合作邀约，引用知识库中已确认的权益和交付要求，留给我审核，不要发送。' },
  { title:'准备邮件邀约', group:'沟通', icon:'✉', note:'整理邮件主题、合作简介与下一步', prompt:'为有公开商务邮箱的创作者准备合作邮件草稿，包含主题、品牌简介、合作权益和下一步。不要发送。' },
  { title:'跟进未回复的合作', group:'沟通', icon:'↻', note:'整理待跟进名单，准备简短的跟进草稿', prompt:'检查目前等待回复的创作者，列出最近沟通时间，并为适合跟进的人准备一条简短英文草稿。不要发送。' },
  { title:'核对合作规则', group:'知识', icon:'▤', note:'从知识库整理权益、交付与注意事项', prompt:'从知识库整理本次合作的权益、交付要求、预约规则和注意事项。每项注明来源，未知事项单独列出。' },
  { title:'整理品牌 Brief', group:'知识', icon:'☷', note:'将已有品牌资料整理成清晰的合作说明', prompt:'基于当前项目知识库，整理一份创作者合作 Brief，涵盖品牌、受众、内容要求和交付时间；没有依据的信息留待确认。' },
  { title:'回顾今日运营', group:'复盘', icon:'◷', note:'总结已处理、等待回复与需人工决定的事项', prompt:'根据今天的运行记录，整理运营日报：已完成的沟通、待回复的合作、需要人工决定的事项和建议的下一步。' },
  { title:'网页检索', group:'工具', note:'检索公开资料，核实信息并附上来源', prompt:'请使用网页工具检索并核实资料，注明来源；缺少目标时先询问。' },
  { title:'整理数据库', group:'工具', note:'查询合作记录，核对字段与修改范围', prompt:'请查询或整理当前项目的数据库，先确认目标、字段和条件，修改前说明影响。' },
  { title:'日常问答', group:'工具', note:'梳理问题、资料与可执行的下一步', prompt:'请回答我的日常问题；需要更多上下文时直接询问。' },

];
let items = [], filter = '全部', documentText = '', config = {}, runtimeMode = 'live';
let loadVersion = 0, docVersion = 0, hasLoaded = false, monitorSignature = '';
let browserInbox = false;
const eventLabel = value => ({document_saved:'保存文档',document_deleted:'删除文档',connection_configured:'更新连接',brand_config_saved:'更新品牌资料',message_sent:'发送私信',send:'发送私信',resolve:'完成处理',handoff:'转交人工',autopilot_on:'开始自动值班',autopilot_off:'停止自动值班',autopilot_scan:'扫描收件箱',autopilot_sent:'已回复私信',autopilot_handoff:'转交人工',autopilot_verified:'核对发送结果',autopilot_config:'更新值班设置',autopilot_error:'值班异常',autopilot_skip:'无需回复',autopilot_wake:'唤醒值班',autopilot_cancel:'取消任务',autopilot_cancelled:'取消任务',autopilot_achieved:'达成目标',autopilot_detected:'发现新私信',autopilot_dispatched:'分配私信任务'})[value] || value;
const eventTime = value => {const d=new Date(value);return Number.isNaN(d.getTime()) ? value : new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(d);};
const api = window.creatoropsClient.request;
function tellParent(message) { if (parentOrigin && window.parent !== window) parent.postMessage(message, parentOrigin); }
function setTheme(theme) { document.documentElement.dataset.theme = theme === 'dark' ? 'dark' : 'light'; }
setTheme(localStorage.getItem('creatorops.theme'));
window.addEventListener('message', event => {
  if (event.source !== parent || event.origin !== parentOrigin || event.data?.type !== 'creatorops:init') return;
  setTheme(event.data.theme); tellParent({type:'creatorops:ready'});
});
tellParent({type:'creatorops:ready'});
const page = pages[view] || pages.library;
$('#eyebrow').textContent = '';  $('#title').textContent = page[1]; $('#subtitle').textContent = page[2];  $('#search').placeholder = page[3];
const jobLabel = {queued:'排队中',running:'正在处理',review:'等待审核',verify:'待核对发送结果',failed:'处理失败',waiting:'等待回复',done:'已完成'};
const filters = view === 'records' ? ['全部'] : view === 'monitor' ? ['全部','等待审核','待核对发送结果','正在处理','排队中','等待回复','已完成','处理失败'] : view === 'library' ? ['全部'] : view === 'templates' ? ['全部','发现','沟通','知识','复盘','工具'] : ['全部','沟通渠道','数据源'];
$('#filters').innerHTML = filters.map(x => `<button data-filter="${x}" aria-pressed="${x===filter}">${x}</button>`).join('');
$('#filters').hidden = filters.length < 2;
const templateIcon = group => icons[{发现:'find',沟通:'mail',知识:'doc',复盘:'clock'}[group] || 'tool'];
const initial = value => esc((String(value || '?').replace(/^@/, '').trim()[0] || '?').toUpperCase());
const statusName = status => ({handoff:'需人工',draft_ready:'待处理',new:'待处理',waiting:'等待回复',done:'已完成'})[status] || status;
const platformName = platform => ({x:'X',instagram:'Instagram',tiktok:'TikTok',youtube:'YouTube',xiaohongshu:'小红书'})[platform] || platform;
function needsSendCheck(conversation){
  const send=conversation.sendTask;
  return conversation.source==='browser' && !conversation.send_retryable &&
    send && send.revision===conversation.revision && send.state!=='confirmed';
}
function groupOf(item) { return view === 'library' ? item.kind === 'playbook' ? '回复规则' : '知识文档' : view === 'monitor' ? jobLabel[item.state] : view === 'records' ? statusName(item.status) : item.group; }
if (view === 'library') {
  $('.wb-tools').insertAdjacentHTML('beforeend', `
    <select id="library-sort" aria-label="文档排序">
      <option value="file">按文件名</option>
      <option value="title">按标题</option>
      <option value="lines">行数从多到少</option>
    </select>`);
  $('#library-sort').onchange = render;
}

function renderLibrary(rows, query) {
  const content = $('#content');
  $('.wb-tools').hidden = !items.length;
  $('#count').hidden = !items.length;
  $('#mode').hidden = true;
  if (!items.length) {
    content.innerHTML = `<section class="library-welcome">
      <img class="art" src="/static/art/kupo/library.svg" alt="" width="196" height="154">
      <h2>先写一份常见问题</h2>
      <p>从顾客最常问的事开始，比如营业时间、怎么预约、能不能改期。</p>
      <div><button type="button" class="wb-primary" id="start-note">新建文档</button>
      <button type="button" class="wb-button" id="start-import">导入文件</button></div>
      <small>支持 Markdown 和 TXT 文件，可一次导入多份。</small>
    </section>`;
    $('#start-note').onclick = () => $('#new-doc').click();
    $('#start-import').onclick = () => $('#import-trigger').click();
    return;
  }
  $('#count').textContent = query ? `找到 ${rows.length} 份，共 ${items.length} 份` : `共 ${items.length} 份文档`;
  if (!rows.length) {
    content.innerHTML = `<div class="wb-empty"><h2>没找到匹配的文档</h2>
      <p>换个标题或文件名试试。搜索范围不含正文。</p>
      <button type="button" class="wb-button" id="clear-library">清除搜索</button></div>`;
    $('#clear-library').onclick = () => { $('#search').value = ''; render(); $('#search').focus(); };
    return;
  }
  const sort = $('#library-sort').value;
  if (sort === 'title') rows.sort((a,b) => a.title.localeCompare(b.title, 'zh-CN', {numeric:true}));
  if (sort === 'lines') rows.sort((a,b) => b.lines - a.lines);
  const settle = window.kuploMotion?.rows(content,'[data-doc]',row => row.dataset.doc);
  content.innerHTML = '<div class="wb-list">' + rows.map(x => `
    <button class="wb-row" data-doc="${esc(x.name)}" data-kind="${esc(x.kind)}">
      <span class="wb-icon">${glyph(icons.doc)}</span>
      <span class="wb-row-copy"><b>${esc(x.title)}</b><small>${esc(x.name)}</small></span>
      <span class="wb-row-meta">${esc(x.lines)} 行</span><span class="wb-chev">${glyph(icons.chev)}</span>
    </button>`).join('') + '</div>';
  settle?.();
}

function render() {
  if(view==='connections'){if(!$('#brand-form'))$('#settings').innerHTML=settingsForm();return;}
  const query = $('#search').value.trim().toLowerCase();
  if (view === 'library') {
    return renderLibrary(items.filter(x => [x.title,x.name].some(v => v.toLowerCase().includes(query))), query);
  }
  const rows = items.filter(x => (filter === '全部' || groupOf(x) === filter) && [x.title,x.name,x.label,x.handle,x.note,x.reason,x.recipient,x.event,x.platform,groupOf(x)].join(' ').toLowerCase().includes(query));
  $('#count').textContent = `${rows.length} ${view === 'templates' ? '个任务模板' : view === 'records' ? '条日志' : view === 'monitor' ? '个会话' : '个连接'}`;
  if(view==='monitor') { const signature=JSON.stringify([query,filter,rows]); if(signature===monitorSignature)return; monitorSignature=signature; }
  if (!rows.length) $('#content').innerHTML = `<div class="wb-empty"><span class="wb-empty-icon">${glyph(icons[view==='monitor'?'chat':view==='records'?'clock':view==='templates'?'find':'doc'])}</span><h2>${view==='monitor'?'暂无待处理私信':'暂无内容'}</h2><p>${view==='monitor'&&!items.length?'助手可以从原网页读取私信，把已核实的会话和回复草稿保存在这里。':view==='records'?'完成任务或修改配置后，事件会记录在这里。':'试试其他关键词，或切换到「全部」。'}</p>${browserInbox&&!items.length?'<p id="inbox-start-error" role="alert"></p>':''}</div>`;
  else if (view === 'templates') $('#content').innerHTML = '<div class="wb-grid wb-templates">' + rows.map(x => `<button class="wb-template" data-template="${templates.indexOf(x)}"><span class="wb-card-top"><span class="wb-icon">${glyph(templateIcon(x.group))}</span><span class="wb-tag">${esc(x.group)}</span></span><h2>${esc(x.title)}</h2><p>${esc(x.note)}</p><span class="wb-card-foot">交给助手 ${glyph(icons.arrow)}</span></button>`).join('') + '</div>';
  else if (view === 'records') $('#content').innerHTML = '<div class="wb-log"><div class="wb-log-head" aria-hidden="true"><span>时间</span><span>操作</span><span>对象</span><span>备注</span></div>'+rows.map(x=>`<article><time>${esc(eventTime(x.at))}</time><b>${esc(eventLabel(x.event||x.type))}</b><span>${esc(x.name||x.recipient||x.provider||'')}</span><small class="${x.error?'is-error':''}">${esc(x.error||x.note||x.detail||x.platform||'')}</small></article>`).join('')+'</div>';
  else if (view === 'monitor') $('#content').innerHTML = '<div class="wb-list wb-monitor-list">'+rows.map(x=>`<button class="wb-row wb-thread" data-state="${esc(x.state)}" data-thread="${esc(x.conversation_id)}" ${x.archive_key?`data-archive-key="${esc(x.archive_key)}"`:""}><span class="wb-avatar">${initial(x.recipient)}</span><span class="wb-row-copy"><b>@${esc(x.recipient)}</b><small>${esc(x.error||x.result?.text||'暂无消息预览')}</small></span>${x.platform?`<span class="wb-row-meta">${esc(x.platform)}</span>`:''}<span class="wb-tag" data-state="${esc(x.state)}">${esc(jobLabel[x.state] || x.state)}</span><span class="wb-chev">${glyph(icons.chev)}</span></button>`).join('')+'</div>';
  else $('#content').innerHTML = '<div class="wb-grid wb-connections">' + rows.map(x => `<article class="wb-connection"><span class="wb-card-top"><span class="wb-icon">${glyph(icons.link)}</span><span class="wb-tag" data-state="${x.available?'done':'waiting'}">${x.available?'可用':'未启用'}</span></span><h2>${esc(x.label || ({seed:'演示创作者库',youtube:'YouTube',browser:'浏览器发现',apify:'Apify',modash:'Modash'})[x.name] || x.name)}</h2><p>${esc(({browser:'连接已登录的浏览器，读取授权访问的公开资料',apify:'连接 Apify 数据来源',modash:'连接 Modash 创作者数据'})[x.name] || x.reason)}</p><small class="wb-card-foot">${esc(x.group)}</small></article>`).join('') + '</div>';
}
function settingsForm() {
  const fields={brand:'品牌名称',offer:'合作方式',city:'品牌所在城市',sender:'署名',category:'品类',goals:'业务目标',persona:'沟通风格',target_audience:'目标受众'};
  return `<section class="wb-settings"><div class="wb-section-head"><h2>品牌资料</h2><p>告诉助手一次，以后的任务会自动沿用。</p></div><form id="brand-form">${Object.entries(fields).map(([key,label])=>`<label><span>${label}</span><input name="${key}" value="${esc(config[key])}"></label>`).join('')}<label><span>邀约语言</span><select name="language"><option value="en" ${config.language==='en'?'selected':''}>English</option><option value="zh" ${config.language==='zh'?'selected':''}>中文</option></select></label><div class="wb-wide wb-save"><button class="wb-primary" type="submit">保存资料</button><span id="save-status" role="status"></span></div></form></section>`;
}

async function load() {
  const version = ++loadVersion;
  $('#refresh').disabled = true;
  if (!hasLoaded) $('#content').innerHTML = '<div class="wb-empty" role="status">正在读取…</div>'; 
  try {
    const health = await api('/api/health');
    if (version !== loadVersion) return;
    runtimeMode = health.mode;
    browserInbox = view==='monitor' && health.mode==='live' && health.transport==='browser';
    $('#mode').textContent = '本地项目';
    if (view === 'library') {
      const titles = {'00-core-rules':'基础回复规范','01-router':'来信意图与处理流程',booking:'预约与信息收集',deliverables:'内容交付要求',interest:'合作意向与邀约',menu:'护理项目与菜单',other:'其他来信与附件',reschedule:'改期与取消',suspicious:'身份疑问与人工接手',thanks:'致谢与结束对话'};
      items = (await api('/api/library')).items.map(item => ({...item, title: item.kind === 'playbook' ? titles[item.title] || item.title : item.title}));
    }
    else if (view === 'templates') items = templates;
    else if (view === 'records') items = (await api('/api/events')).items.map(x=>({...x,title:x.event,name:x.name||x.recipient||x.provider||''}));
    else if (view === 'monitor') {
      const [dispatch,inbox] = await Promise.all([api('/api/monitor'),api('/api/bootstrap')]);
      const threads = new Map((inbox.conversations || []).map(c=>[c.id,{
        conversation_id:c.id, recipient:c.handle, platform:platformName(c.platform),
        state:c.status!=='done' && needsSendCheck(c) ? 'verify' : ({handoff:'review',draft_ready:'review',new:'queued',waiting:'waiting',done:'done'})[c.status] || 'queued',
        result:{text:c.last || ''}
      }]));
      for (const job of dispatch.jobs || []) {
        const thread=threads.get(job.conversation_id);
        // Completed inbox decisions take precedence over stale review jobs.
        if (thread?.state === 'done') continue;
        threads.set(job.conversation_id,{...thread,...job});
      }
      items = [...threads.values()];
    }
    else {
      config = await api('/api/config');items=[];
      $('#settings').innerHTML = settingsForm();
    }
    if (version === loadVersion) { hasLoaded = true; render(); }
  } catch(e) { if (version === loadVersion) { monitorSignature=''; $('#count').textContent = ''; $('#content').innerHTML = `<div class="wb-empty" role="alert"><span class="wb-empty-icon">${glyph(icons.clock)}</span><h2>暂时无法载入</h2><p>${esc(e.message)}</p><button class="wb-button" data-retry>重新加载</button></div>`; } }
  finally { if (version === loadVersion) $('#refresh').disabled = false; }
}
async function openDocument(kind, name, thread) {
  const version = ++docVersion;
  $('#document').classList.toggle('thread-view', Boolean(thread));
  $('#document-title').textContent = thread ? '沟通记录' : name;
  $('#document-kind').textContent = thread ? '沟通记录' : '知识文档';
  $('#document-body').textContent = '正在读取…'; $('#copy-status').textContent=''; documentText='';
  $('#copy-document').disabled = true;
  $('#document').showModal();
  try {
    const data = await api(thread ? '/api/thread?id='+encodeURIComponent(thread) : '/api/doc?kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name));
    if (version !== docVersion) return;
    if (thread) {
      const conversation = data.conversation || data;
      const messages = conversation.messages || [];
      documentText = messages.map(m=>`${m.from}: ${m.text}`).join('\n\n');
      $('#document-body').innerHTML = '<section class="thread-transcript"><h3>对话记录</h3>'+(messages.length ? messages.map(m=>`<article class="wb-message ${m.from==='studio'?'from-studio':'from-creator'}"><small>${esc(m.from === 'studio' ? '运营助手' : '@'+conversation.handle)}${m.at?' · '+esc(eventTime(m.at)):''}</small><p>${esc(m.text)}</p></article>`).join('') : '<p class="wb-muted">暂无消息记录。</p>')+'</section>';
      if (view === 'monitor') {
        $('#document-title').textContent = '@' + conversation.handle;
        const controls=document.createElement('section');
        controls.className='thread-review';
        const awaitingSendResult=needsSendCheck(conversation);
        let reviewNote='核对回复后发送，或标记为已处理。';
        if(conversation.source==='browser'){
          reviewNote='确认后由助手在原网页核对并发送。';
          if(awaitingSendResult){
            reviewNote='发送结果待核对。助手可以回原网页查看。';
          }else if(conversation.send_retryable){
            reviewNote='助手未能开始发送，草稿已保留。可以重新确认发送。';
          }else if(conversation.draft && conversation.draft.revision!==conversation.revision){
            reviewNote='保存草稿后，会话有更新。请查看最新消息，再确认回复。';
          }
        }
        controls.innerHTML=`<h3>审核回复</h3><p class="review-note">${esc(conversation.handoff?.reason || reviewNote)}</p><label for="review-reply">回复给 @${esc(conversation.handle)}</label><textarea id="review-reply" aria-label="回复内容" rows="8" placeholder="输入回复内容…" ${awaitingSendResult?'readonly':''}>${esc(conversation.draft?.text || '')}</textarea><p class="action-error" role="alert"></p><div class="review-actions"><button class="wb-primary" data-action="${awaitingSendResult?'verify':'send'}">${awaitingSendResult?'核对网页发送结果':'确认发送'}</button><button class="wb-button" data-action="resolve">标记已处理</button></div>`;
        const replyInput=controls.querySelector('textarea');
        const draftKey='reply.'+thread;
        const savedReply=window.creatoropsTask.read(draftKey);
        const latest=messages.at(-1);
        const confirmed=conversation.sendTask?.state==='confirmed' ? conversation.sendTask.text : latest?.from==='studio' ? latest.text : null;
        if(conversation.source==='browser' && savedReply?.trim()===confirmed){
          window.creatoropsTask.write(draftKey,null);
        }else if(savedReply!==null){
          replyInput.value=savedReply;
        }
        replyInput.addEventListener('input',()=>window.creatoropsTask.write(draftKey,replyInput.value));
        const sendButton=controls.querySelector('[data-action="send"]');
        const validateReply=()=>{if(sendButton)sendButton.disabled=!replyInput.value.trim();};
        replyInput.addEventListener('input',validateReply);validateReply();
        controls.querySelectorAll('[data-action]').forEach(button=>button.onclick=async()=>{
          controls.querySelectorAll('button').forEach(b=>b.disabled=true);
          try {
            const result=await api('/api/action',{id:thread,action:button.dataset.action,text:replyInput.value,revision:conversation.updatedAt});
            if(result.agent_chat){
              window.creatoropsTask.save('recent_chat',result.agent_chat);
              window.creatoropsOpen('/#chat='+encodeURIComponent(result.agent_chat));
              return;
            }
            window.creatoropsTask.write(draftKey,null);
            $('#document').close();
            await load();
          }catch(error){
            const alert=controls.querySelector('[role="alert"]');
            alert.textContent=error.message;
            if(error.message.includes('新消息') || error.message.includes('会话已更新')){
              const retry=document.createElement('button');
              retry.className='wb-button';
              retry.textContent='查看最新对话';
              retry.onclick=()=>openDocument(null,null,thread);
              alert.append(retry);
            }
          }
          finally{controls.querySelectorAll('button').forEach(b=>b.disabled=false);validateReply();}
        });
        $('#document-body').append(controls);
      }
    } else {
      documentText = data.content;
      $('#document-body').innerHTML = `<article class="document-reading rich-text">${window.creatoropsRichText(documentText)}</article>`;
    }
    $('#copy-document').disabled = !documentText;
  } catch(e) { if (version === docVersion) $('#document-body').textContent=e.message; }
}
$('#search').addEventListener('input',render);
$('#refresh').addEventListener('click',()=>{load();if(view==='connections')window.creatoropsBrowserRefresh?.();});
$('#close-document').addEventListener('click',()=>{docVersion++;$('#document').close();});
$('#document').addEventListener('cancel',()=>{docVersion++;});
$('#copy-document').addEventListener('click',async()=>{
  try { await navigator.clipboard.writeText(documentText); $('#copy-status').textContent='已复制'; }
  catch { $('#copy-status').textContent='请选中文本后复制'; }
});
document.addEventListener('click', event=>{
  const button=event.target.closest('button'); if(!button)return;
  if(button.dataset.filter){filter=button.dataset.filter;$('#filters').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b===button));render();}
  if(button.dataset.doc)openDocument(button.dataset.kind,button.dataset.doc);
  if(button.dataset.thread)openDocument(null,null,button.dataset.thread);
  if(button.hasAttribute('data-retry'))load();
  if(button.hasAttribute('data-read-inbox')){
    button.disabled=true;
    const status=$('#inbox-start-error');
    status.textContent='';
    const prompt='请从已打开的网站读取网页私信，优先使用当前私信页。核实需要处理的会话并保存回复草稿供审核。不要发送。只有无法确定要使用的网站时，才问我平台或页面链接。';
    window.creatoropsTask.submit(prompt,{newChat:true}).catch(error=>{
      status.textContent=error.message;
      button.disabled=false;
    });
  }
  if(button.dataset.template!==undefined){
    const template=templates[Number(button.dataset.template)];
    if(parentOrigin)tellParent({type:'creatorops:draft',text:template.prompt});
    else {documentText=template.prompt;$('#document-title').textContent=template.title;$('#document-body').textContent=documentText;$('#copy-document').disabled=false;$('#document').showModal();}
  }
});
document.addEventListener('submit',async event=>{
  if(event.target.id!=='brand-form')return;event.preventDefault();
  const values=Object.fromEntries(new FormData(event.target));
  const button=event.target.querySelector('button');button.disabled=true;
  try {
    config=await api('/api/config',values);
    for(const key of Object.keys(values)) event.target.elements.namedItem(key).value=config[key];
    $('#save-status').textContent='资料已保存';
  }
  catch(e){$('#save-status').textContent=e.message;}
  finally {button.disabled=false;}
});
load();

if(view==='monitor'&&params.get('thread'))openDocument(null,null,params.get('thread'));
