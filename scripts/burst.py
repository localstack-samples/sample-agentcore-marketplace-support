"""Opens a burst of realistic tickets through the public API, for the ops dashboard demo.

Most tickets are simple (order status, policy questions); some need a return, a
cancellation or a person. The agent works at most the configured number at a time.
"""

import argparse
import json
import random
from collections import Counter

from api_client import Persona
from faker import Faker

import stack

INTENTS = [
    # (weight, order statuses that fit, subject, message template)
    (
        40,
        {"SHIPPED", "OUT_FOR_DELIVERY"},
        "Where is my order?",
        "Hi, can you tell me when order {order_id} ({item}) will arrive?",
    ),
    (20, set(), "Policy question", "{question}"),
    (
        10,
        {"PLACED", "PACKING"},
        "Cancel order",
        "Please cancel order {order_id}, I bought the {item} by mistake.",
    ),
    (
        15,
        {"DELIVERED"},
        "Return an item",
        "I want to return the {item} from order {order_id}, it is not what I expected.",
    ),
    (
        10,
        {"DELIVERED"},
        "Very unhappy",
        "The {item} from order {order_id} broke after one day. This is unacceptable and I want "
        "to speak to a manager.",
    ),
    (
        5,
        {"DELIVERED"},
        "Damaged item",
        "The {item} from order {order_id} arrived damaged. Please refund it to my card.",
    ),
]
QUESTIONS = [
    "How long do refunds take to reach my card?",
    "Can I return a gift card?",
    "What is your return window?",
    "Do you charge restocking fees?",
    "How does the buyer guarantee work for items from other sellers?",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    parser.add_argument("-n", type=int, default=30)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if args.n > 30:
        raise SystemExit("Keep bursts at 30 tickets or fewer.")
    rng, fake = random.Random(args.seed), Faker()
    fake.seed_instance(args.seed)
    customers = [
        p for p in stack.load_personas(args.target)["personas"] if p["group"] == "customers"
    ]
    opened = Counter()
    for _ in range(args.n):
        persona = rng.choice(customers)
        subject = open_ticket(Persona(args.target, persona["username"]), rng, fake)
        opened[subject] += 1
    print(json.dumps({"opened": args.n, "by_intent": opened}, indent=2))


def open_ticket(persona: Persona, rng: random.Random, fake: Faker) -> str:
    orders = persona.call("GET", "/me/orders")
    weight, statuses, subject, template = rng.choices(INTENTS, [i[0] for i in INTENTS])[0]
    fitting = [o for o in orders if o["status"] in statuses]
    if statuses and not fitting:
        weight, statuses, subject, template = INTENTS[1]
    order = rng.choice(fitting) if statuses and fitting else None
    message = template.format(
        order_id=order["order_id"] if order else "",
        item=order["items"][0]["title"] if order else "",
        question=rng.choice(QUESTIONS),
    )
    body = {"subject": subject, "message": f"{message} {fake.sentence(nb_words=6)}"}
    if order:
        body["order_id"] = order["order_id"]
    persona.call("POST", "/tickets", body)
    return subject


if __name__ == "__main__":
    main()
