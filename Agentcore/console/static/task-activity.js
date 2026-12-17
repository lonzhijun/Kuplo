/* UI descriptions and receipts from recorded state; estimates are not promises. */
(() => {
  const busy=['running','waiting','stopping'];
  const duration=seconds=>seconds<60?`${seconds>0&&seconds<1?'不到 1':Math.floor(seconds)} 秒`:`${Math.floor(seconds/60)} 分 ${Math.floor(seconds%60)} 秒`;
  function describe(data,now=Date.now()){
    const active=busy.includes(data.status),timing=data.timing||{};
    const elapsed=Math.max(0,Math.floor(active&&timing.started_at?(now-timing.started_at*1000)/1000:(timing.total_ms||0)/1000));
    const tool=[...(data.tools||[])].reverse().find(t=>t.status==='running');
    let label='正在理一理思路',estimate='';
    if(data.browser_handoff)label='网页需要你验证一下';
    else if(data.status==='waiting')label=data.pending?.method==='approval/request'?'等你确认操作权限':'等你回复后继续';
    else if(data.status==='stopping')label='正在停止本轮任务';
    else if(!active)label=data.status==='error'?'本轮未完成':data.status==='stopped'?'已停止':'任务完成';
    else if(tool)label=({read:'翻一翻资料',web_search:'去找找线索',web_fetch:'读一读网页',write:'把资料整理好',edit:'打磨一下内容',bash:'正在动手处理',exec_command:'正在动手处理',browser:'看看网页上的情况'})[tool.name]||'正在动手处理';
    else{
      const phrases=['正在理一理思路','让我琢磨一下','把线索串起来'];
      const hash=String(data.turn_id||data.id||'').split('').reduce((n,c)=>n+c.charCodeAt(0),0);
      label=phrases[hash%phrases.length];
    }
    if(active&&data.status==='running'&&!data.browser_handoff){
      const samples=(data.runs||[]).filter(r=>r.status==='done'&&r.turn_id!==data.turn_id&&r.timing?.total_ms>0).slice(-8).map(r=>r.timing.total_ms/1000).sort((a,b)=>a-b);
      if(samples.length>=3){const typical=samples[Math.floor(samples.length/2)];estimate=elapsed>typical*1.5?'比近期用时更久，仍在处理':`预计总用时 ${duration(typical)} 左右 · 参考近期记录`;}
      else estimate=elapsed>90?'用时稍长，仍在处理':`预计${tool?' 1–3 分钟':' 10–60 秒'} · 大致参考`;
    }
    return {label,elapsed,estimate,active,animated:active&&data.status==='running'&&!data.browser_handoff};
  }
  function receipts(data){
    const messages=data.messages||[],users=messages.map((m,i)=>m.role==='user'?i:-1).filter(i=>i>=0);
    const runs=data.runs?.length?data.runs:(!busy.includes(data.status)&&messages.length?[{...data,message_end:messages.length}]:[]);
    return runs.map((run,i)=>{
      const completedUsers=users.length-(busy.includes(data.status)?1:0);
      const fallback=users[Math.max(0,completedUsers-runs.length)+i+1]??messages.length;
      return {run,after:Math.min(messages.length,run.message_end??fallback)-1};
    }).filter(r=>r.after>=0);
  }
  window.creatoropsActivity={describe,duration,receipts};
})();
