/* Retained cost model management and optional calculation UI.
 * No requests or DOM changes at script load. The workspace supplies the
 * selected log, owner-scoped HTTP adapter and explicit feature availability. */
(() => {
  'use strict';
  function create(host, activityNames, inspection) {
    const {state, analysisEnabled, el, field, input, button, pct, api, getJSON, table, section, activityLabelLookup, download, filterOn, globalCohort}=host;
    function costSection(activityNames,inspection){
      const box=section('Process cost');box.id='owgEventLogCosts';
      box.appendChild(el('div','Enter what one execution of each activity costs, and optionally what each hour a case stays open costs. The log does not record what work cost: these figures are your model applied to the observed events.','muted'));
      const currency=input('owgCostCurrency','text');currency.value='EUR';currency.maxLength=3;currency.size=4;currency.autocomplete='off';
      const hourly=input('owgCostHourly','number');hourly.min='0';hourly.step='any';hourly.value='0';
      const fallback=input('owgCostDefault','number','none');fallback.min='0';fallback.step='any';
      const controls=el('div',null,'row');controls.style.alignItems='end';
      controls.append(field('Currency (ISO code)',currency),field('Cost per hour a case is open',hourly),field('Cost of activities left blank',fallback));
      const shown=activityNames.slice(0,200);
      const suggested=new Set(shown),prices=new Map();let priceId=0;
      const priceTable=table(['Activity','Cost per execution'],[]),priceBody=priceTable.querySelector('tbody');
      const extraActivity=input('owgCostExactActivity','text');extraActivity.maxLength=400;
      const lookup=activityLabelLookup(extraActivity,{id:part=>'owgCostExactActivity'+part,subject:'priced activity'});
      const addActivity=button('Add activity price','secondary');addActivity.id='owgCostAddActivity';
      const pricedOnly=input('owgCostPricedOnly','checkbox');
      const exactPrice=document.createElement('details');
      exactPrice.append(el('summary','Price another activity'),field('Exact activity label',extraActivity),lookup.wrap,addActivity);
      extraActivity.addEventListener('input',lookup.reset);
      const run=button('Calculate cost','secondary');run.id='owgCostRun';
      const out=el('div');out.id='owgCostResults';out.setAttribute('role','status');
      box.append(controls,exactPrice,field('Show priced activities only',pricedOnly),priceTable);
      if(activityNames.length>shown.length)box.appendChild(el('div','The first '+shown.length+' activities are suggested. Search for any other activity or enter its exact label.','muted'));
      const saveModel=button('Save prices','secondary');saveModel.id='owgCostSaveModel';saveModel.title='Keep these prices with the log; the HTML report then includes a cost section';
      const forget=button('Forget saved prices','secondary');forget.id='owgCostForgetModel';forget.disabled=true;
      const restore=button('Load saved prices','secondary');restore.id='owgCostRestoreModel';restore.disabled=true;
      const modelStatus=el('div',null,'muted');modelStatus.id='owgCostModelStatus';modelStatus.setAttribute('role','status');
      const actions=el('div',null,'row');
      if(analysisEnabled)actions.append(run);
      actions.append(saveModel,restore,forget);
      if(!analysisEnabled)box.appendChild(el('p','New cost calculations are disabled on this server. Saved price models can still be managed.','muted'));
      const modelFormat='openworkgraph.event-log-cost-model.v1',modelFileLimit=768*1024;
      const file=input('owgCostModelFile','file');file.accept='.json,application/json';
      const loadFile=button('Load previewed prices','secondary');loadFile.id='owgCostLoadFile';loadFile.disabled=true;
      const downloadFile=button('Download cost model JSON','secondary');downloadFile.id='owgCostDownloadModel';
      const transfer=document.createElement('details');transfer.id='owgCostTransfer';
      const transferStatus=el('div',null,'muted');transferStatus.setAttribute('role','status');
      transfer.append(el('summary','Transfer cost model'),field('Preview cost model JSON',file),loadFile,downloadFile,transferStatus);
      const evidence=el('div');evidence.id='owgCostCaseReview';
      box.append(actions,modelStatus,transfer,out,evidence);
      const generation=state.generation,logId=state.logId,caseType=state.caseType;
      const modelPath=()=>'/v1/event-logs/'+encodeURIComponent(logId)+'/cost-model';
      const currentSelection=()=>generation===state.generation&&logId===state.logId;
      const readModel=()=>{
        const activity_costs=Object.create(null);
        const price=(value,label)=>{
          const number=Number(value);
          if(!(number>=0&&number<=1e9))throw new Error('Enter a cost from 0 to 1 billion for '+label+'.');
          return number;
        };
        for(const [name,{node}] of prices)if(node.value!=='')activity_costs[name]=price(node.value,name);
        const code=currency.value.trim().toUpperCase();
        if(!/^[A-Z]{3}$/.test(code))throw new Error('Enter a three-letter currency code.');
        const model={currency:code,activity_costs,hourly_open_case_cost:price(hourly.value||0,'each open hour')};
        if(fallback.value!=='')model.default_activity_cost=price(fallback.value,'unpriced activities');
        const priced=Object.keys(activity_costs).length;
        if(priced>500)throw new Error('Price at most 500 individual activities.');
        if(!priced&&model.default_activity_cost===undefined&&!model.hourly_open_case_cost)throw new Error('Enter an activity cost, a default cost, or an hourly cost.');
        return model;
      };
      let revision=0,formRevision=0,savedVersion=0,saved=null,previewTurn=0,candidate=null,saving=false;
      const syncSaved=()=>{saveModel.disabled=saving;forget.disabled=restore.disabled=saving||!saved;};
      function invalidate(){
        revision++;run.disabled=false;out.replaceChildren();evidence.replaceChildren();
      }
      function editPrices(){formRevision++;invalidate();}
      function updatePriceVisibility(){
        for(const {node,row} of prices.values())row.hidden=pricedOnly.checked&&node.value==='';
      }
      function ensurePrice(name){
        if(prices.has(name))return prices.get(name).node;
        const node=input('owgCostActivity'+priceId++,'number');node.min='0';node.step='any';node.style.width='8em';
        node.setAttribute('aria-label','Cost of one '+name);
        const row=el('tr'),cell=el('td');cell.append(node);row.append(el('td',name),cell);priceBody.append(row);
        prices.set(name,{node,row});
        node.addEventListener('input',()=>{editPrices();if(node.value!=='')updatePriceVisibility();});
        node.addEventListener('blur',updatePriceVisibility);
        return node;
      }
      shown.forEach(ensurePrice);
      pricedOnly.onchange=updatePriceVisibility;
      for(const control of [currency,hourly,fallback])control.addEventListener('input',editPrices);
      addActivity.onclick=()=>{
        const name=extraActivity.value;
        if(!name||Array.from(name).length>200){modelStatus.textContent='Enter an exact activity label of 1 to 200 characters.';return;}
        if(!prices.has(name)&&prices.size-suggested.size>=500){modelStatus.textContent='Clear unused activity rows by loading a saved or portable model.';return;}
        pricedOnly.checked=false;
        const node=ensurePrice(name);editPrices();updatePriceVisibility();node.focus();
      };
      function applyModel(model){
        currency.value=model.currency;hourly.value=String(model.hourly_open_case_cost);
        fallback.value=model.default_activity_cost==null?'':String(model.default_activity_cost);
        for(const [name,{node,row}] of prices){
          if(!suggested.has(name)&&!Object.hasOwn(model.activity_costs,name)){row.remove();prices.delete(name);}
          else node.value='';
        }
        for(const [name,value] of Object.entries(model.activity_costs))ensurePrice(name).value=String(value);
        editPrices();updatePriceVisibility();
      }
      restore.onclick=()=>{if(saved){applyModel(saved);modelStatus.textContent='Loaded saved prices into the editor.';}};
      getJSON(modelPath()).then(r=>{
        if(generation!==state.generation||savedVersion||!r.saved)return;
        saved=r.saved.model;syncSaved();
        if(formRevision){modelStatus.textContent='Saved prices are available. Load them to replace your edits.';return;}
        applyModel(saved);
        modelStatus.textContent='Prices saved '+String(r.saved.saved_at).slice(0,16).replace('T',' ')+' UTC are filled in. The HTML report includes a cost section.';
      }).catch(()=>{});
      saveModel.onclick=async()=>{
        if(!currentSelection())return;
        saving=true;syncSaved();
        try{const r=await (await api(modelPath(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(readModel())})).json();
          savedVersion++;saved=r.model;modelStatus.textContent='Prices saved. The HTML report and its saved copies now include a cost section.';}
        catch(error){modelStatus.textContent=error.message;}finally{saving=false;syncSaved();}
      };
      forget.onclick=async()=>{
        if(!currentSelection())return;
        saving=true;syncSaved();
        try{await api(modelPath()+'/delete',{method:'POST'});savedVersion++;saved=null;modelStatus.textContent='Saved prices forgotten. The report no longer includes a cost section.';}
        catch(error){modelStatus.textContent=error.message;}finally{saving=false;syncSaved();}
      };
      file.onchange=async()=>{
        const turn=++previewTurn,selected=file.files[0];
        candidate=null;loadFile.disabled=true;transferStatus.textContent='';
        if(!selected)return;
        if(selected.size>modelFileLimit){transferStatus.textContent='Choose an OWG cost model file of at most 768 KiB.';return;}
        const current=()=>turn===previewTurn&&generation===state.generation&&box.isConnected;
        try{
          const result=await (await api(modelPath()+'/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:selected})).json();
          if(!current())return;
          candidate=result.model;loadFile.disabled=false;
          transferStatus.textContent=candidate.currency+' · '+Object.keys(candidate.activity_costs).length+' activity prices. Load them into the editor to review.';
        }catch(error){if(current())transferStatus.textContent=error.message;}
      };
      loadFile.onclick=()=>{
        if(!candidate)return;
        applyModel(candidate);candidate=null;file.value='';loadFile.disabled=true;
        transferStatus.textContent='Loaded into the editor. Use Save prices to keep this model with the log.';
      };
      downloadFile.onclick=()=>{
        try{
          const packet={format:modelFormat,model:readModel()};
          const formatted=JSON.stringify(packet,null,2);
          const text=new TextEncoder().encode(formatted).length<=modelFileLimit?formatted:JSON.stringify(packet);
          download('owg-cost-model.json',text,'application/json');
        }catch(error){transferStatus.textContent=error.message;}
      };
      run.onclick=async()=>{
        if(!analysisEnabled||!currentSelection())return;
        invalidate();
        const ticket=revision;
        const current=()=>box.isConnected&&generation===state.generation&&ticket===revision;
        run.disabled=true;
        try{
          const spec=readModel();
          if(caseType)spec.case_type=caseType;
          if(filterOn())spec.cohort=globalCohort();
          const r=await (await api('/v1/event-logs/'+encodeURIComponent(logId)+'/costs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          if(!current())return;
          let money;try{money=new Intl.NumberFormat(undefined,{style:'currency',currency:r.currency});}catch(_){money={format:v=>r.currency+' '+Number(v).toFixed(2)};}
          const m=v=>v===null||v===undefined?'—':money.format(v);
          const cpc=r.cost_per_case;
          const summary=table(['Total','Activities','Time cases are open','Repeated executions','Per case: mean','median','90th percentile'],
            [[m(r.total_cost),m(r.activity_cost),m(r.holding_cost),m(r.repeated_execution_cost)+' ('+pct(r.repeated_execution_share)+')',m(cpc.mean),m(cpc.median),m(cpc.p90)]]);
          const acts=table(['Activity','Executions','Unit cost','Cost','Share','Repeated executions','Their cost'],r.activities.map(a=>[a.activity,Number(a.events).toLocaleString(),a.unit_cost===null?'no price':m(a.unit_cost)+(a.price_source==='default'?' (default)':''),m(a.cost),pct(a.share_of_activity_cost),Number(a.repeated_executions).toLocaleString(),m(a.repeated_execution_cost)]));
          function review(label,variant){
            const panel=el('div'),heading=el('h4',label);heading.tabIndex=-1;
            const message=el('div',null,'muted');message.setAttribute('role','status');
            const list=el('div'),first=button('First case page','secondary'),next=button('Next case page','secondary');
            panel.append(heading,message,list,first,next);evidence.replaceChildren(panel);heading.focus();
            let cursor=null;
            async function load(offset){
              if(!current()||!currentSelection())return;
              first.disabled=next.disabled=true;
              message.textContent='Loading case costs…';
              try{
                const path='/v1/event-logs/'+encodeURIComponent(logId)+'/costs/cases';
                const result=await (await api(path,{method:'POST',headers:{'Content-Type':'application/json'},
                  body:JSON.stringify({model:spec,variant_id:variant,offset})})).json();
                if(!current()||!panel.isConnected)return;
                cursor=result.next_offset;
                message.textContent=Number(result.selected_cases).toLocaleString()+' matching cases, highest cost first.';
                list.replaceChildren(table(['Case','Total','Activity cost','Elapsed-time cost','Repeat cost (included in activity cost)','Unpriced executions'],
                  result.cases.map(c=>{
                    const open=button(c.case_id,'secondary');
                    open.setAttribute('aria-label','Open case '+c.case_id);
                    open.onclick=()=>inspection.open(c.case_id);
                    return [open,m(c.total_cost),m(c.activity_cost),m(c.holding_cost),m(c.repeated_execution_cost),c.unpriced_events];
                  })));
                first.disabled=offset===0;next.disabled=cursor===null;
              }catch(error){
                if(current()&&panel.isConnected){
                  message.textContent=error.message;
                  const retry=button('Retry','secondary');retry.onclick=()=>load(offset);list.replaceChildren(retry);
                }
              }
            }
            first.onclick=()=>load(0);next.onclick=()=>load(cursor);load(0);
          }
          const browse=button('Review case costs','secondary');browse.onclick=()=>review('Case costs');
          const variants=table(['Variant','Cases','Cost per case','Total','Repeated executions per case'],r.costliest_variants.map(v=>{
            const label=v.path.slice(0,20).join(' → ')+(v.path.length>20?' … ('+v.path.length+' steps)':'');
            const open=button(Number(v.cases).toLocaleString(),'secondary');
            open.setAttribute('aria-label','Review costs for '+label);open.onclick=()=>review('Case costs for '+label,v.variant_id);
            return [label,open,m(v.cost_per_case),m(v.total_cost),m(v.repeated_execution_cost_per_case)];
          }));
          const nodes=[el('div',Number(r.cases).toLocaleString()+' cases, '+Number(r.events).toLocaleString()+' events.','muted'),summary,browse];
          if(r.unpriced_events)nodes.push(el('div','No price for '+r.unpriced_activities.map(a=>a.activity).join(', ')+': '+Number(r.unpriced_events).toLocaleString()+' executions are left out of the totals.','muted'));
          nodes.push(el('h4','Cost by activity'),acts,el('h4','Costliest variants'),variants,el('div',r.interpretation,'muted'));
          out.replaceChildren(...nodes);
        }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
        finally{if(current())run.disabled=false;}
      };
      return box;
    }
    return costSection(activityNames,inspection);
  }
  window.owgEventLogCostReview=Object.freeze({create});
})();
