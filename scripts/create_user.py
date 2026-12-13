"""Create or update an account on a hosted instance (admin, complimentary plans, anyone).

  python -m scripts.create_user --email you@example.com --admin --plan platinum --comped
  python -m scripts.create_user --email friend@example.com --plan platinum --comped

Point it at the hosted database with DATABASE_URL. The password is prompted, never a flag,
so it stays out of shell history. Re-running on an existing email resets its password.
"""
import argparse
import getpass
import sys

from app.db import SessionLocal, engine
from app.models import Base
from app.services import auth
from app.services.plans import PLANS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True)
    ap.add_argument("--plan", default="free", choices=PLANS)
    ap.add_argument("--comped", action="store_true", help="complimentary: Stripe webhooks never change this plan")
    ap.add_argument("--admin", action="store_true")
    a = ap.parse_args()
    if not auth.EMAIL_RE.match(a.email):
        sys.exit("That doesn't look like an email address")
    pw = getpass.getpass("Password (10+ chars): ")
    if len(pw) < 10:
        sys.exit("Password must be at least 10 characters")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords don't match")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        u = auth.create_user(db, a.email, pw, plan=a.plan, comped=a.comped, is_admin=a.admin)
        print(f"OK {u.email}: plan={u.plan} comped={u.comped} admin={u.is_admin}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
