/* 需要你处理 · everything the assistant can't decide, in one list.
   Two kinds come from /api/overview: a website asking for verification (it lives in a task),
   and a DM the duty desk handed over (open it, handle it, hand it back).
   The duty log and figures come from /api/autopilot. */
(() => {
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  const api = window.creatoropsClient.request;
  const clock = iso => { try { return new Date(iso).toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'}); } catch { return ''; } };
  const initial = name => esc((String(name || '?').replace(/^@/, '')[0] || '?').toUpperCase());
  const icon = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const SHIELD = 'M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z M9 12l2 2 4-4';
  // "@Michazo：需要人工：对方…" → "对方…": the name is already in the row title.
  const reasonOf = h => String(h.reason || '').replace(/^@\S+?[：:]\s*/, '').replace(/^需要人工[：:]\s*/, '') || '助手拿不准，想请你看一下';

  let sig = '', activity = [], showAll = false;
  /* Duty log: collapsible, remembers its state; shows the latest few until asked for all. */
  const LOG_KEY = 'kuplo.logOpen', LOG_SHORT = 6;
  const setLog = open => {
    $('#log-panel').dataset.open = String(open);
    $('#log-toggle').setAttribute('aria-expanded', String(open));
    $('#log-body').hidden = !open;
  };
  try { setLog(localStorage.getItem(LOG_KEY) !== 'false'); } catch { setLog(true); }
  $('#log-toggle').onclick = () => { const open = $('#log-body').hidden; setLog(open); try { localStorage.setItem(LOG_KEY, String(open)); } catch {} };
  function paintLog() {
    const list = showAll ? activity.slice(0, 50) : activity.slice(0, LOG_SHORT);
    $('#log-count').textContent = activity.length || '';
    $('#duty-log').innerHTML = list.length ? list.map(a => `<li data-kind="${esc(a.kind)}"><time>${clock(a.at)}</time><span>${esc(a.text)}</span></li>`).join('') : '<li class="log-empty">打开值班后，这里会记下每一次回复和交接</li>';
    const more = $('#log-more');
    more.hidden = activity.length <= LOG_SHORT;
    more.textContent = showAll ? '收起' : `查看全部 ${Math.min(activity.length, 50)} 条`;
  }
  $('#log-more').onclick = () => { showAll = !showAll; paintLog(); };
  function row(h) {
    if (h.kind === 'browser_verification') return `<article class="list-row need-row">
      <span class="need-mark warn">${icon(SHIELD)}</span>
      <div class="need-main">
        <div class="need-title"><strong>网页验证</strong><span class="meta">${esc(h.site || '')}</span>${h.parked ? '<span class="pill">已暂存</span>' : ''}</div>
        <p>${esc(reasonOf(h))}</p>
      </div>
      <div class="need-actions">${window.creatoropsHandoff.controls(h)}</div>
    </article>`;
    return `<article class="list-row need-row">
      <span class="avatar">${initial(h.recipient)}</span>
      <div class="need-main">
        <div class="need-title"><strong>@${esc(h.recipient)}</strong><span class="meta">${esc(h.site || '')}</span></div>
        <p>${esc(reasonOf(h))}</p>
      </div>
      <div class="need-actions">
        ${h.url ? `<a class="wb-button btn-sm" href="${esc(h.url)}" target="_blank" rel="noopener" data-handoff="${esc(JSON.stringify({kind:h.kind,id:h.id}))}">打开私信</a>` : ''}
        ${window.creatoropsHandoff.controls(h)}
      </div>
    </article>`;
  }

  function render(ov, ap) {
    const items = ov.handoffs || [], n = items.length;
    const on = !!ap?.config?.on;
    $('#duty-dot').dataset.on = String(on);
    $('#duty-text').textContent = on ? (ap.status === 'paused' ? '浏览器由你接管，交还后继续值班' : ap.status === 'blocked' ? '值班在等待你处理，请打开私信值班查看' : '值班中，其余私信由助手处理') : '值班关着';
    document.title = (n ? `(${n}) ` : '') + '需要你处理 · Kuplo';

    $('#hero-art').src = `/static/art/${n ? 'handoff' : 'all-clear'}.webp`;
    $('#hero-title').textContent = n ? `有 ${n} 件事等你决定` : '别担心。一切正常！';
    $('#hero-note').textContent = n ? '处理完点“交还助手”，它会接着推进这段对话' : '助手处理不了、或者网页要求验证的事，都会放在这里';
    const counts = ap?.counts || {};
    $('#figures').innerHTML = [['已回复', ap?.handled], ['跟进中', counts.active], ['已达成', counts.achieved]]
      .map(([k, v]) => `<div><dt>${k}</dt><dd>${v ?? '—'}</dd></div>`).join('');

    $('#list-count').textContent = n || '';
    $('#needs-list').hidden = !n;
    $('#needs-list').innerHTML = items.map(row).join('');

    activity = ap?.activity || [];
    paintLog();
  }

  const live = window.creatoropsClient.watch({interval:4000, next(status) {
    if (status.errors?.overview) throw Error(status.errors.overview);
    const ov = status.overview, ap = status.duty || null;
    const next = JSON.stringify([ov.handoffs, ap && [ap.config?.on, ap.status, ap.handled, ap.counts, ap.activity]]);
    if (next !== sig) { render(ov, ap); sig = next; }
    $('#connection-error').hidden = true;
  }, error() {
    const box = $('#connection-error'); box.hidden = false;
    box.innerHTML = `暂时连不上本机服务，显示的是上次的内容 <button type="button" id="retry">重试</button>`;
    $('#retry').onclick = load;
  }});
  const load = () => live.refresh();

  document.addEventListener('click', async ev => {
    const b = ev.target.closest('[data-resolve]');
    if (!b) return;
    b.disabled = true;
    try { await api('/api/autopilot/resolve', {key: b.dataset.resolve}); notify('已交还助手，它会接着处理'); sig = ''; load(); }
    catch (e) { b.disabled = false; notify(e.message); }
  });

})();
