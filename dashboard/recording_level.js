// "How much should OpenWorkGraph record?" in Privacy: one choice of three, and two extras that are never part of a choice.
(function () {
  'use strict';
  const LEVELS = [
    ['standard', 'Standard', 'Apps, windows, web pages, files, clicks and time. No text and no pictures.', 'Hardly any space'],
    ['detailed', 'Detailed', 'Also the text in web pages and in desktop apps you choose.', 'A little space'],
    ['everything', 'Everything', 'Also the text in every app, pictures of your screens, the text in them, and text you copy.', 'Up to the space you allow'],
  ];
  const SOURCES = [['both', 'Microphone and computer sound'], ['microphone', 'Microphone only'], ['computer', 'Computer sound only']];
  const SPACE = [5, 10, 25, 50, 100, 250];
  const $ = selector => document.querySelector(selector);
  const toast = message => window.toast?.(message);
  const send = (method, body) => ({method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  let state = null, sound = null, speech = null, timer = 0, working = null;

  async function api(path, options) {
    await window.__owgAuthReady;
    const response = await fetch(path, {cache: 'no-store', ...(options || {})});
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
    return body;
  }

  function element(tag, props = {}, ...children) {
    const made = Object.assign(document.createElement(tag), props);
    made.append(...children);
    return made;
  }

  function build(card) {
    card.innerHTML = `
      <style>
        .lv-levels{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:12px 0}
        .lv-levels button{text-align:left;display:block;height:100%;padding:13px 14px;border:1px solid #dfe3da;border-radius:12px;background:#fff;color:inherit;font-weight:400;white-space:normal}
        .lv-levels button[aria-checked=true]{border-color:#1f6b45;box-shadow:inset 0 0 0 1px #1f6b45;background:#f3f8f5}
        .lv-levels button[data-above]{opacity:.5;cursor:not-allowed;background:#f4f5f1}
        #lvOrganization{margin:10px 0}
        .lv-levels strong{display:block;font-size:15px;margin-bottom:4px}.lv-levels span{display:block;line-height:1.45}
        #lvAsk{border:0;border-radius:14px;padding:22px;max-width:min(520px,calc(100vw - 32px));box-shadow:0 12px 40px rgba(20,32,24,.28)}
        #lvAsk h2{margin-top:0}#lvAsk li{margin:6px 0}#lvAsk label{display:block;margin:12px 0}
      </style>
      <h2 id="lvTitle">How much should OpenWorkGraph record?</h2>
      <div class="muted">You can change this or pause at any time. It is kept on this computer, and what you put under Never record is left out.</div>
      <div class="note" id="lvOrganization" hidden></div>
      <div class="lv-levels" role="radiogroup" aria-labelledby="lvTitle"></div>
      <div class="muted" id="lvNow" role="status" aria-live="polite"></div>
      <div class="pv-row" id="lvSpaceRow" hidden><div><h3>Space for pictures</h3><div class="muted" id="lvSpaceText"></div></div>
        <div class="pv-control"><select id="lvSpace" aria-label="Space for pictures"></select></div></div>
      <div class="pv-row"><div><h3 id="lvScreenName">Keep recording my screens</h3><div class="muted" id="lvScreenText"></div></div>
        <div class="pv-control"><button type="button" class="sw" role="switch" id="lvScreen" aria-checked="false" aria-labelledby="lvScreenName" disabled></button></div></div>
      <div class="pv-row"><div><h3 id="lvSoundName">Keep listening</h3><div class="muted">Writes down what is said near this computer or played on it, all the time. Speech becomes text on this computer, and the sound itself is never saved.</div><div class="muted" id="lvSoundText" role="status" aria-live="polite"></div></div>
        <div class="pv-control"><select id="lvSource" aria-label="What to listen to" hidden></select><button type="button" class="sw" role="switch" id="lvSound" aria-checked="false" aria-labelledby="lvSoundName" disabled></button></div></div>
      <div class="pv-row pv-sub" id="lvSpeechRow" hidden><div><h3>Speech model</h3><div class="muted" id="lvSpeechText" role="status" aria-live="polite"></div></div>
        <div class="pv-control"><select id="lvModel" aria-label="Speech model for listening"></select><button type="button" id="lvDownload">Download</button></div></div>
      <dialog id="lvAsk" aria-labelledby="lvAskTitle"></dialog>`;
    const group = card.querySelector('.lv-levels');
    group.append(...LEVELS.map(([name, label, text, space]) => {
      const button = element('button', {type: 'button', disabled: true}, element('strong', {textContent: label}),
        element('span', {textContent: text}), element('span', {className: 'muted', textContent: space}));
      button.setAttribute('role', 'radio'); button.dataset.level = name;
      button.onclick = () => pick(name);
      return button;
    }));
    group.onkeydown = event => {
      const step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[event.key];
      if (!step) return;
      const all = [...group.children].filter(button => !button.disabled), at = all.indexOf(document.activeElement);
      event.preventDefault();
      all[(at + step + all.length) % all.length].focus();  // moving only shows a choice: Enter or Space makes it
    };
    $('#lvSource').append(...SOURCES.map(([value, label]) => new Option(label, value)));
    $('#lvSpace').onchange = event => { const body = send('PUT', {max_gb: Number(event.target.value)}); change(() => api('/v1/screen-capture', body)); };
    $('#lvSource').onchange = event => { const body = send('POST', {sound: {listen_to: event.target.value}}); change(() => api('/v1/captured-content/policy', body)); };
    $('#lvScreen').onclick = toggleScreen;
    $('#lvSound').onclick = toggleSound;
    $('#lvModel').onchange = renderSpeech;
    $('#lvDownload').onclick = async () => {
      $('#lvDownload').disabled = true;
      try { speech = await api('/v1/captured-content/meeting/model', send('POST', {name: $('#lvModel').value})); }
      catch (error) { toast(error.message); }
      refreshSpeech();
    };
  }

  // One clear question before anything more is recorded, or anything is deleted. Resolves to null for no.
  function ask({title, intro, points, warning, option, yes}) {
    const box = $('#lvAsk'), tick = element('input', {type: 'checkbox'});
    return new Promise(resolve => {
      let answer = null;
      const no = element('button', {type: 'button', className: 'secondary', textContent: 'Cancel', onclick: () => box.close()});
      const go = element('button', {type: 'button', textContent: yes, onclick: () => { answer = {option: tick.checked}; box.close(); }});
      box.replaceChildren(element('h2', {id: 'lvAskTitle', textContent: title}), element('div', {textContent: intro}),
        element('ul', {}, ...points.map(text => element('li', {textContent: text}))),
        ...(warning ? [element('p', {textContent: warning})] : []),
        ...(option ? [element('label', {}, tick, ' ' + option)] : []),
        element('div', {style: 'display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap'}, no, go));
      box.onclose = () => resolve(answer);
      box.showModal();
      no.focus();
    });
  }

  async function change(work) {
    while (working) await working;  // a second change waits for the first: it is never dropped
    let done;
    working = new Promise(resolve => { done = resolve; });
    try { await work(); toast('Saved.'); } catch (error) { toast(error.message || 'Could not change this setting.'); }
    working = null;
    done();
    if (window.refreshPrivacyTab) await window.refreshPrivacyTab();
  }

  async function pick(level) {
    if (!state || working || level === state.level) return;
    const more = level !== 'standard', label = LEVELS.find(item => item[0] === level)[1], gone = state.deletes[level];
    const points = more ? [...state.saves[level]] : ['Apps, windows, web pages, files, clicks and time are recorded as before.'];
    if (gone.length) points.push(`Deleted now: ${gone.join(', ')}.`);
    if (state.parts.screens && level !== 'everything') points.push('Pictures you already have stay until they get too old or you delete them.');
    if (level === 'everything' && !state.pictures.ocr_available) points.push('Text in pictures cannot be read on this computer yet: that needs Tesseract.');
    const answer = await ask({
      title: more ? `Turn on ${label}?` : 'Go back to Standard?', intro: more ? 'This is saved from now on:' : 'From now on:', points,
      warning: more ? `${state.warning} Text is deleted after ${state.text_hours} hours, unless you choose another time.` : '',
      option: more ? 'Let the AI apps I connected read this text too' : '', yes: more ? `Turn on ${label}` : 'Go back to Standard',
    });
    if (!answer) return;
    await change(() => api('/v1/recording-level', send('PUT', {level, acknowledged: true, ...(more ? {ai_may_read: answer.option} : {})})));
    if (level === 'detailed' && state?.level === 'detailed' && !state.apps_chosen) showApps();
  }

  function showApps() {
    const box = $('#pvWindowApps');
    box?.scrollIntoView({block: 'center'});
    box?.querySelector('input')?.focus();
  }

  async function toggleScreen() {
    if (state.always_screen) return change(() => api('/v1/recording-level', send('PUT', {always_screen: false})));
    const answer = await ask({title: 'Keep recording your screens?', intro: 'From now on:', points: [
      'Your screens are checked about every two seconds, also when you only watch. This pauses after five minutes without touching the computer.',
      'A picture is saved whenever something on them changed.', 'This uses more battery and space. The oldest pictures are deleted when the space you allow is full.',
    ], warning: 'Meetings and videos show other people. I am allowed to record this.', yes: 'Keep recording'});
    if (answer) await change(() => api('/v1/recording-level', send('PUT', {always_screen: true, acknowledged: true})));
  }

  async function toggleSound() {
    const saved = Number(sound?.counts?.sound || 0);
    const answer = state.always_sound
      ? await ask({title: 'Stop listening?', intro: 'From now on:', points: ['Nothing is listened to.',
        ...(saved ? ['Deleted now: everything written down from it so far.'] : [])], yes: 'Stop listening'})
      : await ask({title: 'Keep listening?', intro: 'From now on:', points: [
        'OpenWorkGraph listens all the time, until you turn it off or pause recording.',
        'It stops by itself while the screen is locked, or an app you never record is in front or uses the microphone.',
        'Text is deleted after 24 hours, unless you choose another time.'],
      warning: state.sound_warning, option: 'Let the AI apps I connected read this text too', yes: 'Keep listening'});
    if (!answer) return;
    await change(() => api('/v1/captured-content/policy', send('POST', {sound: state.always_sound ? {enabled: false}
      : {enabled: true, acknowledged: true, ai_read_enabled: answer.option}})));
  }

  const blocked = part => !!state?.organization.blocked.includes(part);
  const above = level => LEVELS.findIndex(([name]) => name === level) > LEVELS.findIndex(([name]) => name === state.organization.max_level);

  // Says what an organization turned off, so that nobody has to guess why a choice is missing.
  function renderOrganization() {
    const {limited, max_level: most, max_days: days} = state.organization, off = [];
    if (blocked('screens') && most === 'everything') off.push('pictures of your screens');
    if (blocked('sound')) off.push('listening and meeting transcripts');
    $('#lvOrganization').hidden = !limited;
    $('#lvOrganization').textContent = ['Your organization limits what this computer records.',
      most === 'everything' ? '' : `The most you can choose is ${LEVELS.find(([name]) => name === most)[1]}.`,
      off.length ? `Turned off: ${off.join(', and ')}.` : '',
      days ? `Text and pictures are kept for at most ${days} ${days === 1 ? 'day' : 'days'}.` : '',
      'It can never turn recording on or see more this way.'].filter(Boolean).join(' ');
  }

  function render() {
    const known = !!state, picked = known && LEVELS.some(([name]) => name === state.level) ? state.level : null;
    document.querySelectorAll('#pvLevel [data-level]').forEach((button, at) => {
      button.disabled = !known || above(button.dataset.level);
      button.toggleAttribute('data-above', known && above(button.dataset.level));
      button.setAttribute('aria-checked', button.dataset.level === picked ? 'true' : 'false');
      button.tabIndex = button.dataset.level === picked || (!picked && !at) ? 0 : -1;
    });
    $('#lvScreen').disabled = $('#lvSound').disabled = !known;
    if (!known) return;
    renderOrganization();
    const now = $('#lvNow');
    now.replaceChildren(picked ? '' : 'Your own mix: you changed single parts further down. Choosing a level replaces it.');
    if (state.parts.window_text && !state.parts.every_app) {
      now.append(` ${state.apps_chosen ? `Text is read in ${state.apps_chosen} desktop ${state.apps_chosen === 1 ? 'app' : 'apps'}.` : 'No desktop app is chosen yet, so only web pages are read.'} `,
        element('button', {type: 'button', className: 'linkish', textContent: 'Choose apps', onclick: showApps}));
    }
    const screens = state.parts.screens, gb = state.pictures.max_gb, used = state.pictures.used_bytes / 1e9, space = $('#lvSpace');
    $('#lvSpaceRow').hidden = !screens && !state.pictures.used_bytes;
    $('#lvSpaceText').textContent = `${used < 0.05 ? 'Hardly any' : used.toFixed(1) + ' GB'} used of ${gb} GB. The oldest pictures are deleted when it is full.`;
    space.replaceChildren(...[...new Set([...SPACE, gb])].sort((a, b) => a - b).map(size => new Option(`${size} GB`, size)));
    space.value = String(gb);
    $('#lvScreen').disabled = !screens;
    $('#lvSound').disabled = blocked('sound');
    $('#lvScreen').setAttribute('aria-checked', state.always_screen ? 'true' : 'false');
    $('#lvScreenText').textContent = screens ? 'A picture whenever something on your screens changes, also when you only watch. Uses more battery and space. Pauses after five minutes without touching the computer.'
      : 'A picture whenever something on your screens changes, also when you only watch. ' + (blocked('screens') ? 'Your organization has turned this off.' : 'Choose Everything first.');
    $('#lvSound').setAttribute('aria-checked', state.always_sound ? 'true' : 'false');
    $('#lvSource').hidden = !state.always_sound;
    $('#lvSource').value = state.listen_to;
    $('#lvSoundText').textContent = state.always_sound ? [`On. ${Number(sound?.counts?.sound || 0)} pieces of text saved.`, sound?.sound_status?.detail].filter(Boolean).join(' ')
      : blocked('sound') ? 'Your organization has turned this off.' : '';
  }

  async function refreshSpeech() {
    clearTimeout(timer);
    const row = $('#lvSpeechRow');
    if (!state?.always_sound) { row.hidden = true; return; }
    try { speech = await api('/v1/captured-content/meeting'); } catch (error) { $('#lvSpeechText').textContent = error.message; return; }
    renderSpeech();
    if (row.offsetParent && speech.download?.running) timer = setTimeout(refreshSpeech, 2000);
  }

  function renderSpeech() {
    const {models, download, missing} = speech, pick = $('#lvModel'), before = pick.value;
    $('#lvSpeechRow').hidden = models.some(model => model.installed);
    pick.replaceChildren(...models.map(model => new Option(`${model.label} (${model.megabytes} MB)`, model.name)));
    pick.value = before || models[0].name;
    const model = models.find(item => item.name === pick.value);
    pick.disabled = $('#lvDownload').disabled = !!missing || !!download?.running;
    $('#lvSpeechText').textContent = missing || (download?.running ? `Downloading: ${Math.round(download.done / 1e6)} of ${model.megabytes} MB. You can leave this page.` : '')
      || download?.error || `Needed once, ${model.megabytes} MB from ${model.source}. Listening starts by itself after that, and works without internet.`;
  }

  // Called by the Privacy tab each time it loads.
  async function refresh(captured) {
    const card = $('#pvLevel');
    if (!card) return;
    if (!card.firstElementChild) build(card);
    sound = captured || sound;
    try { state = await api('/v1/recording-level'); } catch (error) { state = null; $('#lvNow').textContent = error.message; }
    render();
    if (state) refreshSpeech();
  }

  window.OWGRecordingLevel = {refresh};
})();
