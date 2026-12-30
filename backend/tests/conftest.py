"""Broker tests use their own database, named like the system test database plus _unit."""
import os

if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"] + "_unit"
