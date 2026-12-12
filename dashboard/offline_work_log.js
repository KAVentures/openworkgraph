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
  // Only accept a tiny fixed grammar. Neither arbitrary transcript nor audio
  // is stored or submitted. The browser's local-recognition contract is trusted,
  // not independently attested by OWG.
  function voiceDraft(text,day,offset){
    if(typeof text!=='string'||text.length>160||!/^\d{4}-\d{2}-\d{2}$/.test(day)
       ||! /^[+-](?:0\d|1[0-4]):[0-5]\d$/.test(offset))return null;
    const match=text.trim().toLowerCase().match(/^(meeting|phone call|paper work|field work|in person service|training|travel for work|other)\s+(\d{1,2}):(\d{2})\s+to\s+(\d{1,2}):(\d{2})[.]?$/);
    if(!match)return null;
    const [,category,h1,m1,h2,m2]=match;
    if(+h1>23||+h2>23||+m1>59||+m2>59||(+h1*60+ +m1)>= (+h2*60+ +m2))return null;
    const stamp=(h,m)=>day+'T'+h.padStart(2,'0')+':'+m+':00'+offset;
    return {category:category.replaceAll(' ','_'),started_at:stamp(h1,m1),ended_at:stamp(h2,m2)};
  }
  function localVoice(Recognition,{state,draft,visible,timeout=15000}){
    let ready=false,active=null,generation=0,timer=null;
    const cancel=()=>{
      ++generation;ready=false;clearTimeout(timer);timer=null;
      const r=active;active=null;
      if(r){try{r.abort();}catch(_){}}
      draft(null);state('Idle. Check availability before speaking.');
    };
    async function check(){
      cancel();
      const epoch=generation;
      if(!Recognition||typeof Recognition.available!=='function'||!('processLocally' in Recognition.prototype)){
        state('On-device speech is unavailable; use manual entry.');return false;
      }
      state('Checking installed English speech support…');
      try{
        const availability=await Recognition.available({langs:['en-US'],processLocally:true});
        if(epoch!==generation||!visible())return false;
        ready=availability==='available';
        state(ready?'Local speech pack available. Start a short dictation when ready.':'Local speech pack unavailable; use manual entry. No download requested.');
      }catch(_){if(epoch===generation)state('Local speech unavailable; use manual entry.');}
      return ready;
    }
    function start(){
      if(!ready||active||!visible())return false;
      ready=false;
      const epoch=++generation;
      let r;
      const fail=()=>{
        if(epoch!==generation)return;
        cancel();state('Local speech failed or was cancelled; use manual entry or check again.');
      };
      try{
        r=new Recognition();
        r.processLocally=true;
        if(r.processLocally!==true)throw Error('Local recognition required');
        r.lang='en-US';r.continuous=false;r.interimResults=false;r.maxAlternatives=1;
        active=r;draft(null);
        let finalText=null;
        r.onresult=event=>{
          // Ignore late callbacks from a cancelled session. They must not
          // cancel a newer session that the user explicitly started.
          if(epoch!==generation||active!==r)return;
          if(!visible()){cancel();return;}
          for(let i=event.resultIndex;i<event.results.length;i++){
            const item=event.results[i];
            if(item.isFinal){
              const value=item[0]?.transcript;
              finalText=typeof value==='string'&&value.length<=160?value:null;
            }
          }
        };
        r.onerror=fail;
        r.onend=()=>{
          if(epoch!==generation||active!==r)return;
          clearTimeout(timer);timer=null;active=null;
          const text=finalText;finalText=null;
          if(!visible()){cancel();return;}
          draft(text);state(text?'Review the draft; nothing has been saved.':'No usable phrase recognized. Check availability to retry.');
        };
        timer=setTimeout(()=>{if(epoch===generation){cancel();state('Dictation time limit reached; no draft kept.');}},timeout);
        state('Listening locally (up to 15 seconds). Stop or cancel at any time.');
        r.start();return true;
      }catch(_){fail();return false;}
    }
    function stop(){if(active){try{active.stop();}catch(_){cancel();}}}
    return {check,start,stop,cancel};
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
      return line;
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
    if(window.__owgDashboardModuleConfig?.offlineVoicePilot===true){
      const voicePanel=el('details'),heading=el('summary','Experimental local voice entry');
      const instructions=el('p','English only. Speak a short category and 24-hour time range, for example “meeting 09:00 to 10:00”. Speak only your own declaration, not names, patient/customer details or other people’s conversation. Browser on-device recognition is required; no cloud fallback or language-pack download is requested.','muted');
      const offset=input('text','');offset.maxLength=6;offset.placeholder='+01:00';
      const check=btn('Check local speech availability'),start=btn('Start short dictation'),stop=btn('Stop and review'),cancel=btn('Cancel voice entry'),apply=btn('Use reviewed draft');
      start.disabled=stop.disabled=apply.disabled=true;
      const note=el('p','Idle.');note.setAttribute('role','status');
      const preview=el('p');let pending=null;
      const visible=()=>voicePanel.open&&!document.hidden&&card.getClientRects().length>0;
      const recorder=localVoice(window.SpeechRecognition,{
        visible,state:message=>{note.textContent=message;},
        draft:text=>{
          // Keep only successfully parsed structural fields, not free text.
          pending=text===null?null:voiceDraft(text,date.value,offset.value.trim());
          preview.textContent=pending?pending.category.replaceAll('_',' ')+' · '+pending.started_at+' to '+pending.ended_at:'';
          apply.disabled=!pending;
          if(text!==null&&!pending)preview.textContent='Phrase did not match the fixed grammar; use manual entry.';
          stop.disabled=true;
        }
      });
      const reset=()=>{recorder.cancel();start.disabled=true;stop.disabled=true;};
      check.onclick=async()=>{reset();check.disabled=true;try{start.disabled=!(await recorder.check());}finally{check.disabled=false;}};
      start.onclick=()=>{start.disabled=true;if(recorder.start())stop.disabled=false;};
      stop.onclick=()=>{stop.disabled=true;recorder.stop();};
      cancel.onclick=reset;
      apply.onclick=()=>{
        if(!pending||busy||!visible())return;
        const line=Array.from(rows.children).find(n=>!n.controls.start.value&&!n.controls.end.value)||addRow();
        if(!line)return;
        line.controls.cat.value=pending.category;line.controls.start.value=pending.started_at;line.controls.end.value=pending.ended_at;
        confirmed.checked=false;reset();note.textContent='Draft copied into manual entry. Review and confirm before saving.';
      };
      for(const field of [date,zone,offset])field.addEventListener('input',reset);
      voicePanel.addEventListener('toggle',()=>{if(!voicePanel.open)reset();});
      document.addEventListener('visibilitychange',()=>{if(document.hidden)reset();});
      window.addEventListener('pagehide',reset);window.addEventListener('blur',reset);
      window.addEventListener('owg-local-evidence-deleted',reset);
      // The export panel can be hidden without a document visibility change.
      const observer=new MutationObserver(()=>{if(!visible())reset();});
      observer.observe(panel,{attributes:true,attributeFilter:['hidden','class','style']});
      voicePanel.append(heading,instructions,field('Explicit UTC offset',offset),check,start,stop,cancel,note,preview,apply);
      card.appendChild(voicePanel);
    }
    panel.appendChild(card);
  }
  if(window.owgDashboardModules)window.owgDashboardModules.register('offline-work-log',build);
  else if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build);else build();
})();
