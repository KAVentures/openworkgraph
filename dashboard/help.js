/* Help on every page, and the short introduction on Today. Both can be opened again at any time. */
(() => {
  'use strict';
  const SEEN='owg_welcome_seen_v1',HIDDEN=['owg_setup_checklist_hidden_v1','owg_no_ai_app_hidden_v1'];
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const button=(text,run,cls)=>{const b=el('button',text,cls);b.type='button';b.onclick=run;return b;};
  const read=key=>{try{return localStorage.getItem(key);}catch(_){return null;}};
  const write=(key,value)=>{try{if(value===null)localStorage.removeItem(key);else localStorage.setItem(key,value);}catch(_){}};

  // ---- introduction
  const list=(...items)=>{const ul=el('ul');ul.append(...items.map(text=>el('li',text)));return ul;};
  const STEPS=[
    ['Welcome to OpenWorkGraph',()=>[
      el('p','It records how you work on this computer, so your AI can learn it without you explaining everything.'),
      el('p','Just work as usual. After a few days it can show which jobs you repeat and how you do them.')]],
    ['You decide what is recorded',()=>[
      list('Recorded: apps, window and page titles, time, clicks and how many keys you press.',
        'Not recorded: what you type, passwords, screen pictures or sound. More can be turned on under Privacy.',
        'It stays on this computer unless you choose to share it.'),
      el('p','Pause at the top of the page whenever you like. Under Privacy you can delete the last hour or everything, and list apps that are never recorded.')]],
    ['Your AI',ai=>[el('p',ai==='on'?'Your AI apps can already use your work. You can change that on the AI apps tab.'
      :ai?'This is optional, and off until you say yes.':'You can connect your AI on the AI apps tab.')]],
    ['How to use it',()=>[el('p','Ask your AI, for example:'),
      list('\u201cLearn how I work.\u201d','\u201cWhat was I doing yesterday afternoon?\u201d','\u201cWhich file did I use for this last time?\u201d','\u201cPause recording.\u201d'),
      el('p','Questions? Click Help at the top of the page. You can also open this introduction again there.')]],
  ];
  let step=-1,decided=false,drawn='',state={};
  const inTheWay=()=>step>=0;

  function draw(){
    const box=document.getElementById('owgWelcome'),hero=document.getElementById('todayHero');
    if(!box||!hero)return;
    const lost=!!window.__owgAuthLost;
    box.hidden=!inTheWay()||lost;
    hero.classList.toggle('welcoming',!box.hidden);
    hero.classList.toggle('asking',!box.hidden&&step===2);
    const now=JSON.stringify([step,step===2&&state.ai]);
    if(box.hidden){drawn='';return;}
    if(now===drawn)return;
    drawn=now;
    const [title,body]=STEPS[step],last=step===STEPS.length-1,heading=el('h3',title);
    heading.tabIndex=-1;
    const actions=el('div',undefined,'hero-actions');
    const open=step===2&&state.ai==='ask';
    actions.append(button(last?'Done':open?'Decide later':'Next',()=>last?close():go(step+1),open?'secondary':'green'));
    if(step)actions.append(button('Back',()=>go(step-1),'secondary'));
    if(!last)actions.append(button('Skip introduction',close,'linkish'));
    box.replaceChildren(el('div',`Step ${step+1} of ${STEPS.length}`,'muted'),heading,...body(state.ai),actions);
  }
  function go(next){step=next;draw();document.querySelector('#owgWelcome h3')?.focus();}
  function close(){if(!inTheWay())return;step=-1;write(SEEN,'1');draw();window.refreshTodayHero?.();}
  function start(){
    HIDDEN.forEach(key=>write(key,null));
    window.activateTab?.('overview');window.refreshTodayHero?.();go(0);
    document.getElementById('owgWelcome')?.scrollIntoView({block:'center'});
  }
  window.owgWelcome={start,makeRoom:()=>{if(step!==2)close();},render(found){
    state=found;
    // By itself only once, and only for someone who has not chosen anything yet.
    if(!decided&&found.known){decided=true;if(found.fresh&&!found.demo&&read(SEEN)!=='1'&&!inTheWay())step=0;}
    draw();
  }};

  // ---- help
  let dialog=null;
  async function openHelp(){
    if(!dialog){
      dialog=el('dialog');dialog.id='owgHelp';dialog.setAttribute('aria-labelledby','owgHelpTitle');
      const title=el('h2','Help');title.id='owgHelpTitle';
      const head=el('div',undefined,'checklist-head');head.append(title,button('Close',()=>dialog.close(),'secondary'));
      const search=el('input');search.type='search';search.placeholder='Search, for example: delete';search.setAttribute('aria-label','Search help');
      const status=el('p','Loading…','muted');status.setAttribute('role','status');
      const answers=el('div'),again=el('div',undefined,'hero-actions');
      answers.id='owgHelpAnswers';again.style.marginTop='18px';
      again.append(button('Show the introduction again',()=>{dialog.close();start();},'secondary'));
      dialog.append(head,search,status,answers,again);
      search.oninput=()=>filter(search.value,answers,status);
      dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close();});
      document.body.append(dialog);
    }
    if(!dialog.open)dialog.showModal();
    const answers=dialog.querySelector('#owgHelpAnswers'),status=dialog.querySelector('[role=status]');
    if(answers.childElementCount)return;
    try{
      await window.__owgAuthReady;
      const r=await fetch('/v1/help',{cache:'no-store'});
      if(!r.ok)throw new Error();
      answers.replaceChildren(...(await r.json()).sections.map(part=>{
        const box=el('section');box.append(el('h3',part.section),...part.items.map(item=>{
          const d=el('details');d.append(el('summary',item.q),...item.a.map(text=>el('p',text)));return d;
        }));return box;
      }));
      filter(dialog.querySelector('input').value,answers,status);
    }catch(_){status.textContent='Help could not be loaded. Open OpenWorkGraph again from the app.';}
  }
  function filter(text,answers,status){
    const words=text.toLowerCase().split(/\s+/).filter(Boolean);let shown=0;
    for(const part of answers.children){
      let any=false;
      for(const d of part.querySelectorAll('details')){
        const hit=words.every(word=>d.textContent.toLowerCase().includes(word));
        d.hidden=!hit;d.open=hit&&words.length>0;any=any||hit;shown+=hit?1:0;
      }
      part.hidden=!any;
    }
    status.textContent=!words.length?'':shown?`${shown} ${shown===1?'answer':'answers'}`:'Nothing found. Try another word, or ask your connected AI how OpenWorkGraph works.';
  }
  window.openHelp=openHelp;
  const install=()=>{const b=document.getElementById('owgHelpButton');if(b)b.onclick=openHelp;};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install,{once:true});else install();
})();
