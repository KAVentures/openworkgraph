/* Event-log time analysis: time patterns, waiting times, due dates and
 * process drift. Split from event_log_workspace.js without behavior change.
 * The workspace binds its shared helpers through the versioned
 * event-log-temporal-v1 contract; this file has no other access to workspace
 * state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let activityLabelLookup,api,button,download,duration,el,exportButtons,field,filterOn,getJSON,globalCohort,input,logPath,pct,section,select,show,simCalendar,state,table;
  const KIT=["activityLabelLookup","api","button","download","duration","el","exportButtons","field","filterOn","getJSON","globalCohort","input","logPath","pct","section","select","show","simCalendar","state","table"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({activityLabelLookup,api,button,download,duration,el,exportButtons,field,filterOn,getJSON,globalCohort,input,logPath,pct,section,select,show,simCalendar,state,table}=kit);
    return sections;
  }
  function timePatternSection(activityNames,inspection){
    const box=section('When work happens');box.id='owgEventLogTimePatterns';
    box.appendChild(el('div','Events and new cases by weekday and hour in your time zone, and the share of events outside working hours. Recorded time is not proof of when people worked.','muted'));
    const zone=input('owgPatternZone','text');zone.maxLength=64;
    try{zone.value=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';}catch(_){zone.value='UTC';}
    const act=select('owgPatternActivity',[['','All activities'],...activityNames.slice(0,500).map(a=>[a,a])]);
    const exact=input('owgPatternActivityExact','text','Exact activity label (optional)');exact.maxLength=400;
    const lookup=activityLabelLookup(exact,{id:part=>'owgPatternActivity'+part,subject:'time pattern activity'});
    exact.addEventListener('input',lookup.reset);act.addEventListener('change',()=>{exact.value='';lookup.reset();});
    const startH=input('owgPatternStart','number');startH.min='0';startH.max='23';startH.value='8';
    const endH=input('owgPatternEnd','number');endH.min='1';endH.max='24';endH.value='18';
    const workingDays=document.createElement('fieldset');
    workingDays.appendChild(el('legend','Working days'));
    const days=el('div',null,'row');workingDays.appendChild(days);
    const weekdays=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
    const dayChecks=weekdays.map((weekday,i)=>{
      const check=input('owgPatternDay'+(i+1),'checkbox');check.checked=i<5;
      const label=el('label',' '+weekday);label.prepend(check);days.appendChild(label);
      return check;
    });
    const mode=select('owgPatternMode',[['events','Recorded events'],['case_arrivals','Case arrivals']]);
    const run=button('Show when work happens','secondary');run.id='owgPatternRun';
    const out=el('div');out.id='owgPatternResults';out.setAttribute('role','status');
    const grid=el('div');grid.id='owgPatternDisplay';
    const review=el('div');review.id='owgPatternCaseReview';
    const row=el('div',null,'row');row.style.alignItems='end';
    row.append(field('Time zone',zone),field('Activity',act),field('Exact activity',exact),lookup.wrap,field('Working hours from',startH),field('to',endH),run);
    const gridControl=field('Show in the grid',mode);gridControl.hidden=true;
    box.append(row,workingDays,out,gridControl,grid,review);
    const generation=state.generation,endpoint='/v1/event-logs/'+encodeURIComponent(state.logId)+'/time-patterns';
    const number=n=>Number(n).toLocaleString();
    const hourText=h=>String(h).padStart(2,'0')+':00';
    const dateTime=value=>value.replace('T',' ').replace('Z',' UTC');
    let reviewTurn=0,reportTurn=0,report=null;
    const clearReview=()=>{++reviewTurn;review.replaceChildren();};
    for(const control of [zone,act,exact,startH,endH,...dayChecks])control.addEventListener('input',()=>{
      ++reportTurn;run.disabled=false;report=null;grid.replaceChildren();gridControl.hidden=true;clearReview();
      out.replaceChildren(el('div','Settings changed. Show the time pattern again.','muted'));
    });
    const request=async(suffix,spec)=>(await api(endpoint+suffix,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    function inspect(spec,group,label,cell={}){
      const turn=++reviewTurn,current=()=>generation===state.generation&&turn===reviewTurn;
      const title=el('h4',label+' in '+spec.time_zone);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const previous=button('Previous case page','secondary'),next=button('Next case page','secondary');
      nav.append(previous,next);review.replaceChildren(title,status,rows,nav);title.focus();
      const cursors=[null];let index=0,following=null;
      const arrivals=group==='case_arrivals';
      async function load(page){
        previous.disabled=next.disabled=true;status.textContent='Loading cases…';
        try{
          const r=await request('/cases',{...spec,group,...cell,...(cursors[page]!==null?{after:cursors[page]}:{})});
          if(!current())return;
          index=page;following=r.next_after;
          status.textContent=(arrivals?'':number(r.events)+(r.events===1?' event in ':' events in '))+
            number(r.total)+(r.total===1?' case.':' cases.')+' Showing '+number(r.cases.length)+' on this page.';
          const headers=arrivals?['Case','Arrival','Evidence']:['Case','Matching events','First matching event','Last matching event','Evidence'];
          rows.replaceChildren(r.cases.length?table(headers,r.cases.map(c=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+c.case_id);
            open.onclick=()=>inspection.open(c.case_id);
            return arrivals?[c.case_id,dateTime(c.first_at),open]:[c.case_id,number(c.matches),dateTime(c.first_at),dateTime(c.last_at),open];
          })):el('div','No matching cases.','muted'));
        }catch(error){if(current())status.textContent=error.message;}
        finally{if(current()){previous.disabled=index===0;next.disabled=following===null;}}
      }
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    function drawGrid(){
      clearReview();
      if(!report)return;
      const {r,spec}=report,group=mode.value,counts=r[group];
      const noun=group==='events'?'events':'case arrivals';
      const max=Math.max(1,...counts.flat());
      const wrap=el('div',null,'table-wrap'),t=el('table'),head=el('tr');t.id='owgPatternGrid';
      wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Hourly grid for '+noun);
      const corner=el('th','Weekday');corner.scope='col';head.appendChild(corner);
      for(let h=0;h<24;h++){const th=el('th',String(h).padStart(2,'0'));th.scope='col';head.appendChild(th);}
      const thead=el('thead');thead.appendChild(head);const body=el('tbody');
      counts.forEach((rowCounts,d)=>{
        const tr=el('tr'),th=el('th',r.weekdays[d].slice(0,3));th.scope='row';tr.appendChild(th);
        rowCounts.forEach((n,h)=>{
          const td=el('td');td.style.textAlign='center';
          if(n){
            td.style.background='rgba(37,99,235,'+(0.12+0.6*n/max).toFixed(3)+')';
            const location=r.weekdays[d]+' '+hourText(h);
            const matching=group==='events'?(n===1?'event':'events'):(n===1?'case arrival':'case arrivals');
            const open=button(number(n),'secondary');
            open.setAttribute('aria-label','Inspect '+number(n)+' '+matching+' for '+location);
            open.onclick=()=>inspect(spec,group,location+' '+noun,{weekday:d+1,hour:h});
            td.appendChild(open);
          }
          tr.appendChild(td);
        });
        body.appendChild(tr);
      });
      t.append(thead,body);wrap.appendChild(t);
      const busy=r.busiest.map(b=>b.weekday+' '+hourText(b.hour)+' ('+b.events+')').join(', ');
      grid.replaceChildren(wrap,...(group==='events'?[el('div',busy?'Busiest: '+busy+'.':'No events.','muted')]:[]));
    }
    mode.onchange=drawGrid;
    run.onclick=async()=>{
      const ticket=++reportTurn,current=()=>generation===state.generation&&box.isConnected&&ticket===reportTurn;
      run.disabled=true;report=null;grid.replaceChildren();gridControl.hidden=true;clearReview();
      out.replaceChildren(el('div','Calculating time patterns…','muted'));
      try{
        const spec={time_zone:zone.value.trim()||'UTC',work_start_hour:Number(startH.value),work_end_hour:Number(endH.value),
          work_days:dayChecks.flatMap((check,i)=>check.checked?[i+1]:[])};
        const chosen=exact.value||act.value;
        if(Array.from(chosen).length>200)throw new Error('Choose an activity label of at most 200 characters.');
        if(chosen)spec.activity=chosen;if(state.caseType)spec.case_type=state.caseType;
        if(filterOn())spec.cohort=globalCohort();
        const r=await request('',spec);
        if(!current())return;
        report={r,spec};gridControl.hidden=false;drawGrid();
        const outside=button('Inspect outside-hours events','secondary');outside.onclick=()=>inspect(spec,'outside_working_hours','Outside-hours events');
        out.replaceChildren(el('div',number(r.total_events)+' events and '+number(r.total_case_arrivals)+' new cases in '+r.settings.time_zone+'. '+(r.outside_working_hours_share===null?'':pct(r.outside_working_hours_share)+' of events fell outside '+hourText(r.settings.work_start_hour)+'–'+hourText(r.settings.work_end_hour)+' on working days.')),
          ...(r.outside_working_hours_events?[outside]:[]),el('div',r.interpretation,'muted'));
      }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current())run.disabled=false;}
    };
    return box;
  }

  function waitingSection(inspection){
    const box=section('Processing and waiting time');box.id='owgWaiting';
    box.appendChild(el('div','Separates recorded activity intervals from gaps before they start, from start/complete lifecycle values or an end-time column. Waiting includes nights, weekends and work that was not recorded. Nothing is attributed to a person.','muted'));
    const lifecycle=input('owgWaitingLifecycle','text');lifecycle.value='lifecycle:transition';lifecycle.maxLength=120;
    const end=input('owgWaitingEnd','text','for example end_time');end.maxLength=120;
    const run=button('Show processing and waiting','secondary');run.id='owgWaitingRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Lifecycle attribute',lifecycle),field('Or end-time attribute (with timezone)',end),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgWaitingStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgWaitingResults';
    const review=el('div');review.id='owgWaitingCases';
    const enabled=input('owgWaitingCalendarEnabled','checkbox');
    const days=select('owgWaitingCalendarDays',[['mon','Monday'],['tue','Tuesday'],['wed','Wednesday'],['thu','Thursday'],['fri','Friday'],['sat','Saturday'],['sun','Sunday']]);
    days.multiple=true;days.size=4;for(const option of days.options)option.selected=['mon','tue','wed','thu','fri'].includes(option.value);
    const from=input('owgWaitingCalendarFrom','text','HH:MM');from.value='09:00';from.maxLength=5;
    const until=input('owgWaitingCalendarUntil','text','HH:MM or 24:00');until.value='17:00';until.maxLength=5;
    const zone=input('owgWaitingCalendarZone','text','IANA time zone');zone.value='UTC';zone.maxLength=64;
    const holidays=el('textarea');holidays.id='owgWaitingCalendarHolidays';holidays.rows=2;holidays.maxLength=6000;
    const calendarFields=el('div',null,'row');calendarFields.append(field('Calendar working days',days),field('Calendar opens',from),field('Calendar closes',until),field('Calendar time zone',zone),field('Calendar holidays (YYYY-MM-DD)',holidays));show(calendarFields,false);
    const exportReport=button('Download calendar and elapsed aggregates','secondary');exportReport.id='owgWaitingCalendarExport';exportReport.disabled=true;show(exportReport,false);
    let artifact=null,requestVersion=0,reviewVersion=0;
    const invalidate=()=>{requestVersion++;out.replaceChildren();review.replaceChildren();statusLine.textContent='Settings changed. Run the analysis again.';run.disabled=false;artifact=null;exportReport.disabled=true;};
    for(const control of [lifecycle,end,days,from,until,zone,holidays])control.addEventListener('input',invalidate);
    enabled.addEventListener('change',()=>{show(calendarFields,enabled.checked);show(exportReport,enabled.checked);invalidate();});
    exportReport.onclick=()=>{if(artifact&&enabled.checked)download('working-calendar-aggregates.json',JSON.stringify(artifact,null,2),'application/json');};
    box.append(field('Add a declared working-calendar lens',enabled),calendarFields,row,statusLine,out,review,exportReport);
    function showHotspot(url,hotspot,calendarSpec){
      const generation=state.generation,version=requestVersion,selection=++reviewVersion;
      const current=()=>generation===state.generation&&version===requestVersion&&selection===reviewVersion;
      const title=el('h4',(calendarSpec?'Scheduled waiting':'Waiting')+' from '+hotspot.from+' to '+hotspot.to);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),controls=el('div',null,'row');
      const previous=button('Previous page','secondary'),next=button('Next page','secondary');
      controls.append(previous,next);review.replaceChildren(title,status,rows,controls);title.focus();
      const cursors=[null];let page=0,following=null;
      async function load(index){
        previous.disabled=next.disabled=true;status.textContent='Loading cases…';rows.replaceChildren();
        try{
          const path=new URL(url,window.location.origin);path.pathname+='/cases';
          const pageSpec={source:hotspot.from,destination:hotspot.to,after:cursors[index]};
          let result;
          if(calendarSpec){
            result=await (await api(path.pathname+path.search,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...calendarSpec,...pageSpec})})).json();
          }else{
            for(const [key,value] of Object.entries(pageSpec))if(value!==null)path.searchParams.set(key,value);
            result=await getJSON(path.pathname+path.search);
          }
          if(!current())return;
          if(!result.available)throw new Error(result.reason);
          page=index;following=result.next_after;
          status.textContent=Number(result.total_cases).toLocaleString()+' matching cases. Showing '+result.cases.length+' on this page.'+
            (calendarSpec?' Total scheduled waiting '+duration(result.total_scheduled_waiting_seconds)+'.':'');
          const headers=['Case','Times','Total elapsed waiting','Longest elapsed wait',...(calendarSpec?['Total scheduled waiting','Longest scheduled wait']:[]),'Evidence'];
          rows.replaceChildren(result.cases.length?table(headers,result.cases.map(item=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+item.case_id);
            open.onclick=()=>inspection.open(item.case_id);
            return [item.case_id,Number(item.instances).toLocaleString(),duration(item.waiting_seconds),duration(item.longest_wait_seconds),
              ...(calendarSpec?[duration(item.scheduled_waiting_seconds),duration(item.longest_scheduled_wait_seconds)]:[]),open];
          })):el('div','No matching cases on this page.','muted'));
          previous.disabled=page===0;next.disabled=following===null;
        }catch(error){if(current())status.textContent=error.message;}
      }
      previous.onclick=()=>load(page-1);
      next.onclick=()=>{cursors[page+1]=following;load(page+1);};
      load(0);
    }
    run.onclick=async()=>{
      const generation=state.generation,version=++requestVersion;
      const current=()=>generation===state.generation&&version===requestVersion;
      try{
        run.disabled=true;artifact=null;exportReport.disabled=true;out.replaceChildren();review.replaceChildren();statusLine.textContent='Measuring…';
        const params={lifecycle_attribute:lifecycle.value.trim()||'lifecycle:transition'};
        if(end.value.trim())params.end_attribute=end.value.trim();
        const cal=enabled.checked?simCalendar({days:'every_day',from:from.value,to:until.value,timezone:zone.value,holidays:holidays.value}):null;
        if(cal){const selected=[...days.selectedOptions].map(o=>o.value);if(!selected.length)throw new Error('Choose at least one calendar working day.');cal.hours=Object.fromEntries(selected.map(day=>[day,cal.hours[day]]));}
        const url=logPath('waiting-time',params),calendarUrl=logPath('waiting-time');
        const r=cal?await (await api(calendarUrl,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...params,working_calendar:cal})})).json():await getJSON(url);
        if(!current())return;
        if(!r.available){
          statusLine.textContent=r.reason;
          if(r.attribute_names.length)out.appendChild(el('div','Attributes in this log: '+r.attribute_names.join(', '),'muted'));
          return;
        }
        const i=r.instances,f=r.flow_efficiency;
        statusLine.textContent=Number(i.with_processing_time).toLocaleString()+' of '+Number(i.total).toLocaleString()+' activity instances have a start and an end'+(f.median===null?'.':'; in the median case, recorded intervals cover '+pct(f.median)+' of the elapsed time.')+(i.unmatched_starts?' '+Number(i.unmatched_starts).toLocaleString()+' starts have no completion yet.':'');
        // These denominators cover the entire selected cohort, not only the capped activity table.
        const coverage=r.cohort_observation_coverage;
        if(coverage&&Number.isFinite(coverage.eligible)&&Number.isFinite(coverage.processing_observed)&&Number.isFinite(coverage.waiting_observed)){
          const eligible=Math.max(0,coverage.eligible);
          const observed=(value)=>Math.max(0,Math.min(eligible,value));
          const fraction=(value)=>eligible?pct(observed(value)/eligible):'n/a';
          out.append(el('p','Cohort-wide timestamp coverage: '+observed(coverage.processing_observed).toLocaleString()+' / '+eligible.toLocaleString()+' processing observations ('+fraction(coverage.processing_observed)+'); '+observed(coverage.waiting_observed).toLocaleString()+' / '+eligible.toLocaleString()+' waiting observations ('+fraction(coverage.waiting_observed)+'). These denominators include activities omitted from the table and unfinished starts. Coverage is not a measure of data quality or workflow performance.','muted'));
        }
        if(r.activities_omitted)out.append(el('p',Number(r.activities_omitted).toLocaleString()+' additional activities are omitted by the '+Number(r.activity_result_limit).toLocaleString()+'-activity API limit. The table shows all '+Number(r.activities.length).toLocaleString()+' returned activities; use a narrower case cohort to investigate excluded activities.','muted'));
        out.append(
          table(['Activity','Instances','Processing with known duration','Median processing','90th percentile processing','Processing spread (population SD)','Waiting observations','Median waiting before','10th–90th percentile waiting','Waiting spread (population SD)','Total waiting before','Share of all waiting'],
            r.activities.map(a=>[a.activity,Number(a.instances).toLocaleString(),
              (a.processing_observations ? Number(a.processing_observations.observed).toLocaleString()+' / '+Number(a.processing_observations.eligible).toLocaleString() : Number(a.instances_with_processing_time).toLocaleString())+' ('+pct(a.processing_observation_share)+')'+(a.open_starts?' · '+Number(a.open_starts).toLocaleString()+' unfinished starts':''),duration(a.processing.median_seconds),
              duration(a.processing.p90_seconds),duration(a.processing.population_stddev_seconds),
              (a.waiting_observations ? Number(a.waiting_observations.observed).toLocaleString()+' / '+Number(a.waiting_observations.eligible).toLocaleString() : Number(a.waiting_before.instances).toLocaleString())+' ('+pct(a.waiting_observation_share)+')',duration(a.waiting_before.median_seconds),
              duration(a.waiting_before.p10_seconds)+' – '+duration(a.waiting_before.p90_seconds),
              duration(a.waiting_before.population_stddev_seconds),duration(a.waiting_before.total_seconds),pct(a.share_of_all_waiting)])),
          el('p','Spread is population standard deviation of observed durations, not a confidence interval. Percentiles and spread exclude missing durations; processing coverage includes unfinished lifecycle starts in its denominator. Tied timestamps and incomplete lifecycle data can affect these descriptive results.','muted'),
          el('h4','Where cases wait'),
          el('p','Showing '+Math.min(10,r.waiting_hotspots.length).toLocaleString()+' of '+(Number.isSafeInteger(r.waiting_hotspot_total)?r.waiting_hotspot_total:r.waiting_hotspots.length).toLocaleString()+' observed handoff types. The API returns at most '+(r.waiting_hotspot_result_limit||25)+' ranked types; omitted types are not zero-wait transitions.','muted'),
          table(['After','Before','Times','Median waiting','Share of all waiting','Evidence'],r.waiting_hotspots.slice(0,10).map(h=>{
            const inspect=button('Inspect cases','secondary');inspect.setAttribute('aria-label','Inspect cases waiting from '+h.from+' to '+h.to);
            inspect.onclick=()=>showHotspot(url,h);
            return [h.from,h.to,Number(h.count).toLocaleString(),duration(h.median_waiting_seconds),pct(h.share_of_all_waiting),inspect];
          })),
          el('div',r.interpretation,'muted'));
        if(r.working_calendar?.available){
          const c=r.working_calendar,flow=c.flow_efficiency;
          const calendarSpec={...params,working_calendar:cal,expected_evidence_sha256:c.evidence_sha256};
          out.append(el('h4','Declared working-calendar lens'),
            el('p','Calendar: '+c.calendar.timezone+'. '+c.instances_crossing_closed_time+' recorded intervals cross closed time. These are schedule-adjusted intervals; actual labor, staffing and policy remain unverified. Elapsed metrics above retain all recorded time.'),
            table(['Activity','Median scheduled processing','Median scheduled gap','Total scheduled gap'],c.activities.slice(0,25).map(a=>[a.activity,duration(a.processing.median_seconds),duration(a.waiting_before.median_seconds),duration(a.waiting_before.total_seconds)])),
            el('h4','Where cases wait during scheduled hours'),
            table(['After','Before','Times','Median scheduled waiting','Total scheduled waiting','Evidence'],c.waiting_hotspots.slice(0,10).map(h=>{
              const inspect=button('Inspect scheduled waits','secondary');
              inspect.setAttribute('aria-label','Inspect scheduled waits from '+h.from+' to '+h.to);
              inspect.onclick=()=>showHotspot(calendarUrl,h,calendarSpec);
              return [h.from,h.to,Number(h.count).toLocaleString(),duration(h.median_waiting_seconds),duration(h.total_waiting_seconds),inspect];
            })),
            el('p','Calendar flow efficiency: '+(flow.median===null?'undefined':pct(flow.median))+'. '+flow.cases_with_zero_calendar_span+' cases have no scheduled span. '+c.interpretation));
          artifact={format:'openworkgraph.working-calendar-aggregate-export.v1',
            log_reference:{log_id:r.log.log_id,case_notion:r.case_notion,imported_at:r.log.imported_at,events:r.log.events,objects:r.log.objects},
            settings:r.settings,mode_used:r.mode_used,working_calendar:c,
            elapsed:{activities:r.activities,waiting_hotspots:r.waiting_hotspots,flow_efficiency:r.flow_efficiency,instances:r.instances},
            activity_labels_included:true,raw_events_exported:false,raw_case_ids_exported:false,resource_names_exported:false,execution_authorized:false};
          exportReport.disabled=false;
          out.appendChild(el('p','Aggregate downloads include activity labels and your declared schedule. Raw events, case IDs and resource fields are excluded.','muted'));
        }else if(r.working_calendar){out.appendChild(el('p',r.working_calendar.reason||'No calendar intervals are available.'));}
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}
    };
    return box;
  }

  function dueDatesSection(activityNames,inspection){
    const box=section('Due dates');box.id='owgDue';
    box.appendChild(el('div','Did the step that matters (a payment, a shipment) happen by the date it was due? The due date comes from an attribute such as a payment due date column, or is a fixed number of days after the case started.','muted'));
    const activity=select('owgDueActivity',activityNames.slice(0,500).map(a=>[a,a]));
    if(activity.options.length)activity.selectedIndex=activity.options.length-1;
    const exact=input('owgDueActivityExact','text','Exact activity label (optional)');exact.maxLength=400;
    const lookup=activityLabelLookup(exact,{id:part=>'owgDueActivity'+part,subject:'due activity'});
    const selectedActivity=()=>exact.value||activity.value;
    exact.addEventListener('input',lookup.reset);activity.addEventListener('change',()=>{exact.value='';lookup.reset();});
    const mode=select('owgDueMode',[['attribute','From an attribute'],['days','Days after the case starts']]);
    const attribute=input('owgDueAttribute','text','e.g. due_date');attribute.maxLength=200;attribute.autocomplete='off';
    const days=input('owgDueDays','number');days.min='0.01';days.step='any';days.value='30';
    const early=select('owgDueEarly',[['','No early window'],['3','Early if more than 3 days before'],['7','Early if more than 7 days before'],['14','Early if more than 14 days before']]);
    const asOf=input('owgDueAsOf','datetime-local');asOf.step='1';
    const attributeField=field('Due-date attribute',attribute),daysField=field('Days after start',days);
    const sync=()=>{attributeField.hidden=mode.value!=='attribute';daysField.hidden=mode.value!=='days';};mode.onchange=sync;sync();
    const run=button('Check due dates','secondary');run.id='owgDueRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Activity that is due',activity),field('Exact due activity',exact),lookup.wrap,field('Due date',mode),attributeField,daysField,field('Early window',early),field('As of (UTC, optional)',asOf),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgDueStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgDueResults';
    const review=el('div');review.id='owgDueCaseReview';
    const alertCount=input('owgDueAlertCount','number');alertCount.min='0';alertCount.step='1';alertCount.value='0';
    const alertSave=button('Alert me','secondary');alertSave.id='owgDueAlertSave';
    const alertMessage=el('div',null,'muted');alertMessage.id='owgDueAlertMessage';alertMessage.setAttribute('role','status');alertMessage.setAttribute('aria-live','polite');
    const alertRow=el('div',null,'row');alertRow.style.alignItems='end';alertRow.append(field('Signal when open overdue cases are more than',alertCount),alertSave);
    box.append(row,statusLine,out,review,alertRow,alertMessage);
    alertSave.onclick=async()=>{
      const chosen=selectedActivity();
      if(!chosen||Array.from(chosen).length>200){alertMessage.textContent='Choose an activity label of 1 to 200 characters.';return;}
      const when={kind:'due_date',activity:chosen,metric:'open_overdue_cases',operator:'above',threshold:Math.max(0,Math.floor(Number(alertCount.value)||0))};
      if(mode.value==='attribute'){if(!attribute.value.trim()){alertMessage.textContent='Enter the name of the due-date attribute.';return;}when.due_attribute=attribute.value.trim();}
      else{if(!(Number(days.value)>0)){alertMessage.textContent='Enter a number of days above 0.';return;}when.due_days=Number(days.value);}
      const sig={name:('Overdue '+chosen).slice(0,120),when};if(state.caseType)sig.case_type=state.caseType;
      alertSave.disabled=true;
      try{await api('/v1/event-logs/'+encodeURIComponent(state.logId)+'/signals',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(sig)});
        document.querySelectorAll('#owgEventLogSignals').forEach(node=>node.dispatchEvent(new CustomEvent('owg-signals-changed')));
        alertMessage.textContent='Saved as a signal. Use Check signals to evaluate it; it counts open cases past their due date each time.';}
      catch(error){alertMessage.textContent=error.message;}
      finally{alertSave.disabled=false;}};
    const pct=x=>x===null||x===undefined?'—':Math.round(x*1000)/10+'%';
    const names={on_time:'On time',early:'Early',late:'Late',open_overdue:'Open, overdue',open_not_due:'Open, not yet due',no_due_date:'No due date',unreadable_due_date:'Unreadable due date'};
    const generation=state.generation;let reviewTurn=0,reportTurn=0;
    for(const control of [activity,exact,mode,attribute,days,early,asOf])control.addEventListener('input',()=>{
      ++reviewTurn;++reportTurn;run.disabled=false;out.replaceChildren();review.replaceChildren();
      statusLine.textContent='Settings changed. Check due dates again.';
    });
    function showGroup(url,group){
      const generation=state.generation,turn=++reviewTurn;
      const current=()=>generation===state.generation&&turn===reviewTurn;
      const title=el('h4',names[group]);title.tabIndex=-1;
      const message=el('div');message.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const previous=button('Previous page','secondary'),next=button('Next page','secondary');
      nav.append(previous,next);
      review.replaceChildren(title,message,rows,nav);
      title.focus();
      const cursors=[null];let index=0,following=null;
      const date=value=>value?value.replace('T',' ').slice(0,16)+' UTC':'—';
      async function load(page){
        previous.disabled=next.disabled=true;
        message.textContent='Loading cases…';
        try{
          const path=new URL(url,window.location.origin);
          path.pathname+='/cases';
          path.searchParams.set('due_group',group);
          if(cursors[page]!==null)path.searchParams.set('after',cursors[page]);
          const result=await getJSON(path.pathname+path.search);
          if(!current())return;
          index=page;following=result.next_after;
          message.textContent=Number(result.total).toLocaleString()+' cases in this group. Showing '+result.cases.length+' on this page.'+
            (result.as_of?' Status as of '+result.as_of.replace('T',' ').replace('Z',' UTC')+'. Case history shows all retained events.':'');
          rows.replaceChildren(result.cases.length?table(['Case','Due','Done','Days from due','Evidence'],result.cases.map(c=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+c.case_id);
            open.onclick=()=>inspection.open(c.case_id);
            return [c.case_id,date(c.due_at),date(c.done_at),c.days_from_due??'—',open];
          })):el('div','No cases on this page.','muted'));
        }catch(error){if(current())message.textContent=error.message;}
        finally{if(current()){previous.disabled=index===0;next.disabled=following===null;}}
      }
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    run.onclick=async()=>{
      ++reviewTurn;review.replaceChildren();
      const turn=++reportTurn,current=()=>generation===state.generation&&box.isConnected&&turn===reportTurn;
      const chosen=selectedActivity();
      if(!chosen||Array.from(chosen).length>200){statusLine.textContent='Choose an activity label of 1 to 200 characters.';out.replaceChildren();return;}
      const params={due_activity:chosen};
      if(mode.value==='attribute'){if(!attribute.value.trim()){statusLine.textContent='Enter the name of the due-date attribute.';out.replaceChildren();return;}params.due_attribute=attribute.value.trim();}
      else{if(!(Number(days.value)>0)){statusLine.textContent='Enter a number of days above 0.';out.replaceChildren();return;}params.due_days=days.value;}
      if(early.value)params.early_days=early.value;
      if(asOf.value)params.as_of=asOf.value+'Z';
      const cohort=globalCohort();
      run.disabled=true;statusLine.textContent='Checking due dates…';out.replaceChildren();
      try{
        const url=logPath('due-dates',params);
        const r=await getJSON(url);
        if(!current())return;
        const g=r.groups;
        const completed=r.on_time_share_of_done===null?'No cases with readable due dates have a recorded '+r.activity+' completion.':
          r.activity+' happened on time in '+pct(r.on_time_share_of_done)+' of the cases where it happened ('+Number(g.on_time).toLocaleString()+' on time, '+Number(g.late).toLocaleString()+' late'+(r.early_days?', '+Number(g.early).toLocaleString()+' early':'')+').';
        statusLine.textContent=completed+' '+Number(g.open_overdue).toLocaleString()+' open cases are overdue.'+(r.days_late.median!==null?' Late cases were a median '+r.days_late.median+' days late.':'')+((g.no_due_date+g.unreadable_due_date)?' '+Number(g.no_due_date+g.unreadable_due_date).toLocaleString()+' cases have no readable due date.':'');
        out.appendChild(table(['Group','Cases','Evidence'],Object.keys(names).filter(k=>g[k]||k==='on_time'||k==='late').map(k=>{
          const inspect=button('Inspect cases','secondary');inspect.setAttribute('aria-label','Inspect '+names[k]+' cases');
          inspect.disabled=!g[k];inspect.onclick=()=>showGroup(url,k);
          return [names[k],Number(g[k]).toLocaleString(),inspect];
        })));
        if(r.by_due_month.length>1){out.appendChild(el('h4','By due month'));
          out.appendChild(table(['Due month','Due','On time','Late','Open, overdue','On time of done'],r.by_due_month.map(m=>[m.due_month,String(m.due),String(m.on_time),String(m.late),String(m.open_overdue),pct(m.on_time_share_of_done)])));}
        if(r.most_late_cases&&r.most_late_cases.length){const more=document.createElement('details');more.appendChild(el('summary','Most late cases ('+r.most_late_cases.length+')'));
          more.appendChild(table(['Case','Days late','Done','Due'],r.most_late_cases.map(c=>[String(c.case_id),String(c.days_late),c.done_at.replace('T',' ').slice(0,16),c.due_at.replace('T',' ').slice(0,16)])));out.appendChild(more);}
        if(r.as_of)out.append(el('p','Status as of '+r.as_of.replace('T',' ').replace('Z',' UTC')+'. '+
          (r.deadline_attribute_basis?'Deadlines use event attributes recorded by the cutoff. ':'')+
          'Latest retained event in this case notion '+(r.log_end?.replace('T',' ').replace('Z',' UTC')||'unavailable')+'.','muted'));
        const report={...r,cohort};delete report.most_late_cases;
        const exports=exportButtons('owgDueExport',()=>report,value=>[
          ['Log ID','Case notion','Activity','Due attribute','Days after start','Early window (days)','As of (UTC)','Latest retained event (UTC)','Group','Cases'],
          ...Object.entries(value.groups).map(([group,count])=>[value.log_id,value.case_notion,value.activity,value.due.attribute,
            value.due.days_after_start,value.early_days,value.as_of||value.log_end,value.log_end,group,count])]);
        exports.enable(true);out.append(el('div',r.caveat,'muted'),exports.node);
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}};
    return box;
  }

  function driftSection(inspection){
    const box=section('Changes over time');box.id='owgConceptDrift';
    box.appendChild(el('div','Finds when the way cases run changed: cases are grouped by when they started, and each window\'s paths are compared with the next. A change point means the difference is larger than random splits of the same cases give. It does not say why, and a change in how events are recorded looks the same.','muted'));
    const windowKind=select('owgConceptDriftWindow',[['month','Month'],['week','Week'],['cases','Fixed number of cases']]);
    const perWindow=input('owgConceptDriftCases','number');perWindow.min='20';perWindow.step='1';perWindow.value='500';
    const casesField=field('Cases per window',perWindow);show(casesField,false);
    const run=button('Find changes','secondary');run.id='owgConceptDriftRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Window',windowKind),casesField,run);
    const statusLine=el('div',null,'muted');statusLine.id='owgConceptDriftStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgConceptDriftResults';
    const review=el('div');review.id='owgConceptDriftCaseReview';
    box.append(row,statusLine,out,review);
    const generation=state.generation;
    let revision=0,selection=0;
    function reset(){
      ++revision;run.disabled=false;out.replaceChildren();review.replaceChildren();
      statusLine.textContent='Settings changed. Find changes again.';
    }
    windowKind.onchange=()=>{show(casesField,windowKind.value==='cases');reset();};
    perWindow.oninput=reset;
    function reviewWindow(url,index,reportedWindow,path){
      const report=revision,chosen=++selection;
      const current=()=>generation===state.generation&&report===revision&&chosen===selection;
      const label=reportedWindow.window;
      const title=el('h4',label+(path?' · '+path.path:''));title.tabIndex=-1;
      const message=el('div');message.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const prev=button('Previous page','secondary'),next=button('Next page','secondary');
      nav.append(prev,next);review.replaceChildren(title,message,rows,nav);title.focus();
      const cursors=[null];let page=0,more=null;
      async function load(at){
        prev.disabled=next.disabled=true;rows.replaceChildren();message.textContent='Loading sampled cases…';
        let loaded=false;
        try{
          const endpoint=new URL(url,window.location.origin);endpoint.pathname+='/cases';
          const spec={window_index:index,expected_window:label,expected_sample_sha256:reportedWindow.sample_sha256};
          if(path){spec.source=path.from;spec.destination=path.to;}
          if(cursors[at]!==null)spec.after=cursors[at];
          const result=await (await api(endpoint.pathname+endpoint.search,{method:'POST',
            headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          if(!current())return;
          page=at;more=result.next_after;loaded=true;
          const n=value=>Number(value).toLocaleString();
          message.textContent=n(result.matching_cases)+' matches in '+n(result.sampled_cases)+' sampled cases ('+n(result.window_cases)+' cases in the window). Showing '+result.cases.length+'.';
          rows.replaceChildren(result.cases.length?table(['Case','Observed duration','Evidence'],result.cases.map(item=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+item.case_id);
            open.onclick=()=>inspection.open(item.case_id);
            return [item.case_id,duration(item.duration_seconds),open];
          })):el('div','No sampled cases match.','muted'));
        }catch(error){if(current())message.textContent=error.message;}
        finally{if(current()){prev.disabled=!loaded||page===0;next.disabled=!loaded||more===null;}}
      }
      prev.onclick=()=>load(page-1);next.onclick=()=>{cursors[page+1]=more;load(page+1);};
      load(0);
    }
    run.onclick=async()=>{
      const report=++revision;
      const current=()=>generation===state.generation&&report===revision;
      try{
        run.disabled=true;out.replaceChildren();review.replaceChildren();statusLine.textContent='Comparing windows…';
        const params={window:windowKind.value};
        if(windowKind.value==='cases'){const n=Math.round(Number(perWindow.value));if(!(n>=20))throw new Error('Use at least 20 cases per window.');params.window_cases=String(n);params.min_cases=String(Math.max(10,Math.min(30,n)));}
        const url=logPath('drift',params),r=await getJSON(url);
        if(!current())return;
        const omitted=r.boundaries_not_tested||[];
        statusLine.textContent=r.change_points.length+' change point'+(r.change_points.length===1?'':'s')+' among '+r.boundaries_tested+' window boundaries tested'+(omitted.length?' ('+omitted.length+' skipped)':'')+'.';
        const byAfter=new Map(r.boundaries.map(b=>[b.after,b]));
        const skipped=new Map(omitted.map(b=>[b.after,b]));
        const reason=b=>({no_directly_follows_paths:'No sampled cases with a directly-follows path',insufficient_path_support:'Too few sampled cases with paths'})[b.reason]||'Too few sampled cases';
        const insufficient=b=>b.insufficient_side||b.missing_paths_side||b.insufficient_path_support_side||'';
        const sideLabel={both:'both windows',before:'previous window',after:'this window'};
        const p=v=>v<0.0001?'< 0.0001':v.toFixed(4);
        const windows=new Map(r.windows.map((w,index)=>[w.window,index]));
        const inspect=(label,path)=>{
          const open=button('Inspect sampled cases','secondary');
          open.setAttribute('aria-label','Inspect sampled cases in '+label+(path?' with '+path.path:''));
          const index=windows.get(label);
          open.onclick=()=>reviewWindow(url,index,r.windows[index],path);
          return open;
        };
        const exports=exportButtons('owgConceptDriftExport',()=>r,()=>[
          ['Log ID','Case notion','Previous window','Window','Cases','Sampled cases','Sampled cases with paths','Median case duration (seconds)','Boundary status','Reason skipped','Insufficient side','Distance','p value','Sample digest'],
          ...r.windows.map((w,i)=>{
            const b=byAfter.get(w.window),skip=skipped.get(w.window);
            return [r.log.log_id,r.case_notion,r.windows[i-1]?.window??'',w.window,w.cases,w.sampled_cases,w.sampled_cases_with_paths,
              w.median_case_duration_seconds,b?(b.change_point?'Change point':'Tested'):skip?'Skipped':'',skip?reason(skip):'',skip?insufficient(skip):'',b?.distance,b?.p_value,w.sample_sha256];
          })]);
        exports.enable(true);
        out.append(exports.node,el('p',r.log.name+' · '+r.case_notion+'. Boundaries require at least '+r.settings.min_cases+' sampled cases with paths on each side.','muted'),
          table(['Window','Cases','Sampled cases','Sampled cases with paths','Median case time','Change from previous window','Evidence'],r.windows.map(w=>{
            const b=byAfter.get(w.window),skip=skipped.get(w.window);
            const side=skip?sideLabel[insufficient(skip)]:'';
            const boundary=b?(b.change_point?'Change point · ':'')+'distance '+b.distance.toFixed(3)+', p '+p(b.p_value):skip?'Skipped · '+reason(skip)+(side?' ('+side+')':''):'—';
            return [w.window,Number(w.cases).toLocaleString(),Number(w.sampled_cases).toLocaleString(),Number(w.sampled_cases_with_paths).toLocaleString(),duration(w.median_case_duration_seconds),boundary,inspect(w.window)];
          })));
        if(windowKind.value!=='cases'){
          const note=el('div');note.id='owgConceptDriftMarkers';out.appendChild(note);
          getJSON('/v1/event-logs/'+encodeURIComponent(state.logId)+'/change-markers').then(m=>{
            if(!current()||!m.markers.length)return;
            const starts=r.windows.map(w=>w.window);
            const windowOf=day=>{let found=null;starts.forEach(s=>{if(s<=day)found=s;});return found;};
            const points=new Set(r.change_points.map(c=>c.after));
            note.append(el('h4','Your recorded changes'),table(['Change','Date','Window','At a change point'],m.markers.map(x=>{
              const day=x.marked_at.slice(0,10),w=x.within_log?windowOf(day):null;
              return [x.label,day,w||'Outside the analysed windows',w&&(points.has(w)||points.has(starts[starts.indexOf(w)+1]))?'Yes':'No'];
            })),el('div','A change you recorded near a change point may help explain it; it does not prove the cause.','muted'));
          }).catch(()=>{});
        }
        r.change_points.forEach(c=>{
          out.appendChild(el('h4','Paths that moved most: '+c.before+' → '+c.after));
          out.appendChild(table(['Path','Sampled share before','Sampled share after','Before cases','After cases'],c.paths_that_moved.map(m=>[
            m.path,pct(m.case_share_before),pct(m.case_share_after),inspect(c.before,m),inspect(c.after,m)
          ])));
        });
        out.appendChild(el('div',r.interpretation,'muted'));
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}
    };
    return box;
  }

  const sections=Object.freeze({timePatternSection,waitingSection,dueDatesSection,driftSection});
  window.owgEventLogTemporal={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-temporal-v1',window.owgEventLogTemporal);
})();
