#!/usr/bin/env python3
"""Database initialization helper"""
import sqlite3

DB_PATH = "/tmp/vulnapp.db"

def reset_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    tables = ["users", "comments", "messages", "transfers", "accounts", "products", "tickets"]
    for t in tables:
        c.execute(f"DROP TABLE IF EXISTS {t}")

    conn.commit()
    conn.close()
    print(f"[DB] Database reset at {DB_PATH}")

if __name__ == "__main__":
    reset_db()
