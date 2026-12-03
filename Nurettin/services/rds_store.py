import json
import sqlite3
from pathlib import Path
from contextlib import closing


class RDSStore:
    def __init__(self, database="data/rds.db"):
        self.database = Path(database)
        self.database.parent.mkdir(
            parents=True, exist_ok=True
        )

        with closing(sqlite3.connect(self.database)) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS rds_events (
                    device_serial TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (device_serial, event_id)
                )
            """)
            db.commit()

    def save_events(self, serial, events):
        inserted = 0

        with closing(sqlite3.connect(self.database)) as db:
            db.execute("PRAGMA synchronous=FULL")

            with db:
                for event in events:
                    event_id = event.get("event_id")

                    if type(event_id) not in (str, int) or event_id == "":
                        raise ValueError("Missing or invalid event ID")

                    key = json.dumps(event_id)
                    payload = json.dumps(
                        event,
                        ensure_ascii=False,
                        sort_keys=True,
                        allow_nan=False,
                    )

                    previous = db.execute(
                        """
                        SELECT payload FROM rds_events
                        WHERE device_serial = ? AND event_id = ?
                        """,
                        (serial, key),
                    ).fetchone()

                    if previous is not None:
                        if previous[0] != payload:
                            raise ValueError("Conflicting RDS event ID")
                        continue

                    db.execute(
                        """
                        INSERT INTO rds_events
                        (device_serial, event_id, payload)
                        VALUES (?, ?, ?)
                        """,
                        (serial, key, payload),
                    )
                    inserted += 1

        return inserted

    def count(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(
                "SELECT COUNT(*) FROM rds_events"
            ).fetchone()[0]
