"""Command line entry point.

``tollgate serve`` is the only thing most operators need. The rest exists so that a flag
can be flipped from a shell script or a CI step without an HTTP client, and so the
bucketing math can be sanity-checked from the terminal.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bucketing import compute_bucket
from .config import Config
from .evaluator import evaluate
from .seed import seed_demo
from .store import Store


def _store() -> Store:
    config = Config.from_env()
    from .db import Database

    database = Database(config.database_path)
    return Store(database)


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    config = Config.from_env()
    if args.data_dir:
        config.data_dir = Path(args.data_dir)
        config.database_path = config.data_dir / config.database_path.name
    app = "tollgate.main:app"
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )
    return 0


def _cmd_seed(args: argparse.Namespace) -> int:
    store = _store()
    count = seed_demo(store, actor=args.actor)
    print(f"seeded {count} demo flags" if count else "already populated, nothing to do")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    store = _store()
    flag = store.get(args.flag)
    context = json.loads(args.context or "{}")
    environment = args.environment
    result = evaluate(flag, environment, context, flag_key=args.flag)
    print(json.dumps(result.to_dict(), indent=2))
    return 0


def _cmd_flags(args: argparse.Namespace) -> int:
    store = _store()
    for flag in store.list_flags(include_archived=args.all):
        print(f"{flag.key:24} {len(flag.variations)}v  {flag.name}")
    return 0


def _cmd_keys(args: argparse.Namespace) -> int:
    store = _store()
    if args.action == "create":
        from .config import Config
        from .security import digest_key, generate_key

        config = Config.from_env()
        plaintext = generate_key(args.scope)
        record = store.create_key(
            args.name, args.scope, digest_key(plaintext, config.pepper)
        )
        print(json.dumps({**record, "key": plaintext}, indent=2))
        return 0
    if args.action == "list":
        for item in store.list_keys():
            print(f"{item['id']:12} {item['scope']:6} {item['name']}")
        return 0
    if args.action == "revoke":
        if store.revoke_key(args.key_id):
            print("revoked")
            return 0
        print("not found", file=sys.stderr)
        return 1
    return 2


def _cmd_bucket(args: argparse.Namespace) -> int:
    print(compute_bucket(args.flag, args.salt, args.target))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tollgate")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--data-dir", dest="data_dir")
    serve.set_defaults(func=_cmd_serve)

    seed = sub.add_parser("seed")
    seed.add_argument("--actor", default="cli")
    seed.set_defaults(func=_cmd_seed)

    ev = sub.add_parser("eval")
    ev.add_argument("--flag", required=True)
    ev.add_argument("--environment", default="production")
    ev.add_argument("--context", default="{}")
    ev.set_defaults(func=_cmd_eval)

    fl = sub.add_parser("flags")
    fl.add_argument("--all", action="store_true")
    fl.set_defaults(func=_cmd_flags)

    keys = sub.add_parser("keys")
    keys.add_argument("action", choices=["create", "list", "revoke"])
    keys.add_argument("--name", default="tollgate")
    keys.add_argument("--scope", default="sdk", choices=["admin", "sdk"])
    keys.add_argument("key_id", nargs="?")
    keys.set_defaults(func=_cmd_keys)

    bucket = sub.add_parser("bucket")
    bucket.add_argument("--flag", required=True)
    bucket.add_argument("--salt", default="production")
    bucket.add_argument("--target", required=True)
    bucket.set_defaults(func=_cmd_bucket)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
