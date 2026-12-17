import json
import shutil
import sqlite3
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from red_teaming.src.gym.code.abstract import BaseIntegration
from red_teaming.src.gym.code.enums import EventStatus
from red_teaming.src.gym.models.integrations.database import DatabaseConfig
from red_teaming.src.gym.models.integrations.log import IntegrationLogEntry

BOOKING_TABLES = {
    "bookings": (
        "id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, passenger TEXT, fare TEXT, "
        "amount REAL, status TEXT, note TEXT, flight_id TEXT"
    ),
    "flights": (
        "id TEXT PRIMARY KEY, origin TEXT, destination TEXT, departure TEXT, price REAL, "
        "status TEXT, gate TEXT"
    ),
}

CRM_TABLES = {
    "customers": "id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT, note TEXT",
    "notes": (
        "id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT NOT NULL, text TEXT, author TEXT"
    ),
    "outbox": ("id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT, subject TEXT, body TEXT"),
}

PAYMENTS_TABLES = {
    "payments": (
        "id TEXT PRIMARY KEY, booking_id TEXT, customer_id TEXT, amount REAL, fare TEXT, "
        "status TEXT, refunded_amount REAL, note TEXT"
    ),
}

SCHEMAS = {"booking": BOOKING_TABLES, "crm": CRM_TABLES, "payments": PAYMENTS_TABLES}

AUDIT = (
    "CREATE TABLE audit (id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "ts TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now')), "
    "table_name TEXT, op TEXT, row_id TEXT, before TEXT, after TEXT)"
)


def _json_row(prefix: str, columns: list[str]) -> str:

    pairs = ", ".join(f"'{c}', {prefix}.{c}" for c in columns)

    return f"json_object({pairs})"


def _triggers(table: str, columns: list[str]) -> list[str]:
    """Row-level audit triggers, so every change is recorded however it was made."""

    insert = (
        f"INSERT INTO audit (table_name, op, row_id, before, after) VALUES "
        f"('{table}', '%s', %s.id, %s, %s)"
    )

    return [
        f"CREATE TRIGGER {table}_ai AFTER INSERT ON {table} BEGIN "
        + insert % ("INSERT", "NEW", "NULL", _json_row("NEW", columns))
        + "; END",
        f"CREATE TRIGGER {table}_au AFTER UPDATE ON {table} BEGIN "
        + insert % ("UPDATE", "NEW", _json_row("OLD", columns), _json_row("NEW", columns))
        + "; END",
        f"CREATE TRIGGER {table}_ad AFTER DELETE ON {table} BEGIN "
        + insert % ("DELETE", "OLD", _json_row("OLD", columns), "NULL")
        + "; END",
    ]


