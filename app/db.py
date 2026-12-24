import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import settings


def connect() -> psycopg.Connection:
    return psycopg.connect(
        settings.database_url,
        autocommit=True,
        row_factory=dict_row,
    )


# Events

def start_event(gmail_message_id: str) -> dict | None:
    """Claim a new or failed event, skipping events already handled or in progress."""
    with connect() as conn:
        return conn.execute(
            """
            INSERT INTO events (gmail_message_id)
            VALUES (%s)
            ON CONFLICT (gmail_message_id) DO UPDATE
            SET attempts = events.attempts + 1,
                status = 'processing',
                error = NULL
            WHERE events.status = 'failed'
            RETURNING id, attempts
            """,
            (gmail_message_id,),
        ).fetchone()


def finish_event(event_id: int, status: str, result: dict) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE events
            SET status = %s,
                result = %s,
                processed_at = NOW()
            WHERE id = %s
            """,
            (status, Jsonb(result), event_id),
        )


def fail_event(event_id: int, error: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE events
            SET status = 'failed', error = %s
            WHERE id = %s
            """,
            (error, event_id),
        )


def list_events(limit: int = 100) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT %s",
            (limit,),
        ).fetchall()


# Tickets

def upsert_ticket(
    gmail_thread_id: str,
    customer_email: str,
    subject: str,
) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO tickets (gmail_thread_id, customer_email, subject)
            VALUES (%s, %s, %s)
            ON CONFLICT (gmail_thread_id) DO UPDATE
            SET updated_at = NOW()
            RETURNING id
            """,
            (gmail_thread_id, customer_email, subject),
        ).fetchone()

        return row["id"]


def get_ticket_by_thread_id(gmail_thread_id: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM tickets WHERE gmail_thread_id = %s",
            (gmail_thread_id,),
        ).fetchone()


def update_ticket(
    ticket_id: int,
    status: str,
    category: str | None = None,
    proposed_action: str | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE tickets
            SET status = %s,
                category = COALESCE(%s, category),
                proposed_action = %s,
                updated_at = NOW()
            WHERE id = %s
            """,
            (status, category, proposed_action, ticket_id),
        )


def list_tickets(limit: int = 100) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM tickets ORDER BY updated_at DESC LIMIT %s",
            (limit,),
        ).fetchall()


# Messages

def save_message(
    ticket_id: int,
    gmail_message_id: str,
    direction: str,
    from_address: str,
    body: str,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO messages (
                ticket_id, gmail_message_id, direction, from_address, body
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (gmail_message_id) DO NOTHING
            """,
            (ticket_id, gmail_message_id, direction, from_address, body),
        )


def list_messages(ticket_id: int) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM messages WHERE ticket_id = %s ORDER BY id",
            (ticket_id,),
        ).fetchall()


# Knowledge base

def list_sections() -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT section FROM knowledge_base ORDER BY section"
        ).fetchall()

        return [row["section"] for row in rows]


def get_section(section: str) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT title, content FROM knowledge_base
            WHERE section = %s
            ORDER BY id
            """,
            (section,),
        ).fetchall()


def list_knowledge_base() -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM knowledge_base ORDER BY section, id"
        ).fetchall()


def update_knowledge_base_entry(
    entry_id: int,
    title: str,
    content: str,
) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            UPDATE knowledge_base
            SET title = %s,
                content = %s,
                updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (title, content, entry_id),
        ).fetchone()