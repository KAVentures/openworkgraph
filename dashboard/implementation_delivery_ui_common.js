/* Shared DOM primitives for the entirely local implementation study workbench. */
import {canonical,requireValue,pin} from './implementation_delivery_study.js';
import {readJsonFile,fileDigest} from './implementation_delivery_operator.js';

export function node(tag,text){
  const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;
}
export function button(text){
  const n=node('button',text);n.type='button';return n;
}
export function field(label,control){
  const n=node('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';control.style.maxWidth='100%';
  // A wrapping select's dynamic option text must not change its accessible name.
  if(control.tagName==='SELECT'&&!control.hasAttribute('aria-label')&&!control.hasAttribute('aria-labelledby'))control.setAttribute('aria-label',label);
  n.append(control);return n;
}
export function select(options,value){
  const n=node('select');
  for(const [key,label] of options){const o=node('option',label);o.value=String(key);n.append(o);}
  if(value!==undefined)n.value=String(value);return n;
}
export function input(value='',placeholder='',maxLength=96){
  const n=node('input');n.value=String(value);n.placeholder=placeholder;n.maxLength=maxLength;return n;
}
export function area(value='',placeholder='',maxLength=4000){
  const n=node('textarea');n.value=String(value);n.placeholder=placeholder;n.maxLength=maxLength;n.rows=4;
  n.style.width='100%';n.style.boxSizing='border-box';return n;
}
export function fileInput(accept=''){
  const n=node('input');n.type='file';if(accept)n.accept=accept;return n;
}
export function check(value=false){
  const n=node('input');n.type='checkbox';n.checked=value===true;return n;
}
export function status(text=''){
  const n=node('p',text);n.setAttribute('role','status');n.setAttribute('aria-live','polite');return n;
}
export function section(id,summary,description){
  const n=node('details');n.id=id;n.style.minWidth='0';n.style.overflowWrap='anywhere';n.append(node('summary',summary));
  if(description)n.append(node('p',description));return n;
}
export function box(title){
  const n=node('fieldset');n.style.minWidth='0';n.style.maxWidth='100%';n.style.overflowWrap='anywhere';n.append(node('legend',title));return n;
}
export function list(items){
  const n=node('ul');for(const i of items)n.append(node('li',i));return n;
}
export function table(headers,rows){
  const n=node('table');n.style.width='100%';n.style.borderCollapse='collapse';
  const head=node('thead'),hr=node('tr');
  for(const text of headers){const th=node('th',text);th.scope='col';th.style.textAlign='left';hr.append(th);}
  head.append(hr);n.append(head);const body=node('tbody');
  for(const row of rows){
    const tr=node('tr');
    for(const text of row){const td=node('td',text);td.style.overflowWrap='anywhere';td.style.padding='0.25rem';tr.append(td);}
    body.append(tr);
  }
  n.append(body);return n;
}
export function clone(value){return JSON.parse(canonical(value));}
export function opaqueError(err){
  // Never echo raw uploaded content, provider output or parser exception text.
  // Validation messages in these modules are deliberately constant, but a
  // platform exception may include a filename or business data.
  if(err instanceof Error&&err.name==='Error'&&typeof err.message==='string'&&
    err.message.length<=300&&!/[\r\n]/.test(err.message))return err.message;
  return 'Local validation refused; check the selected files and retained pins.';
}
export function downloadJson(download,name,value){
  requireValue(typeof download==='function','Local download callback unavailable.');
  download(name,'application/json',canonical(value)+'\n');
}
export function integerText(value,label){
  requireValue(typeof value==='string'&&/^\d+$/.test(value),'Enter a whole number for '+label+'.');
  const n=Number(value);requireValue(Number.isSafeInteger(n),'Number is outside the safe integer range.');return n;
}
export function timestampMinute(value){
  const n=Date.parse(value);requireValue(Number.isFinite(n)&&n>=0&&n%60000===0,'Enter a UTC minute without seconds.');
  return n/60000;
}
export function utcLabel(value){
  return Number.isSafeInteger(value)?new Date(value*60000).toISOString().slice(0,16)+'Z':'Unknown';
}
export function ratioLabel(value){
  if(value===null||value===undefined)return 'Unknown';
  if(!Number.isSafeInteger(value.numerator)||!Number.isSafeInteger(value.denominator)||value.denominator<=0)return 'Unknown';
  return value.numerator+'/'+value.denominator;
}
export function rateLabel(value){
  if(!value?.lower||!value?.upper)return 'Unknown';
  const a=value.lower,b=value.upper;
  const percent=v=>(100*v.numerator/v.denominator).toFixed(1)+'%';
  return a.numerator===b.numerator&&a.denominator===b.denominator?
    percent(a)+' ('+ratioLabel(a)+')':percent(a)+'–'+percent(b)+' ('+ratioLabel(a)+' to '+ratioLabel(b)+')';
}
export function showNumber(v,suffix=''){return v===null||v===undefined?'Unknown':String(v)+suffix;}
export function createGuard(onChange=()=>{}){
  let generation=0,busy=false;
  return {
    invalidate(){generation++;onChange();},
    get busy(){return busy;},
    get generation(){return generation;},
    async run(fn){
      requireValue(!busy,'Another local review is in progress.');
      const ticket=generation;busy=true;onChange();
      try{
        const result=await fn(()=>generation===ticket);
        requireValue(generation===ticket,'Selection changed during validation; reload explicitly.');
        return result;
      }finally{busy=false;onChange();}
    }
  };
}
export function pinnedFile(label,{verify,onLoad,onInvalidate=()=>{},accept='.json,application/json'}){
  const host=box(label),f=fileInput(accept),retained=input('','Independently retained SHA-256',64),
    load=button('Validate and load'),clear=button('Clear selection'),message=status('Select the original local file and independently retained pin.');
  let value=null,loadedPin=null,revision=0,busy=false;
  function refresh(){
    f.disabled=retained.disabled=busy;
    load.disabled=busy||!f.files?.[0]||!/^[a-f0-9]{64}$/.test(retained.value.trim());
    clear.disabled=busy&&!value;
  }
  function invalidate(){
    revision++;value=null;loadedPin=null;onInvalidate();refresh();
  }
  f.onchange=()=>{invalidate();message.textContent='File changed. Validate the selected original.';};
  retained.oninput=()=>{invalidate();message.textContent='Pin changed. Validate before using the file.';};
  load.onclick=async()=>{
    if(load.disabled)return;
    const file=f.files[0],expected=retained.value.trim(),ticket=revision;
    busy=true;refresh();
    try{
      const data=await readJsonFile(file);
      await verify(data,expected);
      if(ticket!==revision||file!==f.files[0]||expected!==retained.value.trim())return;
      value=data;loadedPin=expected;await onLoad(data,expected);
      if(ticket===revision)message.textContent='Validated local document: '+expected;
    }catch(e){
      if(ticket===revision){value=null;loadedPin=null;onInvalidate();message.textContent=opaqueError(e);}
    }finally{busy=false;refresh();}
  };
  clear.onclick=()=>{
    f.value='';retained.value='';invalidate();message.textContent='Selection cleared.';
  };
  host.append(field('Local JSON file',f),field('Retained document pin',retained),load,clear,message);
  refresh();
  return {host,clear:()=>clear.click(),get value(){return value;},get pin(){return loadedPin;}};
}
export function digestField(label,value,onChange){
  const host=box(label),raw=input(value||'','SHA-256',64),file=fileInput(),hash=button('Hash local file'),msg=status('');
  let generation=0;
  raw.oninput=()=>{generation++;onChange(raw.value.trim());msg.textContent='Manually entered digest; retain original artifact independently.';};
  file.onchange=()=>{generation++;raw.value='';onChange('');msg.textContent='File selected; hash to populate digest.';};
  hash.onclick=async()=>{
    const selected=file.files?.[0],ticket=++generation;
    if(!selected){msg.textContent='Choose a file.';return;}
    hash.disabled=true;
    try{
      const digest=await fileDigest(selected);
      if(ticket!==generation||file.files?.[0]!==selected)return;
      raw.value=digest;onChange(digest);msg.textContent='SHA-256 calculated from '+selected.size+' exact bytes. File contents not retained.';
    }catch(e){if(ticket===generation)msg.textContent=opaqueError(e);}
    finally{hash.disabled=false;}
  };
  host.append(field('Digest',raw),field('Optional original file (hashed locally)',file),hash,msg);
  return {host,raw,file,hash,clear(){generation++;raw.value='';file.value='';msg.textContent='';onChange('');}};
}
export function selectCase(plan,initial,callback){
  const rows=plan.units.flatMap(u=>['native','owg'].map(arm=>({key:u.unit_id+'|'+arm,unit:u,arm})));
  const current=rows.some(r=>r.key===initial)?initial:rows[0].key;
  const n=select(rows.map(r=>[r.key,r.unit.unit_id+' / '+r.arm]),current);
  n.onchange=()=>callback(rows.find(r=>r.key===n.value));return {control:n,rows,current:rows.find(r=>r.key===current)};
}
