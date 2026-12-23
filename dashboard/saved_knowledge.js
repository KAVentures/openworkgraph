/* What the person's AI apps were asked to remember: visible, and removable, in one place. */
(() => {
  'use strict';
  const RULES_ONLY='Rules the person asked their AI apps to remember. No procedure has been written for this topic.';
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
  const post=(path,body)=>request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  async function request(path,options){
    const r=await fetch(path,{cache:'no-store',...options});
    const body=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'Saved rules could not be read.');
    return body;
  }
  async function all(){
    const found=[];let after='';
    do{
      const page=await request('/v1/workflow-knowledge?'+new URLSearchParams({after,limit:'100'}));
      found.push(...page.workflows);after=page.next_after||'';
    }while(after);
    // Groupings and process maps have their own pages.
    return found.filter(item=>!item.execution_grouping&&!item.process_model);
  }
  function button(text,label,action,status){
    const b=el('button',text,'secondary');b.type='button';b.setAttribute('aria-label',label);
    b.onclick=async()=>{b.disabled=true;try{await action();}catch(error){status.textContent=error.message;b.disabled=false;}};
    return b;
  }
  function entry(item,reload,status){
    const box=el('section');box.style.margin='14px 0';
    box.append(el('h3',item.workflow_id==='rules-always'?'Always':item.title));
    if(item.procedure!==RULES_ONLY){
      const more=el('details');more.append(el('summary','Saved procedure'));
      const text=el('p',item.procedure);text.style.whiteSpace='pre-wrap';more.append(text);box.append(more);
    }
    const list=el('ol');
    (item.decision_rules||[]).forEach((rule,index)=>{
      const row=el('li');row.append(el('span',rule+' '));
      row.append(button('Remove',`Remove rule: ${rule}`,async()=>{
        await post('/v1/workflow-knowledge/rule',{rule:'',workflow_id:item.workflow_id,source_client:'OpenWorkGraph dashboard',
          replaces_rule:index+1,expected_revision:item.revision,user_confirmed:true});
        await reload('Rule removed.');
      },status));
      list.append(row);
    });
    if(list.children.length)box.append(list);
    box.append(el('p',`Saved ${new Date(item.saved_at).toLocaleString()} · ${item.source_client}`,'muted'));
    box.append(button('Delete all of this',`Delete everything saved under ${item.title}`,async()=>{
      if(!confirm(`Delete everything saved under "${item.title}"?`)){throw new Error('Nothing was deleted.');}
      await post('/v1/workflow-knowledge/forget',{workflow_id:item.workflow_id});await reload('Deleted.');
    },status));
    return box;
  }
  function install(){
    const panel=document.getElementById('panel-connect');
    if(!panel||document.getElementById('owgSavedKnowledge'))return;
    const card=el('div',undefined,'card');card.id='owgSavedKnowledge';
    card.append(el('h2','What your AI remembers'));
    card.append(el('p','Rules and procedures you confirmed in a chat. Connected AI apps see the ones that fit what you ask, while AI access is on. They stay on this computer until you remove them.','muted'));
    const status=el('p','');status.setAttribute('role','status');
    const list=el('div');card.append(status,list);
    let latest=0;
    const reload=async message=>{
      const turn=++latest;const items=await all();
      if(turn!==latest)return; // a newer read, perhaps after a removal, is on its way
      list.replaceChildren(...items.map(item=>entry(item,reload,status)));
      status.textContent=message||(items.length?'':'Nothing saved yet. Tell your AI "remember this" when you correct it.');
    };
    const load=()=>reload().catch(error=>{status.textContent=error.message;});
    const first=document.getElementById('aiAccessPanel');
    if(first)first.after(card);else panel.append(card);
    document.getElementById('tab-connect')?.addEventListener('click',load);
    load();
  }
  const build=install;
  if(globalThis.window?.owgDashboardModules?.register)window.owgDashboardModules.register('saved-knowledge',build);
  else if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build,{once:true});
  else build();
})();
