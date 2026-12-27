# KnitDupe

Upload a photo of a sweater you like, get free knitting patterns that look like it.

**[Try it live](https://missvickies.github.io/knitdupe/)**

![Results screen: a blue cabled cardigan photo beside the closest pattern, a cream cabled cardigan](docs/results.jpg)

**Status:** the web app, baseline search and evaluation work on drawn sample
sweaters. No real patterns are included yet, so a real photo won't get a
meaningful match. Next steps are at the bottom.

## Run the web app

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[web,dev]"
knitsearch serve
```

Open http://127.0.0.1:8000. Drop in a photo, or use the sample cardigan.

- Search uses the `edges` baseline. For CLIP, run `pip install -e ".[clip]"`, then
  `knitsearch serve --model clip`.
- Yes and No answers go to `answers.db`. Export them with `knitsearch answers`.
- Uploaded photos are not stored, so an answer about an upload can't be used for
  training. Run with `--keep-photos uploads` to store them. The landing page then
  tells visitors.
- "Why it matched" compares known details (texture, garment, neckline, length). It
  appears for the sample photo only, because nothing reads those details from an
  upload yet.
- There is no login or rate limit. Add a rate limit before putting it online.

## The pattern library

Patterns and photos live on your computer, in `library/`: one SQLite file and one
folder of original photos. Git ignores it, so photos never end up in the repo.

```bash
knitsearch source "Sample sweaters" --evidence "Drawn for this project" --allow photos training instructions
knitsearch import sample_data --source "Sample sweaters"
knitsearch library                     # what's stored, and what each source allows
knitsearch export library-export       # a folder the app can read
knitsearch serve --data library-export
```

- Each source lists what its owner allows: `photos`, `training`, `instructions`.
  With none, only facts and links are saved, and the rest is skipped.
- To withdraw a permission, run `source` again without it. That deletes what it
  covered. `knitsearch forget "Name"` deletes everything from a source.
- `import` reads a folder with the `patterns.csv` described under "Using real data",
  plus an optional `instructions` column. Importing again updates patterns.
- `export --training` includes only sources that allow training.

## The live site

GitHub Pages can't run Python, so the live site runs the `edges` model in the
visitor's browser (`web/static/edges.js`). Photos never leave their device, and
answers aren't saved. A test checks that the browser and Python models agree.

Every push to `main` runs the tests, then rebuilds the site. To build it yourself:

```bash
knitsearch site        # writes site/
python -m http.server -d site
```

## Run the benchmark

```bash
pytest

knitsearch synth                       # make 600 patterns and 120 query photos
knitsearch eval                        # score the baselines on the dev split
knitsearch search data/synthetic/images/q0003.png --sheet results.png
```

Add the first real model, off-the-shelf CLIP (downloads weights on first run):

```bash
pip install -e ".[clip]"
knitsearch eval --models random color edges clip
```

## Baseline results

Synthetic data, dev split, 60 queries. Higher recall and NDCG are better.

| Model | recall@10 | NDCG@10 | Same yarn colour | Same background |
|---|---|---|---|---|
| random | 0.017 | 0.059 | 0.145 | 0.270 |
| color | 0.017 | 0.110 | 0.920 | 1.000 |
| edges | 0.212 | 0.406 | 0.175 | 0.297 |

The last two columns catch shortcuts. Colour matching returns results that look
plausible, with the same yarn and backdrop, yet finds similar *knitting* no more
often than chance on recall. A good model scores high on the first two columns
and stays near `random` on the last two.

These numbers check that the pipeline works. They say nothing about performance
on real photos.

## How similarity is graded

| Grade | Meaning |
|---|---|
| 3 | Same stitch texture, garment type, neckline and length |
| 2 | Same texture, one other difference |
| 1 | Same texture, two other differences |
| 0 | Different texture, or everything else differs |

Recall counts grade 3 only (change with `--min-grade`). NDCG uses every grade.
Yarn colour and background never affect the grade.

Tune on `dev`. Run `--split test` only for results you intend to report.

## Using real data

Put three files and the images in a folder, then pass `--data that/folder`:

- `patterns.csv`: `id, image`, plus what the app shows: `title, designer, source, url, level,
  techniques` (separate techniques with `|`), and `texture, garment, neckline, length`
- `queries.csv`: `id, image, split` where split is `dev` or `test`
- `labels.csv`: `query_id, pattern_id, grade`

`image` is a path relative to the folder. To create the labels, run
`knitsearch pool --data that/folder --models color edges clip -k 5`, fill in the
`grade` column by hand, and save it as `labels.csv`. Pairs nobody labelled count
as grade 0, so pool again and label the new pairs whenever you add a model.

Check the source's terms before storing images or training on them, and link to
patterns rather than copying their instructions.

## Layout

| File | Does |
|---|---|
| `synthetic.py` | Draws the placeholder sweaters and grades them |
| `embed.py` | Image to vector: random, colour, edges, CLIP |
| `search.py` | Cosine nearest-neighbour search |
| `metrics.py` | Recall, NDCG, confidence intervals |
| `evaluate.py` | Benchmark table and the hand-labelling list |
| `library.py` | Stores patterns, photos and permissions |
| `web/app.py` | Web server: uploads, search, saved answers |
| `web/export.py` | Builds the static site for GitHub Pages |
| `web/static/` | The three screens and the animated yarn title |
| `sample_data/` | 40 drawn patterns and 24 query photos for the app |
| `scripts/draw_sample_sweaters.py` | Draws `sample_data/` |

## Next

1. Run the CLIP baseline.
2. Get permission for real pattern data and label about 100 queries.
3. Fine-tune the image encoder in PyTorch so the shortcut columns drop.
4. Re-rank with XGBoost using image score, yarn weight, difficulty and construction.
5. Host the Python app, so the live site can use the trained model and save answers.
