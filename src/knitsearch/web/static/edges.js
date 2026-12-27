// The `edges` model from embed.py, rewritten for the browser.
// Both versions must stay in step: tests/test_site.py compares them.

export const SIZE = 224, CELLS = 14, BINS = 8;

// Bicubic resize that averages when shrinking, the same way Pillow does it.
function weights(from, to) {
  const scale = from / to, stretch = Math.max(scale, 1), reach = 2 * stretch, a = -0.5;
  const cubic = x => {
    x = Math.abs(x);
    if (x < 1) return ((a + 2) * x - (a + 3)) * x * x + 1;
    return x < 2 ? (((x - 5) * x + 8) * x - 4) * a : 0;
  };
  return Array.from({ length: to }, (_, i) => {
    const centre = (i + 0.5) * scale;
    const start = Math.max(0, Math.trunc(centre - reach + 0.5)), end = Math.min(from, Math.trunc(centre + reach + 0.5));
    const w = Array.from({ length: end - start }, (_, j) => cubic((start + j + 0.5 - centre) / stretch));
    const total = w.reduce((s, v) => s + v, 0);
    return { start, w: w.map(v => v / total) };
  });
}

function resize(rgb, width, height, toWidth, toHeight) {
  const clamp = v => Math.max(0, Math.min(255, Math.round(v)));
  let wide = rgb;
  if (toWidth !== width) {
    wide = new Uint8Array(toWidth * height * 3);
    const across = weights(width, toWidth);
    for (let y = 0; y < height; y++) for (let x = 0; x < toWidth; x++) for (let c = 0; c < 3; c++) {
      const { start, w } = across[x];
      let sum = 0;
      for (let j = 0; j < w.length; j++) sum += w[j] * rgb[(y * width + start + j) * 3 + c];
      wide[(y * toWidth + x) * 3 + c] = clamp(sum);
    }
  }
  if (toHeight === height) return wide;
  const out = new Uint8Array(toWidth * toHeight * 3), down = weights(height, toHeight);
  for (let y = 0; y < toHeight; y++) {
    const { start, w } = down[y];
    for (let x = 0; x < toWidth * 3; x++) {
      let sum = 0;
      for (let j = 0; j < w.length; j++) sum += w[j] * wide[(start + j) * toWidth * 3 + x];
      out[y * toWidth * 3 + x] = clamp(sum);
    }
  }
  return out;
}

const roundHalfEven = v => { const r = Math.round(v); return Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r; };

/** Turn RGB bytes (3 per pixel, on white) into a unit-length vector. */
export function edges(rgb, width, height) {
  // Fit inside a white square, keeping the proportions.
  let w = SIZE, h = SIZE;
  if (width > height) h = Math.max(1, roundHalfEven(height / width * SIZE));
  else if (height > width) w = Math.max(1, roundHalfEven(width / height * SIZE));
  const small = resize(rgb, width, height, w, h);
  const left = roundHalfEven((SIZE - w) * 0.5), top = roundHalfEven((SIZE - h) * 0.5);
  const grey = new Float64Array(SIZE * SIZE).fill(255);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 3;
    grey[(y + top) * SIZE + x + left] = (small[i] * 19595 + small[i + 1] * 38470 + small[i + 2] * 7471 + 32768) >> 16;
  }
  // Edge-direction histogram for each cell of a grid.
  const hist = new Float64Array(CELLS * CELLS * BINS);
  const slope = (i, step, at) => at === 0 ? grey[i + step] - grey[i]
    : at === SIZE - 1 ? grey[i] - grey[i - step] : (grey[i + step] - grey[i - step]) / 2;
  for (let y = 0; y < SIZE; y++) for (let x = 0; x < SIZE; x++) {
    const i = y * SIZE + x, gx = slope(i, 1, x), gy = slope(i, SIZE, y);
    const angle = ((Math.atan2(gy, gx) % Math.PI) + Math.PI) % Math.PI;
    const bin = Math.trunc(angle / Math.PI * BINS) % BINS;
    const cell = Math.floor(y * CELLS / SIZE) * CELLS + Math.floor(x * CELLS / SIZE);
    hist[cell * BINS + bin] += Math.hypot(gx, gy);
  }
  const out = new Float32Array(hist.length);
  for (let c = 0; c < hist.length; c += BINS) {
    const cell = hist.subarray(c, c + BINS), size = Math.hypot(...cell) + 50;
    cell.forEach((v, b) => { out[c + b] = v / size; });
  }
  const length = Math.sqrt(out.reduce((s, v) => s + v * v, 0)) || 1;
  return out.map(v => v / length);
}
