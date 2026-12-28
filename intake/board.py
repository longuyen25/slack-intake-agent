"""Read-only web board on the Python standard library. All text is escaped before it reaches the page."""
import tempfile
from datetime import date, datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from . import reports
from .catalog import PRIORITIES, TEAMS, TYPES
from .engine import FIELD_LABELS
from .store import Store
from .tickets import Ticket, all_tickets, get_ticket

CSS = """
:root{color-scheme:light;--ink:#22302b;--soft:#56655f;--line:#d9ddd6;--paper:#f6f5f0;--card:#fff;--brand:#1f5c4a;--bad:#a3311f;--warn:#855100}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:1rem/1.5 system-ui,sans-serif}
header{background:var(--brand);color:#fff}
header div,main{max-width:70rem;margin:0 auto;padding:1rem}
header div{display:flex;flex-wrap:wrap;gap:.5rem 1.5rem;align-items:baseline}
header strong{margin-right:auto}
header a{color:#fff;padding:.25rem 0;text-decoration:none;border-bottom:2px solid transparent}
header a[aria-current],header a:hover{border-color:#fff}
h1{font-size:1.6rem;margin:.75rem 0 .25rem;overflow-wrap:anywhere}
h2{font-size:1.1rem;margin:1.75rem 0 .5rem}
p{margin:.25rem 0}
.soft{color:var(--soft)}
a{color:var(--brand)}
a:focus-visible{outline:3px solid currentColor;outline-offset:2px}
.scroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:.5rem}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:.55rem .8rem;border-top:1px solid var(--line);vertical-align:top}
th{font-size:.85rem;color:var(--soft);font-weight:600;border-top:0;white-space:nowrap}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.num{white-space:nowrap}th.num{white-space:normal}
td a{display:inline-block;min-height:1.5rem;min-width:1.5rem}
.nowrap{white-space:nowrap}
.wide{min-width:16rem;overflow-wrap:anywhere}
.c-id{width:5rem}.c-priority{width:6.5rem}.c-status{width:8rem}.c-due{width:13rem}
.urgent,.late{color:var(--bad);font-weight:600}
.high{color:var(--warn);font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.75rem;margin:1rem 0}
.tile{background:var(--card);border:1px solid var(--line);border-radius:.5rem;padding:.8rem 1rem}
.tile b{display:block;font-size:1.7rem;line-height:1.2}
dl{display:grid;grid-template-columns:minmax(7rem,14rem) 1fr;gap:.4rem 1rem;margin:0;padding:1rem;background:var(--card);border:1px solid var(--line);border-radius:.5rem}
dt{color:var(--soft)}dd{margin:0;overflow-wrap:anywhere}
ol{margin:0;padding:1rem 1rem 1rem 2.5rem;background:var(--card);border:1px solid var(--line);border-radius:.5rem}
li{padding:.3rem 0;overflow-wrap:anywhere}
.said{white-space:pre-wrap}
@media (max-width:60rem){th,td{padding:.55rem .5rem}.wide{min-width:8rem}.c-due{width:auto}}
@media (max-width:40rem){
thead{display:none}
table,tbody,tr,td{display:block}
tr{padding:.5rem .8rem;border-top:1px solid var(--line)}tr:first-child{border-top:0}
td,td.num{display:grid;grid-template-columns:7rem 1fr;gap:.8rem;padding:.2rem 0;border:0;width:auto;min-width:0;text-align:left;white-space:normal}
td::before{content:attr(data-label);color:var(--soft)}
header a{padding:.4rem 0}header strong{flex-basis:100%}
dl{grid-template-columns:fit-content(14rem) minmax(0,1fr);gap:.4rem .8rem}
.tiles{grid-template-columns:repeat(auto-fit,minmax(8.5rem,1fr))}
}
"""


def day(d) -> str:
    return f"{d.day} {d:%b %Y}"


