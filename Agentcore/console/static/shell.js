/* A persistent rail with independent page lifecycles. Keep the visible page
   until its replacement has loaded: no blank frame and no polling leaks. */
(() => {
  const host = document.querySelector('#app-content');
  const paths = new Set(['/', '/overview', '/rules', '/autopilot', '/bots', '/discovery',
    '/static/web.html', '/static/index.html', '/static/rules.html',
    '/static/autopilot.html', '/static/bots.html', '/static/discovery.html', '/static/workbench.html']);
  const local = value => { const u = new URL(value, location.href); return u.origin === location.origin && paths.has(u.pathname) ? u : null; };
  const view = url => {
    const u = new URL(url, location.href);
    return u.pathname.includes('workbench') ? u.searchParams.get('view') || 'library'
      : ({'/':'home','/static/web.html':'home','/bots':'bots','/static/bots.html':'bots','/autopilot':'monitor','/static/autopilot.html':'monitor',
          '/rules':'rules','/static/rules.html':'rules','/discovery':'discovery','/static/discovery.html':'discovery',
          '/overview':'dashboard','/static/index.html':'dashboard'}[u.pathname] || 'home');
  };
  document.body.dataset.view = view(location.href);
  let active, pending, serial = 0, modalObserver;
  let trail = [location.href], cursor = 0;
  const blocked = () => Boolean(document.querySelector('dialog:modal') || active?.contentDocument?.querySelector('dialog:modal'));
  const notifyNavigation = () => window.webkit?.messageHandlers?.kuploNavigation?.postMessage({
    canBack: cursor > 0, canForward: cursor < trail.length - 1,
    collapsed: document.documentElement.classList.contains('rail-collapsed'),
    theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
    blocked: blocked(),
  });
  const commit = (url, {replace, pop, traversal}) => {
    const href = String(url);
    if (traversal !== undefined) cursor = traversal;
    else if (pop) {
      const found = trail.lastIndexOf(href);
      if (found >= 0) cursor = found;
      else { trail = [href]; cursor = 0; }
    } else if (replace) trail[cursor] = href;
    else if (trail[cursor] !== href) { trail = trail.slice(0, cursor + 1); trail.push(href); cursor++; }
    if (!pop && location.href !== href) history[replace || traversal !== undefined ? 'replaceState' : 'pushState'](null, '', url);
  };
  const syncModal = () => {
    const ownModal = document.querySelector('dialog:modal');
    const modal = ownModal || active?.contentDocument?.querySelector('dialog:modal');
    if (modal) {
      document.body.classList.add('child-modal-open');
      const owner = ownModal ? window : active.contentWindow;
      document.body.style.setProperty('--child-modal-backdrop', owner.getComputedStyle(modal, '::backdrop').backgroundColor);
    } else {
      document.body.classList.remove('child-modal-open');
    }
    document.querySelectorAll('.ui-rail, .ui-peek, .ui-menu-btn, .ui-edge, .ui-scrim').forEach(surface => { surface.inert = Boolean(modal); });
    notifyNavigation();
  };
  const syncRail = () => {
    document.body.dataset.view = view(location.href);
    document.querySelectorAll('.ui-rail a').forEach(a => {
      const u = local(a.href);
      const selected = u && (a.classList.contains('ui-task') ? u.hash === location.hash && view(location.href) === 'home'
        : !a.classList.contains('ui-brand') && view(u) === view(location.href));
      if (selected) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    document.body.classList.remove('rail-open');
    notifyNavigation();
  };
  const theme = frame => {
    if (!frame?.contentDocument) return;
    const value = document.documentElement.dataset.theme;
    frame.contentDocument.documentElement.dataset.theme = value;
    frame.contentWindow.postMessage({type:'creatorops:request-theme',theme:value}, location.origin);
  };
  async function navigate(value, {replace = false, pop = false, traversal} = {}) {
    const url = local(value); if (!url) return;
    // Hash changes inside the chat should keep the existing conversation view.
    if (active && active.contentWindow.location.pathname === url.pathname && active.contentWindow.location.search === url.search) {
      serial++; pending?.remove(); pending = null; host.removeAttribute('aria-busy');
      commit(url, {replace, pop, traversal});
      const child = active.contentWindow, previous = child.location.href;
      if (child.location.hash !== url.hash) {
        child.history.replaceState(null, '', url);
        child.dispatchEvent(new child.HashChangeEvent('hashchange', {oldURL:previous,newURL:url.href}));
      }
      syncRail(); return active.contentWindow;
    }
    const own = ++serial;
    pending?.remove();
    const frame = document.createElement('iframe');
    pending = frame;
    frame.className = 'app-frame app-frame-pending';
    frame.title = '工作区'; frame.setAttribute('aria-hidden', 'true'); frame.inert = true;
    host.setAttribute('aria-busy', 'true');
    // A slow image must not hold the workspace behind an inert frame.
    let probe, deadline;
    const loaded = new Promise(resolve => {
      const ready = () => {
        const doc=frame.contentDocument;
        if(doc?.querySelector('main') && doc.readyState!=='loading')resolve();
      };
      frame.onload=resolve;
      probe=setInterval(ready,50);
      deadline=setTimeout(resolve,15000);
    });
    frame.src = url.href; host.append(frame);
    await loaded;
    clearInterval(probe);clearTimeout(deadline);
    if (own !== serial) return;
    const doc = frame.contentDocument;
    if (!doc?.querySelector('main')) {
      frame.remove(); pending = null; host.removeAttribute('aria-busy');
      window.creatoropsNotify?.('页面暂时无法打开，请重试'); return;
    }
    theme(frame);
    // Let decorative assets finish independently of navigation.
    for (const img of doc.images) img.decoding='async';
    if (own !== serial) return;
    const switching = Boolean(active);
    active?.remove(); active = frame; pending = null;
    frame.classList.remove('app-frame-pending'); frame.removeAttribute('aria-hidden'); frame.inert = false;
    host.removeAttribute('aria-busy');
    if (switching) window.kuploMotion?.page(frame, traversal === undefined ? 0 : Math.sign(traversal - cursor));
    const committed = local(frame.contentWindow.location.href) || url;
    commit(committed, {replace, pop, traversal});
    document.title = doc.title; syncRail();
    modalObserver?.disconnect();
    if (doc.body) {
      modalObserver = new MutationObserver(syncModal);
      modalObserver.observe(doc.body, {subtree:true, childList:true, attributes:true, attributeFilter:['open']});
      syncModal();
    }
    // Child title and chat URL can change after an asynchronous response.
    new MutationObserver(() => document.title = doc.title).observe(doc.querySelector('title'), {childList:true,subtree:true,characterData:true});
    return frame.contentWindow;
  }
  const go = offset => {
    const next = cursor + offset;
    if (next < 0 || next >= trail.length || blocked()) return;
    return navigate(trail[next], {traversal:next});
  };
  window.creatoropsShell = {navigate, view, back: () => go(-1), forward: () => go(1), notifyNavigation, blocked, canNavigate: value => Boolean(local(value)), syncURL(url, source) {
    if (source && source !== active?.contentWindow) return;
    const next = local(url); if (!next) return;
    commit(next, {replace:true}); syncRail(); window.creatoropsRefreshTasks?.();
  }};
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const a = event.target.closest('a[href]');
    if (!a || a.target || a.hasAttribute('download') || !local(a.href)) return;
    event.preventDefault(); navigate(a.href);
  });
  window.addEventListener('popstate', () => navigate(location.href, {pop:true}));
  window.addEventListener('creatorops:theme', () => { theme(active); theme(pending); notifyNavigation(); });
  window.addEventListener('message', event => {
    if (event.origin !== location.origin || event.source !== active?.contentWindow) return;
    if (event.data?.type === 'creatorops:navigate') window.creatoropsNavigate(event.data.view);
    if (event.data?.type === 'creatorops:browser-present') window.webkit?.messageHandlers?.kuploBrowser?.postMessage({action:'present'});
    if (event.data?.type === 'creatorops:url') window.creatoropsShell.syncURL(event.data.url, event.source);
  });
  window.creatoropsNewTask = async () => {
    const child = await navigate('/'); child?.creatoropsNewTask?.();
  };
  new MutationObserver(syncModal).observe(document.body, {subtree:true, childList:true, attributes:true, attributeFilter:['open']});
  navigate(location.href, {replace:true});
})();
