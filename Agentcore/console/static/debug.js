/* 值班调试: duty internals from /api/debug, refreshed every few seconds. */
(() => {
  const $ = s => document.querySelector(s);
  const api = (path, body) => window.creatoropsClient.request(path, body);
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const time = iso => { try { return new Date(iso).toLocaleTimeString('zh-CN', {hour12:false}); } catch { return ''; } };
  const secs = n => n == null ? '—' : n < 0 ? '已到' : n < 90 ? `${n} 秒` : `${Math.round(n / 60)} 分钟`;

  const STATUS = {off:'值班关着', watching:'值班中', working:'正在处理', waiting_to_send:'等阅读间隔', sleeping:'不在值班时段',
    blocked:'被挡住了', paused:'浏览器由你接管', waiting:'等浏览器空闲', error:'出错'};
  const JOB = {queued:'排队', thinking:'工位在想', ready:'待发送', sending:'发送中', sent:'已发送', handoff:'交给你', skipped:'不用回',
    achieved:'已达成', failed:'发送失败', cancelled:'已取消', rehearsed:'演练'};
  const KIND = {probe:'探测收件箱', scan_start:'库宝开始巡视', dispatch:'派单', identity_corrected:'纠正会话身份', desk_start:'工位开始',
    desk_decision:'工位决定', report:'库宝上报', send_start:'开始发送', send_phase:'发送步骤', send_end:'发送结束',
    sender_report:'发送方上报', submit_refused:'拒绝提交', holding_queued:'安排过渡话', approved:'你确认了回复',
    resolved:'你处理了交接', verified:'你核对了发送', run_end:'浏览器任务结束', status:'状态变化', error:'出错'};
  // Fields worth showing per trace row, in order; everything else stays in the copied JSON.
  const FIELDS = ['recipient','channel','job','outcome','reason','action','severity','reported_type','room','phase','mode','dry_run',
    'changed','candidates','result','note','decision','status','error','reported','used','text','chat_state','seconds','run_kind'];

  let data = null, filter = '';
  const seen = {};
  const fmt = v => typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v);

  function cards(d) {
    const live = d.run ? `${d.run.kind === 'scan' ? '库宝巡视' : d.run.kind === 'direct' ? '程序直接发送' : '模型发送'} · ${secs(Math.round(Date.now() / 1000 - d.run.started))}` : '空闲';
    const card = (label, value, hint = '') => `<div class="debug-card"><dt>${label}</dt><dd>${esc(value)}</dd>${hint ? `<p>${esc(hint)}</p>` : ''}</div>`;
    const warnings = [];
    if (!d.content.goal) warnings.push('剧本里还没写总目标：正式值班开不起来，演练可以');
    if (!d.content.knowledge_docs) warnings.push('知识库是空的，缺事实的问题都会交给你');
    if (d.config.dry_run) warnings.push('演练模式开着：不会真的发出任何消息');
    const usage = (name, u) => {
      if (!u) return '';
      const rate = u.prompt_tokens ? Math.round(100 * u.prompt_cache_hit_tokens / u.prompt_tokens) + '%' : '—';
      return card(name, u.calls + ' 次', '本次启动后 · 输入 ' + u.prompt_tokens + ' · 输出 ' + u.completion_tokens
        + ' · 缓存命中 ' + rate + (u.fallback == null ? '' : ' · 转完整工位 ' + u.fallback));
    };
    $('#cards').innerHTML = card('值班', d.config.on ? (STATUS[d.status] || d.status) : '值班关着', d.note)
      + card('浏览器', d.browser.state, d.browser.owner ? `占用：${d.browser.owner}` : (d.browser.message || ''))
      + card('当前任务', live)
      + usage('轻量工位请求', d.bot_usage)
      + usage('值班 Agent 用量上报', d.agent_usage)
      + card('群聊策略', d.config.groups === 'mentions' ? '被 @ 时起草' : '仅归档', `过渡话 ${d.config.holding_after_minutes || 0} 分钟后`)
      + (warnings.length ? `<div class="debug-card debug-warn"><dt>注意</dt>${warnings.map(w => `<p>${esc(w)}</p>`).join('')}</div>` : '');
    $('#dry-run').checked = !!d.config.dry_run;
  }

  function channels(d) {
    $('#channels').innerHTML = d.channels.map(c => `<div class="debug-channel">
      <div class="debug-channel-head"><strong>${esc(c.name)}</strong><span>${c.enabled ? '' : '已停用'}</span></div>
      <dl class="debug-kv">
        <div><dt>上次巡视</dt><dd>${c.last_scan_ago == null ? '—' : secs(c.last_scan_ago) + '前'}</dd></div>
        <div><dt>下次探测</dt><dd>${secs(c.next_poll_in)}</dd></div>
        <div><dt>预约巡视</dt><dd>${c.wake_in == null ? '—' : secs(c.wake_in)}${c.wake_reason ? ` · ${esc(c.wake_reason)}` : ''}</dd></div>
        <div><dt>识别到的行</dt><dd>${c.inventory}</dd></div>
        <div><dt>列表指纹</dt><dd><code>${esc(c.fingerprint || '—')}</code></dd></div>
      </dl>
      ${c.candidates?.length ? `<details><summary>待处理候选 ${c.candidates.length}</summary><ul class="debug-list">${c.candidates.map(i => `<li><b>${esc(i.recipient)}</b> ${i.mention ? '<span class="debug-tag">群聊 @</span>' : ''} <span>${esc(i.preview || '')}</span></li>`).join('')}</ul></details>` : '<p class="debug-muted">没有待处理的单聊候选</p>'}
    </div>`).join('') || '<p class="debug-muted">还没有添加收件箱</p>';
  }

  function jobs(d) {
    $('#jobs-count').textContent = d.jobs.length || '';
    $('#jobs').innerHTML = '<thead><tr><th>更新</th><th>对象</th><th>状态</th><th>细节</th><th>回复</th></tr></thead><tbody>' + d.jobs.map(j => {
      const detail = [j.kind && j.kind !== 'reply' ? j.kind : '', j.send_phase && `阶段 ${j.send_phase}`, j.direct_failed && `退回模型：${j.direct_failed}`,
        j.reason, j.severity && `分级 ${j.severity}`, j.group_draft && '群聊草稿', j.approved_by_user && '你已确认', j.worker && `工位 ${j.worker}`,
        j.sender && `发送 ${j.sender}`].filter(Boolean);
      return `<tr><td>${time(j.updated)}</td><td>@${esc(j.recipient)}<small>${esc(j.id)}</small></td><td><span class="debug-status" data-s="${esc(j.status)}">${esc(JOB[j.status] || j.status)}</span></td><td>${detail.map(x => `<div>${esc(x)}</div>`).join('')}</td><td>${esc(j.reply || j.draft || '')}</td></tr>`;
    }).join('') + '</tbody>';
  }

  function trace(d) {
    const rows = d.trace.filter(t => !filter || JSON.stringify(t).toLowerCase().includes(filter));
    $('#trace').innerHTML = rows.slice(0, 200).map(t => {
      const bits = FIELDS.filter(k => t[k] != null && t[k] !== '').map(k => `<span><i>${k}</i>${esc(fmt(t[k]))}</span>`).join('');
      return `<li data-kind="${esc(t.kind)}"><time>${time(t.at)}</time><b>${esc(KIND[t.kind] || t.kind)}</b>${bits}</li>`;
    }).join('') || '<li class="debug-muted">还没有记录。打开值班后，每一步都会出现在这里。</li>';
  }

  function convs(d) {
    $('#convs-count').textContent = d.conversations.length || '';
    $('#convs').innerHTML = '<thead><tr><th>对象</th><th>类型</th><th>状态</th><th>会话标识</th><th>说明</th></tr></thead><tbody>' + d.conversations.map(c =>
      `<tr><td>@${esc(c.recipient)}${c.aliases?.length ? `<small>又名 ${esc(c.aliases.join('、'))}</small>` : ''}</td><td>${esc({direct:'单聊', group:'群聊', suspected_group:'疑似群聊', unknown:'未确认'}[c.room] || c.room)}${c.type_confirmed_by_user ? '<small>你确认过</small>' : ''}</td><td>${esc(c.status)}</td><td><code>${esc((c.thread_refs || []).map(r => r.split('|').pop()).join('\n') || '—')}</code></td><td>${esc(c.handoff_reason || c.note || c.stage || '')}</td></tr>`).join('') + '</tbody>';
  }

  async function load() {
    try {
      data = await api('/api/debug');
      if (data.error) throw Error(data.error);
      $('#debug-error').hidden = true;
      // Redraw only what changed: a refresh must not move what you are reading.
      const parts = {cards: [data.status, data.note, data.config, data.browser, data.run, data.content], channels: data.channels,
                     jobs: data.jobs, trace: [data.trace, filter], convs: data.conversations};
      const draw = {cards, channels, jobs, trace, convs};
      for (const [name, value] of Object.entries(parts)) {
        const sig = JSON.stringify(value);
        if (seen[name] !== sig) { seen[name] = sig; draw[name](data); }
      }
    } catch (error) {
      const box = $('#debug-error'); box.hidden = false; box.textContent = '读取失败：' + error.message;
    }
  }

  $('#filter').oninput = e => { filter = e.target.value.trim().toLowerCase(); if (data) trace(data); };
  $('#dry-run').onchange = async e => {
    const on = e.target.checked;
    try {
      const result = await api('/api/autopilot', {dry_run: on});
      if (result.error) throw Error(result.error);
      notify(on ? '演练模式已打开：会走完核对和填写，但不会按发送' : '演练模式已关闭：回复会真的发出');
      load();
    } catch (error) { e.target.checked = !on; notify(error.message); }
  };
  $('#wake').onclick = async () => {
    try { const r = await api('/api/autopilot/wake', {}); if (r.error) throw Error(r.error); notify('已让助手现在检查收件箱'); load(); }
    catch (error) { notify(error.message); }
  };
  $('#copy').onclick = async () => {
    if (!data) return;
    const text = JSON.stringify(data, null, 2);
    try { await navigator.clipboard.writeText(text); notify('已复制调试信息，可以直接粘贴给开发者'); }
    catch { notify('复制失败，请手动选择'); }
  };
  load();
  setInterval(() => { if (!document.hidden) load(); }, 3000);
})();
