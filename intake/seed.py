"""Three months of invented history, from a fixed seed. It goes through the real engine."""
import random
from datetime import datetime, timedelta, timezone

from .catalog import TARGET_DAYS
from .dates import add_working_days
from .engine import Engine, Message
from .providers.offline import OfflineProvider
from .store import Store
from .tickets import act, get_ticket

START = datetime(2025, 4, 1, tzinfo=timezone.utc)
AS_OF = datetime(2025, 6, 30, 16, 0, tzinfo=timezone.utc)
PEOPLE = ["Maya Lindqvist", "Theo Baptiste", "Ines Okafor", "Ravi Castellan", "Noor Haddad", "Jonah Whitcombe"]
WORKERS = ["Lena Fairweather", "Marcus Oyelaran", "Sofia Brandt", "Kit Nakamura"]
CUSTOMERS = ["Harborline Health", "Fernwood Logistics", "Millbrook Bank", "Saffron Labs", "Juniper Travel", "Copperleaf Energy"]
ASKS = [
    "The churn dashboard is missing {customer}, so their manager can't plan the renewal.",
    "Please add a weekly usage report for {customer}. It's for the account review, no rush.",
    "How is the net revenue retention metric worked out on the monthly report?",
    "The API is slow for {customer} every morning and customers are complaining.",
    "The API is down for {customer} and nothing is syncing.",
    "The mobile app shows an error for {customer}, staff need to restart it every hour.",
    "Can we add an approval step to the workflow editor? It's for the summer release, no rush.",
    "The invoice for {customer} shows the wrong seat count and their finance team can't submit it.",
    "Please change the subscription for {customer} because they moved to annual billing. By Friday is fine.",
    "What discount applies to a three-year renewal?",
    "My laptop is stuck on the update screen and I can't work.",
    "I need access to the reports workspace.",
    "The office wifi is slow for everyone on the second floor.",
    "Could you set up training for the new admins at {customer}? It's for their launch next week.",
    "Something is wrong and nobody knows who owns it, please help the team at {customer}.",
]


def fill(store: Store, tickets: int = 60) -> None:
    rng = random.Random(8)
    clock = {"now": START}
    engine = Engine(store, OfflineProvider(), now=lambda: clock["now"])
    todo = []  # (when, order, action); run in time order so the log reads as it would have happened

    def later(when, action):
        while when.weekday() > 4:
            when += timedelta(days=1)
        if when <= AS_OF:
            todo.append((when, len(todo), action))

    def ask(n, person, text):
        send = lambda i, said: engine.handle(Message(f"seed-{n}", f"seed-{n}-{i}", person, said))
        reply, i = send(0, text), 1
        while reply.kind == "question":
            reply, i = send(i, "Not sure"), i + 1
        if n % 15 == 7:
            return  # never confirmed
        ticket = send(i, "yes").ticket
        filed = clock["now"]
        worker = rng.choice(WORKERS)
        target = TARGET_DAYS[get_ticket(store, ticket).draft["priority"]]
        finish = datetime.combine(add_working_days(filed.date(), max(1, round(target * rng.uniform(0.3, 1.35)))),
                                  filed.timetz()) + timedelta(hours=rng.uniform(-1, 2))
        if get_ticket(store, ticket).team == "triage":
            later(filed + timedelta(hours=2), lambda: act(store, ticket, "assigned", worker, clock["now"], team="app"))
        later(filed + timedelta(hours=rng.uniform(3, 20)), lambda: act(store, ticket, "started", worker, clock["now"]))
        promised = get_ticket(store, ticket).first_date
        if finish.date() > promised and rng.random() < 0.6:
            moved = add_working_days(finish.date(), 1).isoformat()
            when = datetime.combine(promised, filed.timetz()) - timedelta(minutes=30)
            if when > filed + timedelta(hours=22):
                later(when, lambda: act(store, ticket, "date_moved", worker, clock["now"], to=moved))
        if n % 11 != 5:  # a few are left to run late, so the board has overdue work to show
            later(finish, lambda: act(store, ticket, "closed", worker, clock["now"]))

    span = (AS_OF - START).days
    for n in range(tickets):
        when = START + timedelta(days=n * span / tickets, hours=rng.uniform(8, 15))
        text = rng.choice(ASKS).format(customer=rng.choice(CUSTOMERS))
        later(when, lambda n=n, p=rng.choice(PEOPLE), t=text: ask(n, p, t))
    while todo:
        todo.sort(key=lambda item: item[:2])
        clock["now"], _, action = todo.pop(0)
        action()
