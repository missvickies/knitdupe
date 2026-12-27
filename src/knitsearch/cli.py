"""Command line: knitsearch serve | synth | eval | search | pool | answers | site"""

import argparse
from pathlib import Path

from PIL import Image

from .embed import EMBEDDERS, load
from .evaluate import evaluate, pool, read
from .search import rank
from .synthetic import generate

OFFLINE = ["random", "color", "edges"]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="knitsearch", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, help):
        p = sub.add_parser(name, help=help)
        p.add_argument("--data", default="data/synthetic")
        return p

    p = command("synth", "make the placeholder dataset")
    p.add_argument("--patterns", type=int, default=600)
    p.add_argument("--queries", type=int, default=120)
    p.add_argument("--seed", type=int, default=0)

    p = command("eval", "score models against labels.csv")
    p.add_argument("--models", nargs="+", choices=EMBEDDERS, default=OFFLINE)
    p.add_argument("--split", choices=["dev", "test"], default="dev")
    p.add_argument("-k", type=int, default=10)
    p.add_argument("--min-grade", type=int, default=3, help="lowest grade counted by recall")

    p = command("search", "find patterns that look like a photo")
    p.add_argument("photo")
    p.add_argument("--model", choices=EMBEDDERS, default="edges")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--sheet", help="also save the photo and results side by side")

    p = command("pool", "write pairs for a person to label")
    p.add_argument("--models", nargs="+", choices=EMBEDDERS, default=OFFLINE)
    p.add_argument("-k", type=int, default=10)
    p.add_argument("--out", default="to_label.csv")

    p = sub.add_parser("serve", help="run the KnitDupe web app")
    p.add_argument("--data", default="sample_data")
    p.add_argument("--model", choices=[m for m in EMBEDDERS if m != "random"], default="edges")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--answers-db", default="answers.db")
    p.add_argument("--keep-photos", metavar="FOLDER",
                   help="store uploaded photos here for training (visitors are told)")

    p = sub.add_parser("answers", help="export the yes/no answers to a CSV file")
    p.add_argument("--answers-db", default="answers.db")
    p.add_argument("--out", default="answers.csv")

    p = sub.add_parser("site", help="build the static site for GitHub Pages")
    p.add_argument("--data", default="sample_data")
    p.add_argument("--out", default="site")

    a = parser.parse_args(argv)
    if a.command == "serve":
        try:
            import uvicorn

            from .web.app import create_app
        except ImportError as e:
            raise SystemExit('The web app needs extra packages: pip install -e ".[web]"') from e
        app = create_app(a.data, a.model, a.answers_db, a.keep_photos)
        print(f"KnitDupe is running at http://{a.host}:{a.port}")
        uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    elif a.command == "answers":
        if not Path(a.answers_db).exists():
            raise SystemExit(f"No answers yet: {a.answers_db} doesn't exist")
        from .web.app import Answers
        table = Answers(a.answers_db).table()
        table.to_csv(a.out, index=False)
        print(f"Wrote {len(table)} answers to {a.out}")
    elif a.command == "site":
        from .web.export import export_site
        print(f"Built a site with {export_site(a.data, a.out)} patterns in {a.out}/")
    elif a.command == "synth":
        generate(a.data, a.patterns, a.queries, a.seed)
        print(f"Wrote {a.patterns} patterns and {a.queries} queries to {a.data}")
    elif a.command == "eval":
        table, ceiling, scored = evaluate(a.data, a.models, a.split, a.k, a.min_grade)
        print(table.to_string(index=False, float_format="%.3f"))
        print(f"\n{a.split} split, {scored} queries with a relevant pattern. "
              f"Best possible recall@{a.k}: {ceiling:.3f}")
    elif a.command == "search":
        patterns, _ = read(a.data)
        paths = [Path(a.data) / i for i in patterns["image"]]
        index, scores = rank(a.model, [Path(a.photo)], paths, a.k)
        for i, score in zip(index[0], scores[0]):
            print(f"{score:.3f}  " + "  ".join(str(v) for v in patterns.iloc[i]))
        if a.sheet:
            tiles = [load(a.photo)] + [load(paths[i]) for i in index[0]]
            sheet = Image.new("RGB", (232 * len(tiles), 224), "white")
            for n, tile in enumerate(tiles):
                sheet.paste(tile, (232 * n, 0))
            sheet.save(a.sheet)
    else:
        pairs = pool(a.data, a.models, a.k)
        pairs.to_csv(a.out, index=False)
        print(f"Wrote {len(pairs)} pairs to {a.out}")


if __name__ == "__main__":
    main()