def page(title: str, body: str, current: str = "") -> str:
    links = "".join(f'<a href="{href}"{" aria-current=page" if href == current else ""}>{text}</a>'
                    for href, text in [("/", "Open work"), ("/reports", "Reports")])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head>'
            f'<body><header><div><strong>Northwind Kitchens intake</strong>{links}</div></header>'
            f'<main>{body}</main></body></html>')


def table(head: list[tuple[str, str]], rows: list[list[str]]) -> str:
    """head is (label, css class); cells must already be escaped."""
    top = "".join(f'<th scope="col" class="{c}">{h}</th>' for h, c in head)
    body = "".join("<tr>" + "".join(f'<td class="{c}" data-label="{escape(h)}"><span>{cell}</span></td>' for cell, (h, c) in zip(row, head)) + "</tr>"
                   for row in rows)
    return f'<div class="scroll"><table><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table></div>'


def link(t: Ticket) -> str:
    return f'<a href="/ticket/{t.id}">{t.id}</a>'


def due(t: Ticket, today) -> str:
    late = reports.is_overdue(t, today)
    return f'<span class="late">{day(t.current_date)}, overdue</span>' if late else day(t.current_date)


def open_page(tickets: list[Ticket], today) -> str:
    waiting = [t for t in tickets if t.is_open]
    overdue = sum(reports.is_overdue(t, today) for t in waiting)
    body = [f"<h1>Open work</h1><p class=soft>{len(waiting)} open, {overdue} overdue, as of {day(today)}</p>"]
    for key, name in TEAMS.items():
        mine = sorted((t for t in waiting if t.team == key),
                      key=lambda t: (PRIORITIES.index(t.draft["priority"]), t.current_date))
        if mine:
            body.append(f"<h2>{escape(name)} ({len(mine)})</h2>" + table(
                [("Ticket", "nowrap c-id"), ("Summary", "wide"), ("Priority", "c-priority"), ("Status", "nowrap c-status"),
                 ("Due", "nowrap c-due")],
                [[link(t), escape(t.draft["summary"]),
                  f'<span class="{t.draft["priority"]}">{t.draft["priority"]}</span>', t.status, due(t, today)]
                 for t in mine]))
    if not waiting:
        body.append("<p>Nothing is open. Tickets appear here once a requester confirms them.</p>")
    return page("Open work", "".join(body), "/")


def describe(e) -> str:
    p = e.payload
    return {"ticket_filed": lambda: "filed the ticket", "started": lambda: "started work",
            "closed": lambda: "closed the ticket", "reopened": lambda: "reopened the ticket",
            "assigned": lambda: f"moved it to {TEAMS[p['team']]}", "date_moved": lambda: f"moved the date to {day(date.fromisoformat(p['to']))}",
            "commented": lambda: f"commented: {p['text']}"}[e.kind]()


def ticket_page(t: Ticket, today) -> str:
    d = t.draft
    facts = [("Status", t.status), ("Team", TEAMS[t.team]), ("Type", TYPES[d["type"]]["label"] if d["type"] else "Not clear"),
             ("Priority", d["priority"]), ("Requester", t.requester), ("First promised", day(t.first_date))]
    if t.current_date != t.first_date:
        facts.append(("Current date", day(t.current_date)))
    if t.closed_at:
        facts.append(("Closed", day(t.closed_at)))
    facts += [(FIELD_LABELS[k], v) for k, v in d["details"].items() if v and v not in d["words"]]
    if d["needed_by"]:
        facts.append(("Requester needs it by", "No rush" if d["needed_by"] == "no rush" else day(date.fromisoformat(d["needed_by"]))))
    if d["missing"]:
        facts.append(("Still unknown", ", ".join(FIELD_LABELS[m].lower() for m in d["missing"])))
    facts += [("Note", n) for n in d["notes"]]
    said = "".join(f"<li class=said>{escape(w)}</li>" for w in d["words"])
    history = "".join(f'<li><span class=soft>{day(e.at)}, {e.at:%H:%M} UTC</span> {escape(e.actor)} {escape(describe(e))}</li>'
                      for e in t.history)
    late = " <span class=late>Overdue</span>" if reports.is_overdue(t, today) else ""
    return page(f"{t.id} {d['summary']}",
                f"<h1>{escape(d['summary'])}</h1><p class=soft>{t.id}{late}</p><dl>"
                + "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in facts)
                + f"</dl><h2>What the requester wrote</h2><ol>{said}</ol><h2>Event history</h2><ol>{history}</ol>")


