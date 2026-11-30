/* Shared task identity and drafts survive page navigation and service restarts. */
(() => {
  const prefix='creatorops.task.';
  const read=(key,fallback=null)=>{try{return JSON.parse(localStorage.getItem(prefix+key))??fallback;}catch{return fallback;}};
  const write=(key,value)=>{try{localStorage.setItem(prefix+key,JSON.stringify(value));}catch{}};
  const request=window.creatoropsClient.request;
  let saving=Promise.resolve();const scheduled=new Map();
  const save=(key,value)=>{
    write(key,value);
    const signature=JSON.stringify(value);if(scheduled.get(key)===signature)return saving;scheduled.set(key,signature);
    // Serialize patches so a slower autosave cannot overwrite a later edit.
    saving=saving.catch(()=>{}).then(()=>request('/api/workspace',{[key]:value})).catch(error=>{if(scheduled.get(key)===signature)scheduled.delete(key);throw error;});
    saving.catch(()=>window.creatoropsNotify?.('已保存在此浏览器，服务恢复后继续同步'));
    return saving;
  };
  const submit=async(text,{id:preferred=null,operationId=null,newChat=false}={})=>{
    if(preferred)await save('recent_chat',preferred);
    if(preferred&&operationId)sessionStorage.setItem('creatorops.resumeContext',JSON.stringify({id:preferred,text,operation_id:operationId}));
    const setup=await request('/api/setup');
    if(!setup.model){
      sessionStorage.setItem('creatorops.resumeTask',text);
      sessionStorage.removeItem('creatorops.resumeShortcut');
      if(newChat)sessionStorage.setItem('creatorops.resumeNewTask',text);
      else sessionStorage.removeItem('creatorops.resumeNewTask');
      window.creatoropsOpen('/static/workbench.html?view=connections&section=model');
      return;
    }
    await saving.catch(()=>{});
    let id=newChat?null:preferred||read('recent_chat');
    if(id){try{const c=await request('/api/agent/chat?id='+encodeURIComponent(id));if(['running','waiting','stopping'].includes(c.status)){
      write('input',text);sessionStorage.setItem('creatorops.agentDraft',text);window.creatoropsOpen('/#chat='+encodeURIComponent(id));return;
    }}catch(error){if(preferred)throw Error('原任务暂时无法恢复，请回到会话记录继续；你的输入已保留。');id=null;}}
    const chat=await request('/api/agent/chat',{text,...(id?{id}:{}),...(operationId?{operation_id:operationId}:{})});
    sessionStorage.removeItem('creatorops.resumeContext');
    save('recent_chat',chat.id);
    window.creatoropsOpen('/#chat='+encodeURIComponent(chat.id));
  };
  window.creatoropsTask={read,write,save,request,submit,flush:()=>saving};
})();
