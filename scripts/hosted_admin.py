"""Explicit operator commands for a pre-provisioned, private environment."""

import argparse
import asyncio
from contextlib import closing
from datetime import timedelta
from getpass import getpass

from foundry.config import settings
from foundry.db import Session, now, uid
from foundry.health import dependencies
from foundry.models import Heartbeat, Membership, Organization, Project, User
from foundry.schemas import MemberCreate
from foundry.security import passwords
from foundry.storage import client
from pydantic import ValidationError
from sqlalchemy import select, text


def create_owner():
    email = input("Owner email: ").strip().lower()
    name = input("Full name: ").strip()
    organization = input("Organization: ").strip()
    password = getpass("New password (16 to 200 characters): ")
    if len(password) < 16 or password != getpass("Confirm password: ") or not 1 <= len(organization) <= 160:
        raise SystemExit("Invalid organization or passwords.")
    try:
        member = MemberCreate(email=email, name=name, password=password)
    except ValidationError:
        raise SystemExit("Invalid account details.") from None
    with Session.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('foundry:first-owner', 0))"))
        if db.scalar(select(Organization.id).limit(1)) or db.scalar(select(User.id).limit(1)):
            raise SystemExit("First-owner provisioning requires an empty database.")
        user = User(
            id=uid("usr"), email=member.email, name=member.name, password_hash=passwords.hash(password)
        )
        org = Organization(id=uid("org"), name=organization)
        db.add_all([user, org])
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role="Owner"))
        db.add(Project(id=uid("prj"), organization_id=org.id, name="Research workspace"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "owner", "worker"])
    args = parser.parse_args()
    config = settings()
    if config.local:
        raise SystemExit("Hosted commands require staging or production.")
    if args.command == "owner":
        create_owner()
    elif args.command == "worker":
        with Session() as db:
            for name in ("cpu", "scheduler"):
                beat = db.get(Heartbeat, name)
                if not beat or beat.seen_at < now() - timedelta(seconds=20):
                    raise SystemExit(f"Stale heartbeat for {name}")
    else:
        checks = asyncio.run(dependencies())
        if not all(checks.values()):
            raise SystemExit(f"Dependency checks failed: {checks}")
        with closing(client()) as storage:
            versioning = storage.get_bucket_versioning(Bucket=config.s3_bucket)
            if versioning.get("Status") != "Enabled":
                raise SystemExit("Bucket versioning is required.")
    print(f"{config.app_env} {args.command} succeeded")


if __name__ == "__main__":
    main()