def reports_page(tickets: list[Ticket], unconfirmed: int, today) -> str:
    number = lambda v: "-" if v is None else f"{v:.1f}"
    share = lambda r: "-" if r.on_time_share is None else f"{r.on_time_share:.0%} ({r.on_time} of {r.closed})"
    total = reports.summarise("All teams", tickets, today)
    tiles = [("Open now", total.open), ("Overdue", total.overdue), ("Median days to close", number(total.median_days)),
             ("Closed by first promised date", "-" if total.on_time_share is None else f"{total.on_time_share:.0%}"),
             ("Started, never confirmed", unconfirmed)]
    rows = [[escape(r.label), str(r.open), str(r.overdue), str(r.closed), number(r.median_days), share(r), str(r.moved)]
            for r in [*reports.by_team(tickets, today), total]]
    closed = sorted((t for t in tickets if not t.is_open), key=lambda t: t.closed_at, reverse=True)[:15]

    def gap(t):
        n = reports.days_late(t)
        if n == 0:
            return "on the day"
        text = f"{abs(n)} day{'s' if abs(n) != 1 else ''} {'late' if n > 0 else 'early'}"
        return f"<span class=late>{text}</span>" if n > 0 else text
    recent = [[link(t), escape(t.draft["summary"]), escape(TEAMS[t.team]), day(t.first_date), day(t.closed_at), gap(t)]
              for t in closed]
    body = (f"<h1>Reports</h1><p class=soft>As of {day(today)}. Moving a date does not improve the on-time figure: "
            "it is always measured against the first promise.</p><div class=tiles>"
            + "".join(f"<div class=tile><b>{v}</b>{escape(k)}</div>" for k, v in tiles) + "</div><h2>By team</h2>"
            + table([("Team", "nowrap"), ("Open", "num"), ("Overdue", "num"), ("Closed", "num"),
                     ("Median days to close", "num"), ("Closed by first promised date", "num"), ("Dates moved", "num")], rows)
            + "<h2>Promised and actual dates, 15 most recently closed</h2>"
            + (table([("Ticket", "nowrap"), ("Summary", "wide"), ("Team", ""), ("First promised", "nowrap"),
                      ("Closed", "nowrap"), ("Difference", "nowrap")], recent) if recent else "<p>Nothing closed yet.</p>"))
    return page("Reports", body, "/reports")


def render(store: Store, path: str, now: datetime) -> tuple[int, str]:
    today, path = now.date(), unquote(urlsplit(path).path)
    if path == "/":
        return 200, open_page(all_tickets(store), today)
    if path == "/reports":
        return 200, reports_page(all_tickets(store), reports.never_confirmed(store), today)
    if path.startswith("/ticket/") and (t := get_ticket(store, path.removeprefix("/ticket/"))):
        return 200, ticket_page(t, today)
    return 404, page("Not found", '<h1>Not found</h1><p><a href="/">Back to open work</a></p>')


def make_server(store: Store, port: int, now) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, body = render(store, self.path, now())
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)  # this machine only: there is no sign-in


def serve(db: str, port: int, demo: bool = False) -> None:
    with tempfile.TemporaryDirectory() as folder:
        if demo:
            from . import seed
            store = Store(f"{folder}/demo.db")
            seed.fill(store)
            now = lambda: seed.AS_OF
        else:
            store, now = Store(db), lambda: datetime.now(timezone.utc)
        server = make_server(store, port, now)
        print(f"Board: http://127.0.0.1:{port}  (Ctrl-C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
