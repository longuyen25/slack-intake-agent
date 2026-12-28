import argparse
from datetime import datetime, timezone


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python3 -m intake")
    sub = p.add_subparsers(dest="command", required=True)
    for name, text in [("demo", "play the sample conversations"), ("eval", "score a reader on the labelled requests"),
                       ("chat", "talk to the agent in this terminal"), ("slack", "run the Slack bot")]:
        c = sub.add_parser(name, help=text)
        c.add_argument("--provider", choices=["offline", "claude"])
        if name == "eval":
            c.add_argument("--heldout", action="store_true", help="use the 12 unseen requests")
        if name in ("chat", "slack"):
            c.add_argument("--db", default="intake.db")
    c = sub.add_parser("board", help="open the web board")
    c.add_argument("--db", default="intake.db")
    c.add_argument("--demo", action="store_true", help="use generated sample tickets")
    c.add_argument("--port", type=int, default=8420)
    c = sub.add_parser("ticket", help="record work on a ticket")
    c.add_argument("id")
    c.add_argument("action", choices=["start", "close", "reopen", "assign", "move-date", "comment"])
    c.add_argument("value", nargs="?", help="team key, new date (YYYY-MM-DD) or comment text")
    c.add_argument("--by", required=True, help="your name")
    c.add_argument("--db", default="intake.db")
    a = p.parse_args(argv)

    if a.command == "demo":
        from .replay import run
        run(a.provider)
    elif a.command == "eval":
        from .evaluate import HELDOUT, REQUESTS, run
        run(a.provider, HELDOUT if a.heldout else REQUESTS)
    elif a.command == "board":
        from .board import serve
        serve(a.db, a.port, demo=a.demo)
    elif a.command == "ticket":
        ticket_command(p, a)
    else:
        from .engine import Engine
        from .providers import make_provider
        from .store import Store
        engine = Engine(Store(a.db), make_provider(a.provider))
        if a.command == "slack":
            from .slack_app import run
            run(engine)
        else:
            chat(engine)


def chat(engine) -> None:
    from uuid import uuid4

    from .engine import Message
    conversation = uuid4().hex
    print("What do you need? (Ctrl-D to leave)")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        print(engine.handle(Message(conversation, uuid4().hex, "you", text)).text)


def ticket_command(parser, a) -> None:
    from .store import Store
    from .tickets import act
    kind, field = {"start": ("started", None), "close": ("closed", None), "reopen": ("reopened", None),
                   "assign": ("assigned", "team"), "move-date": ("date_moved", "to"),
                   "comment": ("commented", "text")}[a.action]
    if field and not a.value:
        parser.error(f"'{a.action}' needs a value")
    try:
        t = act(Store(a.db), a.id, kind, a.by, datetime.now(timezone.utc), **({field: a.value} if field else {}))
    except ValueError as error:
        parser.error(str(error))
    print(f"{t.id}: {t.status}, {t.team}, due {t.current_date}")


if __name__ == "__main__":
    main()
