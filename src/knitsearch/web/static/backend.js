// Where searches run. With the Python server they go to its API. On the hosted
// site there is no server, so they run here, in the visitor's browser.

import { edges } from './edges.js';

const MAX_BYTES = 12 * 1024 * 1024, MAX_PIXELS = 50_000_000;
const UNREADABLE = 'We couldn’t open that file. Use a JPG, PNG or WebP photo.';

async function post(url, body) {
  let response;
  try {
    response = await fetch(url, { method: 'POST', ...body });
  } catch {
    throw new Error('We couldn’t reach the server. Check that it’s running, then try again.');
  }
  if (response.ok) return response.status === 204 ? null : response.json();
  const detail = (await response.json().catch(() => ({}))).detail;
  throw new Error(typeof detail === 'string' ? detail : 'Something went wrong. Please try again.');
}

const server = async () => ({
  info: await fetch('api/info').then(r => r.json()),
  savesAnswers: true,
  searchPhoto(file) {
    const body = new FormData();
    body.append('photo', file);
    return post('api/search', { body });
  },
  searchSample: id => post(`api/search/sample/${id}`),
  saveAnswer: answer => post('api/answers', {
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(answer),
  }),
});

async function pixels(blob) {
  if (blob.size > MAX_BYTES) throw new Error('That photo is over 12 MB. Try a smaller one.');
  let picture;
  try {
    picture = await createImageBitmap(blob);
  } catch {
    throw new Error(UNREADABLE);
  }
  const { width, height } = picture;
  if (width * height > MAX_PIXELS) throw new Error('That photo has too many pixels. Try a smaller one.');
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const paint = canvas.getContext('2d', { willReadFrequently: true });
  paint.fillStyle = '#FFFFFF';
  paint.fillRect(0, 0, width, height);
  paint.drawImage(picture, 0, 0);
  const rgba = paint.getImageData(0, 0, width, height).data, rgb = new Uint8Array(width * height * 3);
  for (let i = 0, j = 0; i < rgba.length; i += 4) { rgb[j++] = rgba[i]; rgb[j++] = rgba[i + 1]; rgb[j++] = rgba[i + 2]; }
  return [rgb, width, height];
}

async function browser() {
  const [catalog, raw] = await Promise.all([
    fetch('catalog.json').then(r => r.json()), fetch('vectors.bin').then(r => r.arrayBuffer())]);
  const vectors = new Float32Array(raw), size = vectors.length / catalog.patterns.length;

  async function search(blob, query) {
    await new Promise(r => setTimeout(r, 50)); // let the searching screen appear first
    const v = edges(...await pixels(blob));
    const matches = catalog.patterns
      .map((pattern, i) => ({ pattern, score: v.reduce((s, x, j) => s + x * vectors[i * size + j], 0) }))
      .sort((a, b) => b.score - a.score).slice(0, catalog.k)
      .map(({ pattern }) => ({ ...pattern.card, details: query ? compare(pattern.details, query) : [] }));
    return { search_id: '', matches };
  }
  const compare = (theirs, yours) => catalog.labels.flatMap(([key, label]) => theirs[key] && yours[key]
    ? [{ label, value: theirs[key], yours: yours[key], same: theirs[key] === yours[key] }] : []);

  return {
    info: catalog.info,
    savesAnswers: false,
    searchPhoto: file => search(file),
    searchSample: async () => search(await fetch(catalog.info.sample.image).then(r => r.blob()), catalog.info.sample.details),
    saveAnswer: async () => {},
  };
}

export const connect = () =>
  document.querySelector('meta[name="knitdupe-site"]') ? browser() : server();
