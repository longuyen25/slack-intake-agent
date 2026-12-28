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
CAFES = ["Harbour Street", "Fern Street", "Mill Lane", "Saffron Corner", "Juniper Yard", "Copper Kettle"]
ASKS = [
    "The sales dashboard is missing {cafe}, so the manager can't plan stock.",
    "Please add a weekly waste report for {cafe}. It's for the cost review, no rush.",
    "How is the average order metric worked out on the monthly report?",
    "The till at {cafe} is slow at lunch and customers are queuing.",
    "The tills are down at {cafe} and staff cannot take payments.",
    "Kitchen screens at {cafe} go blank and show an error, staff need to restart them.",
    "Can we add a seasonal section to the menu editor? It's for the summer launch, no rush.",
    "The invoice for {cafe} shows the wrong address and their accountant can't submit it.",
    "Please change the subscription for {cafe} because they closed a second site. By Friday is fine.",
    "What discount applies to a cafe with three sites?",
    "My laptop is stuck on the update screen and I can't work.",
    "I need access to the reports workspace.",
    "The office wifi is slow for everyone on the second floor.",
    "Could you set up training for the new staff at {cafe}? It's for their opening next week.",
    "Something is wrong and nobody knows who owns it, please help the staff at {cafe}.",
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
        text = rng.choice(ASKS).format(cafe=rng.choice(CAFES))
        later(when, lambda n=n, p=rng.choice(PEOPLE), t=text: ask(n, p, t))
    while todo:
        todo.sort(key=lambda item: item[:2])
        clock["now"], _, action = todo.pop(0)
        action()
