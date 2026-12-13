"""Create (or update) a promo code that grants a complimentary plan.

  python -m scripts.create_promo --code "MyCode" --plan platinum --max-uses 1
  python -m scripts.create_promo --code "Launch" --plan premium --max-uses 50 --expires-days 30

Point it at the hosted database with DATABASE_URL. Only a hash of the code is stored.
Re-running with the same code updates its plan, uses limit and expiry (it keeps the used count).
"""
import argparse
import sys
from datetime import datetime, timedelta

from app.db import SessionLocal, engine
from app.models import Base
from app.services import promo
from app.services.plans import PLANS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", required=True)
    ap.add_argument("--plan", default="platinum", choices=[p for p in PLANS if p != "free"])
    ap.add_argument("--max-uses", type=int, default=1)
    ap.add_argument("--expires-days", type=int, default=0, help="0 = never expires")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        exp = datetime.utcnow() + timedelta(days=a.expires_days) if a.expires_days else None
        try:
            p = promo.create(db, a.code, a.plan, a.max_uses, exp, a.note)
        except ValueError as e:
            sys.exit(str(e))
        print(f"OK promo: plan={p.plan} uses={p.uses}/{p.max_uses} expires={p.expires_at or 'never'}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
