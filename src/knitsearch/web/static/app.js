import { connect } from './backend.js';
import { drawTitle, replayTitle } from './title.js';

const $ = id => document.getElementById(id);
const MIN_SEARCH_MS = 2300; // long enough for the yarn to go all the way round once
const VIEWS = ['landing', 'searching', 'results'];

let backend = null;
let photo = '';        // address of the photo being matched
let search = null;     // { search_id, matches }
let current = 0;       // which match is on show
let rejected = new Set();
let run = 0;           // goes up with each search, so a cancelled one can't come back

function show(view) {
  VIEWS.forEach(v => { $(v).hidden = v !== view; });
  window.scrollTo(0, 0);
  $(view).querySelector('h1[tabindex]')?.focus();
}

function goHome() {
  run++;
  $('file').value = '';
  show('landing');
  replayTitle($('title').firstElementChild);
}

const el = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
};

// ---- Searching

async function start(photoUrl, isUpload, request) {
  const mine = ++run;
  if (photo.startsWith('blob:')) URL.revokeObjectURL(photo);
  photo = photoUrl;
  $('problem').textContent = '';
  $('searching-photo').setAttribute('href', photo);
  show('searching');
  history.pushState({ view: 'results' }, '');
  try {
    const [result] = await Promise.all([request(), new Promise(r => setTimeout(r, MIN_SEARCH_MS))]);
    if (mine !== run) return;
    search = result;
    rejected = new Set();
    $('your-photo').src = photo;
    $('note').hidden = !(isUpload && backend.info.placeholder);
    pick(0);
    show('results');
  } catch (error) {
    if (mine !== run) return;
    history.back();
    $('problem').textContent = error.message;
  }
}

function useFile(file) {
  if (file && backend) start(URL.createObjectURL(file), true, () => backend.searchPhoto(file));
}

// ---- Results

function pick(index) {
  current = index;
  const m = search.matches[index];
  $('match-image').src = m.image;
  $('match-image').alt = m.title;
  $('match-title').textContent = m.title.replaceAll('-', '\u2011'); // keep "V-neck" on one line
  const by = [m.designer && `by ${m.designer}`, m.source && `on ${m.source}`].filter(Boolean).join(' ');
  $('match-by').textContent = by;
  $('match-by').hidden = !by;
  $('match-tags').replaceChildren(...[m.level, ...m.techniques].filter(Boolean).map(t => el('li', t)));
  $('why').hidden = !m.details.length;
  $('why-title').textContent = m.details.every(d => d.same) ? 'Why it matched' : 'How it compares';
  $('why-list').replaceChildren(...m.details.map(d => {
    const row = el('li');
    row.append(el('span', d.label), d.same
      ? el('span', `${d.value}, same as yours`, 'same')
      : el('span', `${d.value}, yours is ${d.yours.toLowerCase()}`));
    return row;
  }));
  $('get').hidden = !m.url;
  if (m.url) $('get').href = m.url;
  $('no-link').hidden = !!m.url;
  $('others').replaceChildren(...search.matches.flatMap((x, i) => i === index ? [] : [strip(x, i)]));
  ask('question');
}

function strip(m, i) {
  const item = el('li'), button = el('button'), frame = el('span', '', 'frame'), image = el('img');
  image.src = m.image;
  image.alt = '';
  frame.append(image);
  button.type = 'button';
  button.append(frame, el('strong', m.title), el('small', m.level));
  button.addEventListener('click', () => {
    pick(i);
    $('heading').focus({ preventScroll: true });
    document.querySelector('.question').scrollIntoView();
  });
  item.append(button);
  return item;
}

function ask(state, message) {
  $('heading').textContent = state === 'none' ? 'Nothing closer yet' : 'Was this what you were looking for?';
  $('ask').hidden = state !== 'question';
  $('after').hidden = state === 'question';
  $('restart').hidden = state !== 'none';
  $('after-text').textContent = message || '';
}

const save = liked => backend.saveAnswer({
  search_id: search.search_id, pattern_id: search.matches[current].id, liked,
});

$('yes').addEventListener('click', async () => {
  if (!backend.savesAnswers) return ask('thanks', 'Glad it’s a good match.');
  ask('thanks', 'Saving your answer…');
  try {
    await save(true);
    ask('thanks', 'Thanks. That helps us find better matches.');
  } catch {
    ask('thanks', 'Glad it fits. We couldn’t save your answer this time.');
  }
});

$('no').addEventListener('click', () => {
  save(false).catch(() => {}); // losing one "no" shouldn't interrupt browsing
  rejected.add(current);
  const next = search.matches.findIndex((_, i) => !rejected.has(i));
  if (next >= 0) pick(next);
  else ask('none', 'That was our last close match. Try another photo, or');
});

$('restart').addEventListener('click', () => { rejected = new Set(); pick(0); });

// ---- Landing

$('title').addEventListener('click', () => replayTitle($('title').firstElementChild));
$('file').addEventListener('change', () => useFile($('file').files[0]));
$('try-sample').addEventListener('click', () =>
  start(backend.info.sample.image, false, () => backend.searchSample(backend.info.sample.id)));

// Accept a drop anywhere on the landing page, and never let the browser open the file.
addEventListener('dragover', e => { e.preventDefault(); $('drop').classList.add('over'); });
addEventListener('dragleave', e => { if (!e.relatedTarget) $('drop').classList.remove('over'); });
addEventListener('drop', e => {
  e.preventDefault();
  $('drop').classList.remove('over');
  if (!$('landing').hidden) useFile(e.dataTransfer.files[0]);
});

document.querySelectorAll('.home').forEach(a => a.addEventListener('click', e => { e.preventDefault(); history.back(); }));
addEventListener('popstate', () => { if (history.state?.view !== 'results') goHome(); else if (search) { pick(0); show('results'); } });

history.replaceState(null, '');
drawTitle($('title').firstElementChild);
try {
  backend = await connect();
  const { sample, keeps_photos } = backend.info;
  if (sample) {
    $('sample-image').src = sample.image;
    $('try-sample').hidden = false;
  }
  $('privacy').textContent = keeps_photos ? 'We keep uploaded photos to improve our matches.'
    : backend.savesAnswers ? '' : 'Your photo stays on your device.';
} catch {
  $('problem').textContent = 'KnitDupe couldn’t load. Refresh the page to try again.';
}
