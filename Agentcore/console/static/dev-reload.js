// Development only: the server injects this file into HTML pages when
// KUPLO_DEV=1. It reloads the window when static files change or the service
// re-execs after a Python edit. Production pages never reference it.
(() => {
  let last = null;
  async function poll() {
    try {
      const response = await fetch('/api/dev/version', {cache: 'no-store'});
      if (!response.ok) return;
      const data = await response.json();
      if (last === null) last = data.version;
      else if (data.version !== last) { location.reload(); return; }
    } catch (_) {}
    setTimeout(poll, 1200);
  }
  poll();
})();
