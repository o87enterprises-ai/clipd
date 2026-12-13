"""Create Clip'd's Stripe products and monthly prices, and optionally the webhook endpoint.

  set STRIPE_SECRET_KEY=sk_test_...   (use a test-mode key first)
  python -m scripts.stripe_setup
  python -m scripts.stripe_setup --webhook-url https://api.example.com/billing/webhook

Prints the env lines to set on the API host. Safe to re-run: prices are looked up by lookup_key.
The 30-day free trial is applied at checkout (see app/services/billing.py), not on the price.
"""
import argparse
import os
import sys

import stripe

from app.services.plans import PLANS

PRICES = {p: round(PLANS[p]["price"] * 100) for p in ("pro", "premium", "platinum")}
EVENTS = ["customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--webhook-url")
    a = ap.parse_args()
    stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not stripe.api_key:
        sys.exit("Set STRIPE_SECRET_KEY in your environment first")
    for plan, cents in PRICES.items():
        key = f"clipd_{plan}_monthly_v2"  # v2 = Dec 2026 repricing (Stripe prices are immutable)
        found = stripe.Price.list(lookup_keys=[key], active=True, limit=1)["data"]
        if found:
            price = found[0]
        else:
            product = stripe.Product.create(name=f"Clip'd {PLANS[plan]['label']}",
                                            description=f"{PLANS[plan]['limit']} Short per {PLANS[plan]['per']}")
            price = stripe.Price.create(product=product["id"], unit_amount=cents, currency="usd",
                                        recurring={"interval": "month"}, lookup_key=key)
        print(f"STRIPE_PRICE_{plan.upper()}={price['id']}")
    if a.webhook_url:
        ep = stripe.WebhookEndpoint.create(url=a.webhook_url, enabled_events=EVENTS)
        print(f"STRIPE_WEBHOOK_SECRET={ep['secret']}")
    else:
        print("# Webhook: add an endpoint in the Stripe dashboard for", ", ".join(EVENTS),
              "then set STRIPE_WEBHOOK_SECRET to its signing secret (whsec_...).")


if __name__ == "__main__":
    main()
