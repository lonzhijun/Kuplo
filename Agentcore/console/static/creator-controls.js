/* Review saved evidence, reject candidates reversibly, then approve outreach. */
(() => {
  const note=text=>$('#creator-action-note').textContent=text;
  const request=(path,body)=>taskContext.request(path,body);
  let removed=[],contactRows=[],requestId='',submitting=false;
  const dialog=$('#creator-contact-dialog');
  for(const id of ['followers-min','followers-max'])$('#'+id).onchange=()=>{
    const min=Number($('#followers-min').value)||0,max=Number($('#followers-max').value)||0;
    if(min<0||max<0||!Number.isInteger(min)||!Number.isInteger(max)||(max&&min>max)){note('请输入有效的粉丝范围，最低不能高于最高');return;}
    state.minFollowers=min;state.maxFollowers=max;state.offset=0;load().catch(showLoadError);
  };
  const nextCreator=id=>{const ids=state.creators.map(c=>c.id);return ids[ids.indexOf(id)+1];};
  async function remove(ids,continueReview=false){
    const next=continueReview?nextCreator(ids[0]):null;
    const result=await request('/api/creators/remove',{ids});removed=result.updated;
    for(const id of removed){state.selected.delete(id);delete state.selectedInfo[id];}
    if(removed.includes(state.detail)&&!next)$('#detail').close();
    await load();if(!state.creators.length&&state.offset){state.offset=Math.max(0,state.offset-state.pageSize);await load();}
    note(`已从名单删除 ${removed.length} 位`);$('#creator-undo-remove').hidden=!removed.length;
    if(next&&state.creators.some(c=>c.id===next))showDetail(next);
  }
  $('#creator-undo-remove').onclick=async()=>{const button=$('#creator-undo-remove');button.disabled=true;try{await request('/api/creators/remove',{ids:removed,restore:true});removed=[];button.hidden=true;await load();note('已恢复到名单');}catch(error){note(error.message);}finally{button.disabled=false;}};
  async function action(event){
    const button=event.target.closest('[data-creator-action]');if(!button||button.dataset.creatorAction==='profile')return;
    const id=Number(button.dataset.creatorId||button.closest('tr')?.dataset.id);
    if(button.dataset.creatorAction==='review'){showDetail(id);return;}
    button.disabled=true;
    try{
      if(button.dataset.creatorAction==='remove')await remove([id],Boolean(button.closest('#detail')));
      if(button.dataset.creatorAction==='approve-next'){
        const c=state.creators.find(c=>c.id===id),next=nextCreator(id);
        await request('/api/creators/shortlist-batch',{ids:[id],on:true});state.selected.add(id);state.selectedInfo[id]=c;
        await load();note(`@${c.handle} 已通过审核并选中`);
        if(next&&state.creators.some(c=>c.id===next))showDetail(next);else $('#detail').close();
      }
    }catch(error){note(error.message);button.disabled=false;}
  }
  $('#rows').addEventListener('click',action);$('#detail-body').addEventListener('click',action);
  $('#bulk-remove-creators').onclick=async()=>{const button=$('#bulk-remove-creators');button.disabled=true;try{await remove([...state.selected]);}catch(error){note(error.message);}finally{updateSelection();}};
  const eligible=c=>!c.contact_restriction&&!c.removed&&c.source!=='seed'&&(!c.stage||c.stage==='new')&&c.channels.length;
  const updateConfirm=()=>{
    for(const select of dialog.querySelectorAll('[data-contact-channel]'))select.disabled=submitting||!dialog.querySelector(`[data-contact-pick="${select.dataset.contactChannel}"]`)?.checked;
    const n=dialog.querySelectorAll('[data-contact-pick]:checked').length;
    $('#creator-contact-confirm').disabled=!n||submitting;$('#creator-contact-confirm').textContent=`确认联系 ${n} 位`;
  };
  $('#bulk-contact-creators').onclick=async()=>{
    if(!state.selected.size)return;
    if(state.selected.size>50){note('每次最多联系 50 位，请分批选择');return;}
    const button=$('#bulk-contact-creators');button.disabled=true;
    try{
      const data=await request('/api/creators/contact-options?ids='+[...state.selected].join(','));
      contactRows=data.creators;requestId=crypto.randomUUID();$('#creator-contact-note').value='';
      $('#creator-contact-list').innerHTML=contactRows.map(c=>`<div class="creator-contact-row"><label><input type="checkbox" data-contact-pick="${c.id}" ${eligible(c)?'checked':'disabled'}><span><strong>@${esc(c.handle)}</strong><small>${esc(PLAT_NAME[c.platform]||c.platform)} · ${c.followers==null?'粉丝数待核实':fmt(c.followers)+' 粉丝'}</small></span></label><div>${eligible(c)?`<select data-contact-channel="${c.id}" aria-label="给 @${esc(c.handle)} 选择收件箱" required>${c.channels.length===1?'':'<option value="">选择收件箱</option>'}${c.channels.map(ch=>`<option value="${esc(ch.id)}">${esc(ch.name)} · ${esc(new URL(ch.url).hostname)}</option>`).join('')}</select>`:`<span class="hint">${c.contact_restriction?esc(c.contact_restriction):c.removed?'已从名单删除':c.source==='seed'?'演示资料':c.stage&&c.stage!=='new'?'已联系，请在私信档案继续跟进':'未配置对应平台的收件箱'}</span>${!c.contact_restriction&&!c.channels.length?'<button type="button" class="handoff-action" data-add-inbox>添加对应平台收件箱</button>':''}`}</div></div>`).join('');
      $('#creator-contact-status').textContent='确认后会按剧本准备开场白，并进入待发队列。';updateConfirm();dialog.showModal();
    }catch(error){note(error.message);}finally{updateSelection();}
  };
  dialog.addEventListener('click',async event=>{if(!event.target.closest('[data-add-inbox]'))return;dialog.close();const setup=window.creatoropsOnboarding||window.creatoropsHostShell&&parent.creatoropsOnboarding;if(setup)await setup.open({step:'inbox'});else window.creatoropsOpen('/autopilot');});
  dialog.addEventListener('change',updateConfirm);
  $('#creator-contact-close').onclick=()=>{if(!submitting)dialog.close();};
  dialog.addEventListener('cancel',event=>{if(submitting)event.preventDefault();});
  $('#creator-contact-form').onsubmit=async event=>{
    event.preventDefault();if(submitting)return;
    const ids=[...dialog.querySelectorAll('[data-contact-pick]:checked')].map(input=>Number(input.dataset.contactPick));
    const items=ids.map(id=>({id,channel:dialog.querySelector(`[data-contact-channel="${id}"]`).value}));
    if(items.some(item=>!item.channel)){ $('#creator-contact-status').textContent='请为每一位联系人选择收件箱';return;}
    submitting=true;updateConfirm();$('#creator-contact-close').disabled=true;
    try{
      const result=await request('/api/creators/contact',{request_id:requestId,confirmed:true,items,note:$('#creator-contact-note').value});
      for(const item of result.queued){state.selected.delete(item.id);delete state.selectedInfo[item.id];}
      await load();dialog.close();note(`已加入值班队列 ${result.queued.length} 位${result.duty_on?'':'；值班当前关闭，开启后发送'}${result.failed.length?'；'+result.failed.map(f=>'#'+f.id+'：'+f.error).join('；'):''}`);
    }catch(error){$('#creator-contact-status').textContent=error.message;}
    finally{submitting=false;$('#creator-contact-close').disabled=false;updateConfirm();}
  };
})();
