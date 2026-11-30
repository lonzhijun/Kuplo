/* One workspace status stream, shared by the shell and its page frames. */
(() => {
  if (window.creatoropsClient) return;
  let owner;
  try { if (window.parent !== window) owner = window.parent.creatoropsClient; } catch {}
  const request = owner?.request || (async (path, body, {timeout = body === undefined ? 12000 : 0, signal} = {}) => {
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (signal?.aborted) abort();
    signal?.addEventListener('abort', abort, {once:true});
    let timer;
    try {
      const read = async () => {
        const response = await fetch(path, {signal:controller.signal, ...(body === undefined ? {cache:'no-store'}
          : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})});
        const data = await response.json();
        if (!response.ok) throw Object.assign(Error(data.error || '暂时无法完成，请重试'), data);
        return data;
      };
      return await (timeout ? Promise.race([read(), new Promise((_, reject) => {
        timer = setTimeout(() => { abort(); reject(Error('读取超时，请重试')); }, timeout);
      })]) : read());
    } catch (error) {
      if (error.name === 'AbortError' && !signal?.aborted) throw Error('读取超时，请重试');
      throw error;
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
  });
  const stream = owner?.stream || (() => {
    const listeners = new Set();
    let pending = null, timer, controller, version = 0;
    const publish = (kind, value) => {
      for (const listener of listeners) {
        try {
          if (kind === 'next' && listener.select && value.errors?.[listener.select]) throw Error(value.errors[listener.select]);
          Promise.resolve(listener[kind]?.(kind === 'next' && listener.select ? value[listener.select] : value)).catch(error => listener.error?.(error));
        }
        catch (error) { listener.error?.(error); }
      }
    };
    const read = () => {
      if (pending) return pending;
      if (!listeners.size) return Promise.resolve();
      pending = (async () => {
        let started;
        do {
          started = version; controller = new AbortController();
          try {
            const value = await request('/api/status', undefined, {signal:controller.signal});
            if (started === version) publish('next', value);
          } catch (error) { if (started === version) publish('error', error); }
        } while (started !== version && listeners.size);
      })().finally(() => { pending = null; });
      return pending;
    };
    const refresh = () => { version++; return read(); };
    const schedule = () => {
      clearInterval(timer);
      if (listeners.size) timer = setInterval(() => { if (!document.hidden) read(); }, Math.min(...[...listeners].map(s => s.interval)));
    };
    const source = {refresh, subscribe(listener) {
      listeners.add(listener); schedule(); read();
      return {refresh, stop() {
        if (!listeners.delete(listener)) return;
        schedule();
        if (!listeners.size) { version++; controller?.abort(); }
      }};
    }};
    return source;
  })();
  const refresh = stream.refresh;
  window.creatoropsClient = {request, stream, refresh, watch({interval = 5000, ...listener}) {
    const subscription = stream.subscribe({...listener, interval});
    const stop = event => { if (!event?.persisted) { subscription.stop(); window.removeEventListener('pagehide', stop); } };
    window.addEventListener('pagehide', stop);
    return {...subscription, stop};
  }};
  window.addEventListener('kuplo:handoff-changed', () => refresh());
  if (!owner) {
    window.addEventListener('focus', () => refresh());
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  }
})();
