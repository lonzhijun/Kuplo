/* A shared, opt-in assistant surface. Collapsing never destroys the form or draft. */
(() => {
  window.kuploAssistant = (panel, {input = panel.querySelector('textarea'), hint = '需要帮忙？点我交给值班长'} = {}) => {
    const dock = document.createElement('aside');
    dock.className = 'kuplo-assistant';
    dock.setAttribute('aria-label', '小值班长助手');
    const launcher = document.createElement('button');
    launcher.type = 'button';
    launcher.className = 'kuplo-assistant-launcher';
    launcher.setAttribute('aria-label', '打开小值班长助手');
    launcher.setAttribute('aria-expanded', 'false');
    panel.id ||= 'kuplo-assistant-panel';
    launcher.setAttribute('aria-controls', panel.id);
    launcher.innerHTML = '<img src="/static/art/assistant-avatar.png" width="40" height="40" alt="">';
    const guidance = document.createElement('span');
    guidance.className = 'kuplo-assistant-hint';
    guidance.textContent = hint;
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'close-btn kuplo-assistant-close';
    close.setAttribute('aria-label', '收起小值班长助手');
    close.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12 M18 6 6 18"/></svg>';
    panel.classList.add('kuplo-assistant-panel');
    panel.setAttribute('role', 'region');
    panel.setAttribute('aria-label', '与小值班长对话');
    panel.prepend(close);
    panel.hidden = true;
    dock.append(panel, guidance, launcher);
    document.body.append(dock);
    const setOpen = open => {
      panel.hidden = !open;
      guidance.hidden = open;
      launcher.setAttribute('aria-expanded', String(open));
      launcher.setAttribute('aria-label', open ? '收起小值班长助手' : '打开小值班长助手');
      dock.classList.toggle('is-open', open);
      if (open) input?.focus();
      else launcher.focus();
    };
    launcher.onclick = () => setOpen(panel.hidden);
    close.onclick = () => setOpen(false);
    dock.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !panel.hidden) {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
      }
    });
    return {open: () => setOpen(true), close: () => setOpen(false)};
  };
})();
