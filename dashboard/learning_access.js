/* The one question that lets connected AI apps learn how the person works. Its code never reaches an AI app. */
(() => {
  const $=id=>document.getElementById(id);
  const code=new URLSearchParams(location.hash.slice(1)).get('code')||'';
  history.replaceState(null,'',location.pathname);
  const say=text=>{$('status').textContent=text;$('status').hidden=!text;};
  const send=async(path,body)=>{
    const r=await fetch(path,{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({code,...body})});
    if(!r.ok)throw new Error(r.status===410?'This question has expired. Ask your AI to show it again.':'That did not work. Nothing more was changed. Ask your AI to show the question again.');
    return r.json();
  };
  const fail=error=>{$('ask').hidden=true;say(error instanceof TypeError?'OpenWorkGraph is not running. Open it and try again.':error.message);};
  send('/learning-access/question').then(found=>{
    if(!found.changes.length){say('There is nothing to change. You can close this page.');return;}
    for(const text of found.changes){const li=document.createElement('li');li.textContent=text;$('changes').append(li);}
    if(found.title){document.title=`${found.title} - OpenWorkGraph`;$('title').textContent=found.title;$('intro').textContent=found.intro;
      $('yes').textContent=found.yes;$('small').hidden=true;$('detail').textContent=found.detail;}
    else $('detail').textContent=(found.full_detail?'You chose Full detail, so apps see names and other details as recorded.'
      :'Names, email addresses and similar details are replaced where OpenWorkGraph recognises them.')
      +(found.resets_on_restart?' AI access still turns off whenever OpenWorkGraph restarts, as you chose.':'');
    say(found.app?`Asked by: ${found.app}`:'');$('ask').hidden=false;
  }).catch(fail);
  const answer=allow=>async()=>{
    $('yes').disabled=$('no').disabled=true;
    try{await send('/learning-access/answer',{allow});$('ask').hidden=true;
      $('title').textContent=allow?'Done':'Nothing was changed';
      say(allow?'Go back to your AI and tell it to continue.':'You can close this page. To turn it on later, open OpenWorkGraph and click Turn on AI at the top, or ask your AI to turn it on.');
    }catch(error){fail(error);}
  };
  $('yes').onclick=answer(true);$('no').onclick=answer(false);
})();
