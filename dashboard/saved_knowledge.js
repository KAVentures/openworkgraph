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
  function entry(item,reload,status,freedom){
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
    freedom.filter(job=>job.workflow_id===item.workflow_id&&job.level==='alone').forEach(job=>{
      const row=el('p',`${job.client} may do this without showing you first${job.limits?`, within: ${job.limits}`:''}. `);
      row.append(button('Show me first again',`${job.client} must show ${item.title} first`,async()=>{
        await post('/v1/job-freedom/level',{workflow_id:job.workflow_id,client:job.client,may_do_alone:false});
        await reload('Your AI is told to show you this job first.');
      },status));
      box.append(row);
    });
    box.append(el('p',`Saved ${new Date(item.saved_at).toLocaleString()} · ${item.source_client}`,'muted'));
    box.append(button('Delete all of this',`Delete everything saved under ${item.title}`,async()=>{
      if(!confirm(`Delete everything saved under "${item.title}"?`)){throw new Error('Nothing was deleted.');}
      await post('/v1/workflow-knowledge/forget',{workflow_id:item.workflow_id});await reload('Deleted.');
    },status));
    return box;
  }
  function notes(freedom,reload,status){
    const on=freedom.notes_on!==false,saved=freedom.notes_saved||0;
    const row=el('p',on?`After a job, your AI saves a short note of what it delivered, to see later whether you had to fix it. ${saved} saved now; each is deleted after that look, or after 30 days. `:
      'Your AI does not check later whether you had to fix its work. ','muted');
    row.append(button(on?'Turn off and delete notes':'Turn on',on?'Turn off notes on finished work':'Turn on notes on finished work',async()=>{
      await post('/v1/job-freedom/notes',{on:!on});await reload(on?'Turned off. The notes are deleted.':'Turned on.');
    },status));
    return row;
  }
  function draft(job,reload,status){
    const box=el('section');box.style.margin='14px 0';
    box.append(el('h4',job.name),el('p',`Seen ${job.times_seen} times on ${job.days_seen} days · usually ${job.typical_minutes} minutes · about ${job.about_total_minutes>=60?`${(job.about_total_minutes/60).toFixed(1)} hours`:`${job.about_total_minutes} minutes`} in all`,'muted'));
    const steps=el('ol');job.steps.forEach(step=>steps.append(el('li',step.step)));box.append(steps);
    if(job.likely_rules.length){
      const more=el('details');more.append(el('summary','What you usually do first'));
      const list=el('ul');job.likely_rules.forEach(item=>list.append(el('li',`${item.rule} (${item.held_in_runs} of ${item.of_runs} times)`)));
      more.append(list);box.append(more);
    }
    const save=(procedure,rules,message)=>async()=>{
      await post('/v1/workflow-knowledge',{workflow_id:job.draft_id,title:job.name,procedure,decision_rules:rules,
        source_client:'OpenWorkGraph dashboard',expected_revision:0,user_confirmed:true});
      await reload(message);
    };
    box.append(button('Yes, this is how I work',`Confirm the draft ${job.name}`,save(
      job.steps.map((step,index)=>`${index+1}. ${step.step}`).join('\n'),job.likely_rules.map(item=>item.rule),'Confirmed.'),status),' ',
      button('No',`Reject the draft ${job.name}`,save('The person said this is not how they work. Do not follow the recorded pattern.',[],
        'Your AI apps will be told this is not how you work.'),status));
    return box;
  }
  function install(){
    const panel=document.getElementById('panel-connect');
    if(!panel||document.getElementById('owgSavedKnowledge'))return;
    const card=el('div',undefined,'card');card.id='owgSavedKnowledge';
    card.append(el('h2','What your AI remembers'));
    card.append(el('p','Rules and procedures you confirmed in a chat. Connected AI apps see the ones that fit what you ask, while AI access is on. They stay on this computer until you remove them.','muted'));
    const status=el('p','');status.setAttribute('role','status');
    const list=el('div'),drafts=el('div');card.append(status,list,drafts);
    let briefed=false;
    const brief=async()=>{
      const found=await request('/v1/workflow-evidence/briefing');briefed=true;
      const items=found.jobs.map(job=>draft(job,async message=>{await reload(message);await brief();},status));
      drafts.replaceChildren(el('h3','How you seem to work'),el('p',found.jobs.length
        ?'Drafts from your recorded work. AI apps with access use them as assumptions until you answer.'
        :'No new drafts. A job appears here after it was seen a few times on different days.','muted'),...items,
        ...found.setup.the_person_can_change.map(text=>el('p',text,'muted')));
      if(!found.setup.complete||!(await request('/v1/ai-access')).enabled){
        const b=el('button','Let my AI learn how I work');b.type='button';
        b.onclick=async()=>{
          const page=window.open('about:blank'); // before waiting, or the browser blocks it
          try{const asked=await post('/v1/learning-access/open',{});if(page)page.location.replace(asked.url);else location.assign(asked.url);}
          catch(error){page?.close();status.textContent=error.message;}
        };
        drafts.append(b);
      }
    };
    let latest=0;
    const reload=async message=>{
      const turn=++latest;const [items,freedom]=await Promise.all([all(),request('/v1/job-freedom')]);
      if(turn!==latest)return; // a newer read, perhaps after a removal, is on its way
      list.replaceChildren(...items.map(item=>entry(item,reload,status,freedom.jobs)),notes(freedom,reload,status));
      status.textContent=message||(items.length?'':'Nothing saved yet. Tell your AI "remember this" when you correct it.');
    };
    const load=()=>reload().catch(error=>{status.textContent=error.message;});
    const first=document.getElementById('aiAccessPanel');
    if(first)first.after(card);else panel.append(card);
    // Reading weeks of work takes a moment, so only when this page is opened, and once.
    document.getElementById('tab-connect')?.addEventListener('click',()=>{
      load();if(!briefed)brief().catch(error=>{status.textContent=error.message;});
    });
    load();
  }
  const build=install;
  if(globalThis.window?.owgDashboardModules?.register)window.owgDashboardModules.register('saved-knowledge',build);
  else if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build,{once:true});
  else build();
})();
