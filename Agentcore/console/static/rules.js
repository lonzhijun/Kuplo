/* 剧本：目标与阶段、场景剧本、说话风格（图灵测试）、值班手册。 */
(() => {
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const api = window.creatoropsClient.request;
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  const flash = (el, text) => { el.textContent = text; setTimeout(() => { if (el.textContent === text) el.textContent = ''; }, 2500); };
  const rich = text => window.creatoropsRichText ? window.creatoropsRichText(text) : `<pre>${esc(text)}</pre>`;
  let identityScope='shared', profileKey='', profiles={}, sharedIdentity={}, channelOptions=[];
  const identityKeys=['identity','signature','name','address','language'];

  /* Tabs */
  const show = tab => {
    document.querySelectorAll('[data-tab]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tab === tab)));
    document.querySelectorAll('[data-panel]').forEach(p => {
      const entering = p.hidden && p.dataset.panel === tab;
      p.hidden = p.dataset.panel !== tab;
      if (entering) window.kuploMotion?.arrive(p);
    });
    history.replaceState(null, '', '#' + tab);
    window.creatoropsHostShell?.syncURL(location.href, window);
  };
  document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => show(b.dataset.tab));
  window.addEventListener('hashchange', () => show(['goal','scenes','style','manual'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'goal'));

  /* List editors (stages, hand-offs) */
  const listItem = (value = '') => `<li><input value="${esc(value)}"><button type="button" class="btn-icon" data-up aria-label="上移"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5 M6 11l6-6 6 6"/></svg></button><button type="button" class="btn-icon" data-del aria-label="删除"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12 M18 6 6 18"/></svg></button></li>`;
  const fillList = (id, items) => { $('#' + id).innerHTML = (items.length ? items : ['']).map(listItem).join(''); };
  const readList = id => [...document.querySelectorAll(`#${id} input`)].map(i => i.value.trim()).filter(Boolean);
  const form = $('#goal-form');
  const goalValues = () => ({
    goal: form.goal.value, done: form.done.value,
    stages: readList('stages'), handoff: readList('handoff')
  });
  let savedGoal;
  function updateGoal() {
    const values = goalValues();
    const dirty = savedGoal && savedGoal !== JSON.stringify(values);
    $('#goal-summary').textContent = (dirty ? '尚未保存 · ' : '') +
      `${values.stages.length} 个阶段 · ${values.handoff.length} 条交接规则`;
    $('#goal-summary').classList.toggle('dirty', Boolean(dirty));
    $('#goal-saved').textContent = '';
  }
  function labelRows(list) {
    const stages = list.id === 'stages';
    list.querySelectorAll('input').forEach((input, index) => {
      input.setAttribute('aria-label', (stages ? '推进阶段 ' : '交接情况 ') + (index + 1));
      input.placeholder = stages ? (['例如，确认合作意向','例如，商量到店时间','例如，确认预约信息'][index] || '下一步做什么？') : '例如，对方提出额外的拍摄费用';
    });
  }
  form.addEventListener('input', updateGoal);
  document.querySelectorAll('[data-add]').forEach(b => b.onclick = () => {
    const list = $('#' + b.dataset.add);
    list.insertAdjacentHTML('beforeend', listItem());
    labelRows(list);
    list.lastElementChild.querySelector('input').focus();
    window.kuploMotion?.arrive(list.lastElementChild);
  });
  document.querySelectorAll('.list-edit').forEach(list => list.onclick = e => {
    const li = e.target.closest('li');
    if (!li || !e.target.closest('button')) return;
    const settle = window.kuploMotion?.rows(list, 'li');
    if (e.target.closest('[data-del]')) li.remove();
    if (e.target.closest('[data-up]') && li.previousElementSibling) list.insertBefore(li, li.previousElementSibling);
    labelRows(list);
    updateGoal();
    settle?.();
  });

  /* Choice controls (seg + cards) bound to style fields */
  const choices = {};
  const setChoice = (key, value) => {
    choices[key] = value;
    document.querySelectorAll(`[data-choice="${key}"] [data-value]`).forEach(b => b.setAttribute('aria-pressed', String(b.dataset.value === value)));
    document.querySelectorAll('[data-show]').forEach(el => { const [k, vals] = el.dataset.show.split(':'); if (k === key) el.hidden = !vals.split(',').includes(value); });
  };
  document.querySelectorAll('[data-choice]').forEach(group => group.onclick = e => { const b = e.target.closest('[data-value]'); if (b) setChoice(group.dataset.choice, b.dataset.value); });

  function captureIdentity(){
    const form=$('#style-form'),value={};
    identityKeys.forEach(k=>value[k]=['signature','language'].includes(k)?choices[k]:form[k].value);
    if(profileKey)profiles[profileKey]={...profiles[profileKey],...value,label:channelOptions.find(c=>(c.id||c.name)===profileKey)?.name||profiles[profileKey]?.label||profileKey};
    else sharedIdentity=value;
  }
  function paintIdentity(){
    const form=$('#style-form'),value={...sharedIdentity,...(profileKey?profiles[profileKey]||{}:{})};
    ['identity','name','address'].forEach(k=>form[k].value=value[k]||'');
    ['signature','language'].forEach(k=>setChoice(k,value[k]));
    $('#identity-platform-field').hidden=identityScope!=='platform';
    $('#identity-scope-hint').textContent=identityScope==='shared'?'所有平台共用以下身份和回复语言':'选择平台设置身份和回复语言；未单独设置的平台沿用共用默认值，其他语气设置仍共用';
    $('#identity-scope').querySelectorAll('[data-scope]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scope===identityScope)));
  }
  function paintPlatforms(){
    const known=new Map(channelOptions.map(c=>[c.id||c.name,c.name||new URL(c.url).hostname]));
    Object.entries(profiles).forEach(([key,value])=>{if(!known.has(key))known.set(key,value.label||key);});
    $('#identity-platform').innerHTML='<option value="">共用默认身份</option>'+[...known].map(([key,label])=>`<option value="${esc(key)}">${esc(label)}</option>`).join('');
    $('#identity-platform').value=profileKey;
  }
  $('#identity-scope').onclick=e=>{const b=e.target.closest('[data-scope]');if(!b)return;captureIdentity();identityScope=b.dataset.scope;if(identityScope==='shared')profileKey='';paintPlatforms();paintIdentity();};
  $('#identity-platform').onchange=e=>{captureIdentity();profileKey=e.target.value;paintIdentity();};
  api('/api/autopilot').then(d=>{channelOptions=d.config?.channels||[];paintPlatforms();}).catch(()=>{});

  function render(d) {
    const g = d.goal, f = $('#goal-form');
    f.goal.value = g.goal; f.done.value = g.done; fillList('stages', g.stages); fillList('handoff', g.handoff);
    labelRows($('#stages')); labelRows($('#handoff'));
    savedGoal = JSON.stringify(goalValues());
    updateGoal();
    const s = d.style, sf = $('#style-form');
    for (const k of ['identity', 'name', 'address', 'emoji_set', 'notes', 'max_sentences']) sf[k].value = s[k] ?? '';
    sf.avoid.value = (s.avoid || []).join('\n'); sf.split.checked = !!s.split;
    for (const k of ['signature', 'language', 'tone', 'length', 'emoji', 'ai_question']) setChoice(k, s[k]);
    sharedIdentity=Object.fromEntries(identityKeys.map(k=>[k,s[k]]));profiles=structuredClone(s.platform_profiles||{});identityScope=s.identity_scope||'shared';profileKey='';paintPlatforms();paintIdentity();
    renderScenes(d);
    loadDoc('02-turing.md', '#style-preview'); loadDoc('00-autopilot.md', '#manual');
  }
  function renderScenes(d) {
    const scenes = d.playbook.filter(p => !p.system);
    $('#scenes').innerHTML = scenes.length ? scenes.map(p => `<button type="button" class="scene" data-name="${esc(p.name)}"><span class="scene-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z M14 3v5h5 M9 13h7 M9 17h5"/></svg></span><span><strong>${esc(p.title)}</strong><small>${p.lines} 行 · ${esc(p.name)}</small></span><svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></button>`).join('') : '<p class="empty-line">还没有场景剧本，点"新建场景"开始写。</p>';
    document.querySelectorAll('.scene').forEach(b => b.onclick = () => openScene(b.dataset.name));
  }
  const loadDoc = (name, target) => api('/api/content/doc?kind=playbook&name=' + encodeURIComponent(name)).then(d => { $(target).innerHTML = rich(d.text.replace(/^>.*\n/m, '')); }).catch(() => {});
  const load = (paint = render) => api('/api/content').then(paint).catch(e => notify(e.message));

  $('#goal-form').onsubmit = async ev => {
    ev.preventDefault();
    const values = goalValues();
    const feedback = $('#goal-saved');
    feedback.classList.add('save-error');
    // Keep the server's playbook limits visible instead of silently losing the tail.
    if ([values.goal, values.done].some(text => [...text.trim()].length > 1000))
      return flash(feedback, '目标和达成条件各限 1000 字');
    if ([values.stages, values.handoff].some(list => list.length > 20))
      return flash(feedback, '阶段和交接规则各限 20 条');
    if ([...values.stages, ...values.handoff].some(text => [...text].length > 300))
      return flash(feedback, '每条阶段或交接规则限 300 字');
    const button = form.querySelector('[type=submit]');
    if (button.disabled) return;
    button.disabled = true;
    try {
      await api('/api/content/goal', values);
      savedGoal = JSON.stringify(values);
      updateGoal();
      feedback.classList.remove('save-error');
      if (savedGoal === JSON.stringify(goalValues())) flash(feedback, '已保存');
    } catch (e) { flash($('#goal-saved'), e.message); }
    finally { button.disabled = false; }
  };
  $('#style-form').onsubmit = async ev => {
    ev.preventDefault(); const f = ev.target;captureIdentity();
    const body = {identity: f.identity.value, name: f.name.value, address: f.address.value, emoji_set: f.emoji_set.value, notes: f.notes.value,
      max_sentences: Number(f.max_sentences.value) || 3, avoid: f.avoid.value, split: f.split.checked, ...choices,...sharedIdentity,identity_scope:identityScope,platform_profiles:profiles};
    try { await api('/api/content/style', body); flash($('#style-saved'), '已保存，立即生效'); loadDoc('02-turing.md', '#style-preview'); }
    catch (e) { flash($('#style-saved'), e.message); }
  };

  /* Scenario editor */
  const dlg = $('#scene-dialog'), sform = $('#scene-form');
  let editing = null;
  async function openScene(name) {
    editing = name || null; $('#scene-note').textContent = '';
    sform.name.value = name ? name.replace(/\.md$/, '') : ''; sform.text.value = '';
    sform.keywords.value = '';
    $('#scene-delete').hidden = !name;
    if (name) {
      try {
        const text = (await api('/api/content/doc?kind=playbook&name=' + encodeURIComponent(name))).text;
        const marker = text.match(/^<!-- 场景关键词[：:]([^<>\n]+)-->[ \t]*\r?\n?/);
        sform.keywords.value = marker ? marker[1].trim() : '';
        sform.text.value = marker ? text.slice(marker[0].length) : text;
      } catch (e) { notify(e.message); return; }
    }
    dlg.showModal();
  }
  $('#new-scene').onclick = () => openScene(null);
  sform.onsubmit = async ev => {
    ev.preventDefault();
    const name = sform.name.value.trim().replace(/\.md$/, '') + '.md';
    try {
      const keywords = sform.keywords.value.trim();
      if (/[<>]/.test(keywords)) throw Error('关键词不能包含尖括号');
      const prefix = keywords ? `<!-- 场景关键词：${keywords} -->\n` : '';
      await api('/api/content/doc', {kind: 'playbook', name, text: prefix + (sform.text.value || `# ${name.replace(/\.md$/, '')}\n`)});
      if (editing && editing !== name) await api('/api/content/doc/delete', {kind: 'playbook', name: editing});
      dlg.close(); load(renderScenes); notify('场景已保存');
    } catch (e) { $('#scene-note').textContent = e.message; }
  };
  $('#scene-delete').onclick = async () => {
    if (!editing || !confirm('删除这个场景剧本？')) return;
    try { await api('/api/content/doc/delete', {kind: 'playbook', name: editing}); dlg.close(); load(renderScenes); } catch (e) { notify(e.message); }
  };
  document.querySelectorAll('dialog [data-close]').forEach(b => b.onclick = () => b.closest('dialog').close());

  /* Ask the agent to rewrite the playbook */
  window.kuploAssistant($('#ask-dialog'), {hint: '想改剧本？点我交给库宝'});
  const askInput = $('#ask-form textarea');
  askInput.value = window.creatoropsTask.read('rules_draft', '');
  askInput.addEventListener('input', () => window.creatoropsTask.write('rules_draft', askInput.value));
  $('#ask-form').onsubmit = async ev => {
    ev.preventDefault(); const text = ev.target.text.value.trim(); if (!text) return;
    const prompt = '请根据我下面的说明，直接修改我的剧本和说话风格（不用再问我确认）：\n' + text +
      '\n\n剧本在 $CREATOROPS_CONTENT/playbook/：目标与阶段用 workflow.py --action content-goal 保存，说话风格用 --action content-style 保存，' +
      '场景剧本用 --action content-doc 写成 markdown 文件；知识库事实写进 $CREATOROPS_CONTENT/knowledge/。改完简单告诉我改了哪些。';
    const button = ev.submitter || ev.target.querySelector('[type=submit]'); button.disabled = true; $('#ask-error').textContent = '';
    try { await window.creatoropsTask.submit(prompt, {newChat: true}); }
    catch (e) { $('#ask-error').textContent = e.message; }
    finally { button.disabled = false; }
  };

  $('#reset').onclick = async () => {
    if (!confirm('把目标、阶段、说话风格和场景剧本恢复成通用模板？知识库不受影响。')) return;
    try { render(await api('/api/content/reset', {})); notify('已恢复成通用模板'); } catch (e) { notify(e.message); }
  };

  show(['goal', 'scenes', 'style', 'manual'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'goal');
  load();
})();
