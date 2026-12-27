// The KnitDupe title: cursive strokes drawn as one twisted strand of yarn.
// Each stroke is a list of [x, y] points, with y pointing up.
const STROKES = [
[[6,160],[16,186],[32,192],[40,172],[37,110],[33,50],[30,-2]],
[[132,186],[120,194],[100,172],[74,134],[46,104],[33,98],[30,110],[44,116],[66,92],[84,48],[102,12],[122,0],[142,12],[158,52],[170,92],[178,92],[178,50],[177,4],[184,44],[200,82],[222,97],[238,82],[238,40],[242,10],[258,0],[276,14],[290,56],[299,95],[299,50],[302,14],[318,0],[336,14],[352,62],[364,130],[368,170],[366,110],[362,44],[370,8],[390,0],[412,16],[420,30]],
[[330,112],[352,107],[380,110],[406,118]],
[[478,178],[480,130],[476,60],[470,14],[456,0],[442,8],[448,20],[472,14],[510,0],[556,14],[590,64],[592,124],[560,172],[504,194],[452,186],[424,160],[430,140]],
[[618,58],[630,94],[634,60],[634,20],[650,0],[674,8],[690,46],[697,95],[697,50],[700,14],[714,0],[732,14],[746,56],[755,96],[757,40],[754,-40],[750,-92],[756,-60],[762,20],[776,76],[802,97],[828,80],[834,44],[816,8],[788,2],[772,14],[784,24],[812,12],[842,10],[868,34],[888,66],[886,92],[866,97],[850,74],[850,34],[866,6],[894,-2],[924,14],[950,46]]
];
// Smooth curve through the points, then evenly spaced samples along it.
function trace(P, step) {
  const e = (a, b) => [2 * a[0] - b[0], 2 * a[1] - b[1]], n = P.length;
  const Q = [e(P[0], P[1]), ...P, e(P[n - 1], P[n - 2])], dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const raw = [];
  for (let i = 1; i < Q.length - 2; i++) {
    const [a, b, c, d] = [Q[i - 1], Q[i], Q[i + 1], Q[i + 2]], k = (p, q) => Math.max(Math.sqrt(dist(p, q)), 0.001);
    const t1 = k(a, b), t2 = t1 + k(b, c), t3 = t2 + k(c, d);
    for (let j = 0; j < 16; j++) {
      const t = t1 + (t2 - t1) * j / 16, L = (p, q, u, v) => [0, 1].map(m => ((v - t) * p[m] + (t - u) * q[m]) / (v - u));
      const A = L(a, b, 0, t1), B = L(b, c, t1, t2), C = L(c, d, t2, t3);
      raw.push(L(L(A, B, 0, t2), L(B, C, t1, t3), t1, t2));
    }
  }
  raw.push(P[n - 1]);
  let out = [raw[0]], left = step;
  for (let i = 1; i < raw.length; i++) {
    let p = raw[i - 1]; const q = raw[i]; let d = dist(p, q);
    while (d >= left) { p = [p[0] + (q[0] - p[0]) * left / d, p[1] + (q[1] - p[1]) * left / d]; out.push(p); d = dist(p, q); left = step; }
    left -= d;
  }
  for (let r = 0; r < 4; r++) out = out.map((p, i) => i && i < out.length - 1 ? [0, 1].map(m => (out[i - 1][m] + 2 * p[m] + out[i + 1][m]) / 4) : p);
  return out.map(([x, y]) => [x, -y]);
}
const f = v => v.toFixed(1);
function build() {
  const parts = []; let len = 0;
  for (const S of STROKES) {
    const p = trace(S, 2), N = p.length;
    const at = (i, o) => { const k = Math.max(1, Math.min(N - 2, i)), dx = p[k + 1][0] - p[k - 1][0], dy = p[k + 1][1] - p[k - 1][1], h = Math.hypot(dx, dy) || 1, b = p[Math.max(0, Math.min(N - 1, i))]; return f(b[0] - dy / h * o) + ' ' + f(b[1] + dx / h * o); };
    const pt = q => f(q[0]) + ' ' + f(q[1]), cap = (q, i) => parts.push({ d: 'M' + pt(q) + 'l0.1 0', sh: 'M' + pt(q) + 'l0.1 0', light: 'M' + pt(q), dark: 'M' + pt(q), at: len + i, cap: 'round' });
    cap(p[0], 0);
    for (let i = 0; i < N - 1; i += 8) {
      if (i + 8 >= N - 1) cap(p[N - 1], i);
      const end = Math.min(N - 1, i + 9); let light = '', dark = '';
      for (let j = i; j < Math.min(N - 2, i + 8); j += 4) {
        light += 'M' + at(j, -5.2) + 'Q' + at(j + 1, 0) + ' ' + at(j + 4, 4.6);
        dark += 'M' + at(j + 2, -7) + 'Q' + at(j + 3, 0) + ' ' + at(j + 6, 7);
      }
      parts.push({ d: 'M' + p.slice(i, end + 1).map(pt).join('L'), light, dark, at: len + i, cap: 'butt', sh: 'M' + p.slice(i, Math.min(N - 1, i + 8) + 1).map(pt).join('L') });
    }
    len += N + 14;
  }
  return parts.map(s => ({ ...s, delay: (0.3 + 3.4 * s.at / len).toFixed(3) + 's' }));
}

const path = (d, attrs) => `<path d="${d}" ${attrs}></path>`;

export function drawTitle(svg) {
  const strand = build().map(s => `<g style="animation-delay: ${s.delay}">`
    + path(s.sh, `stroke="#1E2A33" stroke-opacity="0.16" stroke-width="17" stroke-linecap="${s.cap}" transform="translate(2 6)"`)
    + path(s.d, `stroke="#8E1F14" stroke-width="18.5" stroke-linecap="${s.cap}"`)
    + path(s.d, `stroke="#DA3E2B" stroke-width="16" stroke-linecap="${s.cap}"`)
    + path(s.light, 'stroke="#F4806C" stroke-width="2.6"')
    + path(s.dark, 'stroke="#9E2517" stroke-width="1.7"') + '</g>').join('');
  const dot = `<g style="animation-delay: 3.8s"><g transform="translate(302 -140)">
    <circle r="15" fill="#DA3E2B" stroke="#8E1F14" stroke-width="1.5"></circle>
    ${path('M-13 -4C-6 -12 6 -13 12 -7M-14 3C-6 -6 8 -8 14 -1M-11 9C-4 0 8 -2 13 6M-6 13C-8 4 -6 -6 0 -14M2 14C-2 6 0 -4 7 -12', 'stroke="#F4806C" stroke-width="1.8" stroke-linecap="round"')}
  </g></g>`;
  svg.innerHTML = strand + dot;
}

export function replayTitle(svg) {
  svg.classList.remove('draw');
  svg.getBoundingClientRect(); // restart the animation
  svg.classList.add('draw');
}
