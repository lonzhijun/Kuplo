/* Motion never gates a navigation, focus change or data update. */
(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const ease = 'cubic-bezier(.2,.8,.24,1)';
  const running = new Set();
  function play(node, frames, duration = 180, easing = ease) {
    if (!node?.animate || reduced.matches || document.hidden || !node.isConnected) return;
    const animation = node.animate(frames, {duration, easing});
    running.add(animation);
    animation.onfinish = animation.oncancel = () => running.delete(animation);
    return animation;
  }
  function cancelAll() {
    for (const animation of running) animation.cancel();
    running.clear();
  }
  reduced.addEventListener('change', cancelAll);
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancelAll(); });

  // Keep the browser's click, keyboard activation and focus semantics.
  const buttons = 'button:not(:disabled,[aria-disabled=true]), .ui-nav a, .ui-task, a.wb-button';
  function pressButton(e) {
    if (reduced.matches) return;
    const button = e.target.closest(buttons);
    if (!button || button.matches('.ui-scrim,[role=switch]')) return;
    const width = button.getBoundingClientRect().width;
    const press = Math.max(.94, 1 - 2.6 / Math.max(1,width));
    play(button, [{scale:'1'}, {scale:String(press),offset:.32}, {scale:'1.006',offset:.8},
      {scale:'1'}], 220, 'ease-in-out');
  }
  document.addEventListener('pointerdown', e => {
    if (e.button === 0 && e.isPrimary) pressButton(e);
  }, true);
  document.addEventListener('keydown', e => {
    if (!e.repeat && (e.key === 'Enter' || e.key === ' ') && e.target.matches?.('button')) pressButton(e);
  }, true);

  // For a keyboard trigger, use its centre. A programmatic dialog opens centrally.
  let trigger;
  document.addEventListener('click', event => {
    const control = event.target.closest('button,a,[role=button],summary,[data-id]');
    if (!control || reduced.matches) { trigger = null; return; }
    const rect = control.getBoundingClientRect();
    trigger = {time:performance.now(), x:rect.x + rect.width/2, y:rect.y + rect.height/2};
  }, true);
  document.addEventListener('beforetoggle', e => {
    if (!(e.target instanceof HTMLDialogElement) || e.newState !== 'open') return;
    const point = trigger && performance.now()-trigger.time < 700 ? trigger : null;
    trigger = null;
    const origin = point ? `${100*point.x/innerWidth}% ${100*point.y/innerHeight}%` : '50% 50%';
    e.target.style.transformOrigin = origin;
  }, true);

  // Measure relative to the list so scrolling or moving the window can't move its rows.
  const shifts = new WeakMap();
  function rows(host, selector, key = node => node) {
    if (reduced.matches || document.hidden || !host?.getClientRects().length) return;
    const positions = () => {
      const top = host.getBoundingClientRect().top;
      return [...host.querySelectorAll(selector)].flatMap(node => {
        const rect = node.getBoundingClientRect();
        return rect.height ? [{node,id:key(node),y:rect.top-top,visible:rect.bottom>0 && rect.top<innerHeight}] : [];
      });
    };
    const before = new Map(positions().map(({id,y}) => [id,y]));
    if (!before.size) return;
    return () => {
      host.querySelectorAll(selector).forEach(node => shifts.get(node)?.cancel());
      for (const {node,id,y,visible} of positions()) {
        if (!visible) continue;
        const dy = before.get(id) - y;
        if (!before.has(id)) arrive(node);
        else if (Math.abs(dy) > .5) {
          const offset = Math.max(-80, Math.min(80,dy));
          shifts.set(node,play(node,[{translate:`0 ${offset}px`},{translate:'0 0'}],210));
        }
      }
    };
  }
  function arrive(node) {
    play(node,[{opacity:.45,translate:'0 5px'},{opacity:1,translate:'0 0'}]);
  }
  function changes(host, selector) {
    if (reduced.matches || document.hidden) return;
    const value = el => el instanceof HTMLImageElement ? el.getAttribute('src') : el.textContent;
    const before = [...host.querySelectorAll(selector)].map(value);
    if (!before.length) return;
    return () => host.querySelectorAll(selector).forEach((el,i) => {
      if (before[i] == null || before[i] === value(el)) return;
      if (el instanceof HTMLImageElement) return arrive(el);
      const dy = Number(el.textContent) < Number(before[i]) ? -5 : 5;
      play(el,[{opacity:.38,translate:`0 ${dy}px`},{opacity:1,translate:'0 0'}],200);
    });
  }
  function page(frame,direction) {
    const from = direction ? `${direction*9}px 0` : '0 5px';
    play(frame,[{opacity:.78,translate:from},{opacity:1,translate:'0 0'}],185);
  }
  window.kuploMotion = {rows,changes,arrive,page};
})();
