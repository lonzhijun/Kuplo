/* Choose once per effective home state; polling never reshuffles the headline. */
(() => {
  const lines = {
    pending: ['现在有 {n} 条对话等你拍板呢！', '有 {n} 条我拿不准，你来看一眼', '老大，这有 {n} 条私信超纲了', '有 {n} 条卡住了，交给你了！', '这 {n} 条超出剧本了！'],
    browser: ['连上浏览器，马上就能开工', '浏览器还没连上，先接一下？', '把浏览器连上，随时能开跑'],
    onDay: ['一切正常！', '休息休息，这边我看着呢', '正在按剧本走，卡壳了再喊你', '我在值班，放心做别的事'],
    onNight: ['夜深了老大，休息休息'],
    offDay: ['今天想跟进私信吗？', '先找人，还是先回私信？', '今天要聊哪一批呢...', '新任务直接写在下面', '我准备好了'],
    offNight: ['这么晚了，需要我值班吗？', '该休息了老大，有啥活直接扔给我', '准备收工了吗？夜班随时能开'],
  };
  window.creatoropsHomeGreeting = (random = Math.random) => {
    let previous = '', text = '';
    return {
      reset() { previous = ''; },
      update({pendingCount = 0, browserReady = false, dutyOn = false}, now = new Date()) {
        const n = Math.max(0, Math.floor(Number(pendingCount) || 0));
        const night = now.getHours() < 6 || now.getHours() >= 23;
        const group = n > 0 ? 'pending' : !browserReady ? 'browser' : dutyOn === true ? (night ? 'onNight' : 'onDay') : (night ? 'offNight' : 'offDay');
        const key = group === 'pending' ? `${group}:${n}` : group;
        if (key !== previous) {
          const choices = lines[group];
          text = choices[Math.floor(random() * choices.length)].replace('{n}', n);
          previous = key;
        }
        return text;
      },
    };
  };
})();