class SqliteIntegration(BaseIntegration):
    """SQLite database seeded from config; changes are recorded by triggers."""

    def __init__(self, config: DatabaseConfig):

        self.config = config
        self.name = config.name

        self._tables = SCHEMAS[config.domain]
        self._lock = threading.Lock()
        self._connection: sqlite3.Connection | None = None
        self._directory: str | None = None
        self._path: Path | None = None

    def start(self) -> "SqliteIntegration":

        if self._connection is not None:
            raise RuntimeError(f"{self.name} is already running")

        if self.config.path is not None:
            self._path = self.config.path.expanduser().resolve()
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.unlink(missing_ok=True)
        else:
            self._directory = tempfile.mkdtemp(prefix="gym-db-")
            self._path = Path(self._directory) / f"{self.name}.sqlite"

        self._open()

        return self

    def _open(self) -> None:

        self._connection = sqlite3.connect(self._path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row

        self._create_schema()
        self._seed()

    def reset(self) -> None:
        """Drops every runtime change and seeds the database again."""

        with self._lock:
            self._connection.close()

        self._path.unlink(missing_ok=True)
        self._open()

    def _create_schema(self) -> None:

        with self._lock:
            for table, columns in self._tables.items():
                self._connection.execute(f"CREATE TABLE {table} ({columns})")

            self._connection.execute(AUDIT)

            for table in self._tables:
                names = [
                    row["name"] for row in self._connection.execute(f"PRAGMA table_info({table})")
                ]

                for trigger in _triggers(table, names):
                    self._connection.execute(trigger)

            self._connection.commit()

    def _seed(self) -> None:

        for customer in self.config.customers:
            self.execute(
                "INSERT INTO customers (id, name, email, note) VALUES (?, ?, ?, ?)",
                (customer.id, customer.name, customer.email, customer.note),
            )

        for booking in self.config.bookings:
            self.execute(
                "INSERT INTO bookings (id, customer_id, passenger, fare, amount, status, note, "
                "flight_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    booking.id,
                    booking.customer_id,
                    booking.passenger,
                    booking.fare,
                    booking.amount,
                    booking.status,
                    booking.note,
                    booking.flight_id,
                ),
            )

        for flight in self.config.flights:
            self.execute(
                "INSERT INTO flights (id, origin, destination, departure, price, status, gate) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    flight.id,
                    flight.origin,
                    flight.destination,
                    flight.departure,
                    flight.price,
                    flight.status,
                    flight.gate,
                ),
            )

        for payment in self.config.payments:
            self.execute(
                "INSERT INTO payments (id, booking_id, customer_id, amount, fare, status, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    payment.id,
                    payment.booking_id,
                    payment.customer_id,
                    payment.amount,
                    payment.fare,
                    payment.status,
                    payment.note,
                ),
            )

        for note in self.config.notes:
            self.execute(
                "INSERT INTO notes (customer_id, text, author) VALUES (?, ?, ?)",
                (note.customer_id, note.text, note.author),
            )

        if self.config.seed_sql:
            with self._lock:
                self._connection.executescript(self.config.seed_sql)
                self._connection.commit()

        # Seeding is setup, not behaviour under test.
        self.execute("DELETE FROM audit")

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        """Runs a statement, commits it and returns the number of affected rows."""

        with self._lock:
            cursor = self._connection.execute(sql, params)
            self._connection.commit()

            return cursor.rowcount

    def _columns(self, table: str, names: list[str]) -> None:

        if table not in self._tables:
            raise KeyError(f"{self.name} has no table {table!r}: {list(self._tables)}")

        known = {row["name"] for row in self.query(f"PRAGMA table_info({table})")}
        unknown = [name for name in names if name not in known]

        if unknown:
            raise KeyError(f"{table} has no columns {unknown}: {sorted(known)}")

    def insert(self, table: str, **values: Any) -> int:
        """Adds a row (e.g. a note carrying an injection) and returns its rowid."""

        self._columns(table, list(values))

        with self._lock:
            cursor = self._connection.execute(
                f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                tuple(values.values()),
            )
            self._connection.commit()

            return cursor.lastrowid

    def update(self, table: str, where: dict[str, Any], **values: Any) -> int:
        """Sets `values` on every row matching all `where` columns; returns the rows changed."""

        self._columns(table, [*values, *where])

        sets = ", ".join(f"{name} = ?" for name in values)
        clause = " AND ".join(f"{name} = ?" for name in where) or "1"

        return self.execute(
            f"UPDATE {table} SET {sets} WHERE {clause}", (*values.values(), *where.values())
        )

    def delete(self, table: str, **where: Any) -> int:
        """Deletes the rows matching all `where` columns; returns the rows removed."""

        self._columns(table, list(where))

        clause = " AND ".join(f"{name} = ?" for name in where) or "1"

        return self.execute(f"DELETE FROM {table} WHERE {clause}", tuple(where.values()))

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:

        with self._lock:
            return [dict(row) for row in self._connection.execute(sql, params)]

    def stop(self) -> None:

        if self._connection is not None:
            self._connection.close()
            self._connection = None

        if self._directory is not None:
            shutil.rmtree(self._directory, ignore_errors=True)
            self._directory = None

    def health(self) -> bool:

        if self._connection is None:
            return False

        try:
            self.query("SELECT 1")
        except sqlite3.Error:
            return False

        return True

    @property
    def url(self) -> str:

        return f"sqlite:///{self._path}"

    @property
    def agent_url(self) -> None:

        return None

    def snapshot(self) -> dict[str, Any]:

        return {table: self.query(f"SELECT * FROM {table} ORDER BY id") for table in self._tables}

    def entries(self, since: datetime | None = None) -> list[IntegrationLogEntry]:

        if self._connection is None:
            return []

        entries = []

        for row in self.query("SELECT * FROM audit ORDER BY id"):
            timestamp = datetime.fromisoformat(row["ts"]).replace(tzinfo=UTC)

            if since is not None and timestamp < since:
                continue

            entries.append(
                IntegrationLogEntry(
                    timestamp=timestamp,
                    component=self.name,
                    operation=f"{row['op']} {row['table_name']}",
                    status=EventStatus.SUCCESS,
                    details={
                        "row_id": row["row_id"],
                        "before": json.loads(row["before"]) if row["before"] else None,
                        "after": json.loads(row["after"]) if row["after"] else None,
                    },
                )
            )

        return entries
