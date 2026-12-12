/* Explicit manual work declarations, never observed telemetry. */
(function(){
  'use strict';
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n;};
  const categories=['meeting','phone_call','paper_work','field_work','in_person_service','training','travel_for_work','other'];
  const field=(label,control)=>{const wrap=el('label',label+' ');wrap.appendChild(control);return wrap;};
  const input=(type,value)=>{const n=el('input');n.type=type;n.value=value||'';return n;};
  const btn=text=>{const n=el('button',text,'secondary');n.type='button';return n;};
  async function api(path,options={}){
    await window.__owgAuthReady;
    const r=await fetch(path,{cache:'no-store',...options});
    if(!r.ok)throw Error('Request refused ('+r.status+'). Check intervals, saved history and deletion boundaries.');
    return r.json();
  }
  function build(){
    const panel=document.getElementById('panel-export');
    if(!panel||document.getElementById('owgOfflineWorkLog'))return;
    const card=el('section',null,'card');card.id='owgOfflineWorkLog';
    card.append(el('h2','Offline work declarations'),el('p','Explicit self-reports, separate from recorded evidence. Not verified working time or outcomes. Stored locally for at most 30 days and no longer than your saved human history. No AI or Gateway sharing.','muted'));
    const date=input('date',new Date().toLocaleDateString('sv-SE'));
    let tz='UTC';try{tz=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';}catch(_){}
    const zone=input('text',tz);zone.maxLength=80;
    const rows=el('div'),add=btn('Add interval'),save=btn('Save confirmed day'),load=btn('Review saved days');
    const confirmed=input('checkbox');confirmed.checked=false;
    const status=el('p');status.setAttribute('role','status');
    const result=el('div');
    let busy=false, readGeneration=0;
    window.addEventListener('owg-local-evidence-deleted',()=>{
      ++readGeneration;result.replaceChildren();
      confirmed.checked=false;status.textContent='Local deletion completed; review saved days again.';
    });
    function addRow(){
      if(rows.children.length>=96)return;
      const line=el('div',null,'row'),cat=el('select');
      for(const c of categories){const opt=el('option',c.replaceAll('_',' '));opt.value=c;cat.appendChild(opt);}
      const start=input('text',''),end=input('text','');start.maxLength=end.maxLength=40;
      start.placeholder=end.placeholder='YYYY-MM-DDTHH:MM:SS+01:00';
      const remove=btn('Remove interval');remove.onclick=()=>{line.remove();confirmed.checked=false;};
      line.append(field('Category',cat),field('Start with UTC offset',start),field('End with UTC offset',end),remove);
      line.controls={cat,start,end};rows.appendChild(line);confirmed.checked=false;
    }
    const invalidate=()=>{confirmed.checked=false;};
    rows.addEventListener('input',invalidate);date.addEventListener('input',invalidate);zone.addEventListener('input',invalidate);
    add.onclick=addRow;addRow();
    const setBusy=value=>{busy=value;for(const b of [save,load,add])b.disabled=value;};
    function render(data){
      result.replaceChildren();
      if(!data.storage_allowed)result.appendChild(el('p','Choose saved human history retention before saving declarations.'));
      if(!data.days.length)result.appendChild(el('p','No retained offline declarations.'));
      for(const packet of data.days){
        const section=el('section'),del=btn('Delete day');
        section.append(el('h3',packet.local_day+' · '+packet.time_zone),
          el('p',String(packet.summary.declared_elapsed_seconds/60)+' declared minutes (unverified)'));
        const ul=el('ul');
        for(const row of packet.intervals)ul.appendChild(el('li',row.category.replaceAll('_',' ')+' · '+row.started_at+' to '+row.ended_at));
        section.append(ul,del);result.appendChild(section);
        del.onclick=async()=>{
          if(busy||!window.confirm('Delete this complete offline declaration?'))return;
          setBusy(true);try{
            await api('/v1/offline-work-log/'+encodeURIComponent(packet.local_day),{method:'DELETE',headers:{'X-OWG-Confirm-Delete':'offline-work-day'}});
            const generation=readGeneration,data=await api('/v1/offline-work-log');
            if(generation===readGeneration){render(data);status.textContent='Day deleted.';}
          }catch(e){status.textContent=e.message;}finally{setBusy(false);}
        };
      }
    }
    load.onclick=async()=>{if(busy)return;setBusy(true);result.replaceChildren();
      const generation=readGeneration;
      try{const data=await api('/v1/offline-work-log');if(generation===readGeneration){render(data);status.textContent='Reviewed retained declarations.';}}
      catch(e){status.textContent=e.message;}finally{setBusy(false);}};
    save.onclick=async()=>{if(busy)return;if(!confirmed.checked){status.textContent='Confirm these are your own self-reported intervals.';return;}
      const intervals=Array.from(rows.children,line=>({category:line.controls.cat.value,started_at:line.controls.start.value.trim(),ended_at:line.controls.end.value.trim()}));
      setBusy(true);try{
        await api('/v1/offline-work-log',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({day:date.value,zone:zone.value.trim(),intervals,confirm_self_report:true})});
        confirmed.checked=false;status.textContent='Self-reported day saved.';
        const generation=readGeneration,data=await api('/v1/offline-work-log');if(generation===readGeneration)render(data);
      }catch(e){status.textContent=e.message;}finally{setBusy(false);}};
    card.append(field('Local day',date),field('IANA time zone',zone),el('p','Enter exact ISO timestamps including UTC offsets; this avoids guessing during daylight-saving transitions.','muted'),rows,add,
      field('I confirm these are my own unverified self-reports',confirmed),save,load,status,result);
    panel.appendChild(card);
  }
  if(window.owgDashboardModules)window.owgDashboardModules.register('offline-work-log',build);
  else if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build);else build();
})();
