/* Runs in <head>, before the first paint: theme, and the shell's collapsed state.
   Everything that would otherwise flash or jump on a page load is decided here. */
(function () {
  var root = document.documentElement, store = {};
  try { store.theme = localStorage.getItem('creatorops.theme'); store.collapsed = localStorage.getItem('creatorops.webCollapsed'); } catch (e) {}
  root.dataset.theme = store.theme === 'dark' || store.theme === 'light' ? store.theme
    : (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  if (window.parent === window) {
    root.classList.add('shell');
    if (store.collapsed === 'true') root.classList.add('rail-collapsed');
  }
})();
