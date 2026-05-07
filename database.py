# ============================================================
# database.py — SecureTrack v2
# Multi-database SQLite layer with file/attachment support.
# ============================================================

import sqlite3
import os

BASE_DIR = os.path.dirname(__file__)
DB_DIR = os.path.join(BASE_DIR, "databases")
os.makedirs(DB_DIR, exist_ok=True)

UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Shared "users" DB (sign-up / sign-in) ────────────────
USERS_DB = os.path.join(BASE_DIR, "users.db")


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


# ── Users DB helpers ─────────────────────────────────────

def init_users_db():
    with _connect(USERS_DB) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                username    TEXT PRIMARY KEY,
                password    TEXT NOT NULL,
                role        TEXT NOT NULL DEFAULT 'viewer',
                full_name   TEXT DEFAULT '',
                email       TEXT DEFAULT '',
                active      INTEGER DEFAULT 1,
                created_at  TEXT DEFAULT (datetime('now')),
                created_by  TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS permission_requests (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                requester   TEXT NOT NULL,
                admin       TEXT NOT NULL,
                permission  TEXT NOT NULL,
                reason      TEXT DEFAULT '',
                status      TEXT DEFAULT 'pending',
                created_at  TEXT DEFAULT (datetime('now')),
                resolved_at TEXT DEFAULT NULL,
                resolved_by TEXT DEFAULT NULL
            );
        """)
    # seed defaults if empty
    with _connect(USERS_DB) as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            for u in [
                ("admin",   "admin123",   "admin",  "Admin User",   "admin@platform.com",  None),
                ("editor1", "editor123",  "editor", "Alice Editor", "alice@platform.com",  "admin"),
                ("viewer1", "viewer123",  "viewer", "Bob Viewer",   "bob@platform.com",    "admin"),
            ]:
                conn.execute(
                    "INSERT OR IGNORE INTO users(username,password,role,full_name,email,created_by) VALUES(?,?,?,?,?,?)", u
                )


def get_user(username):
    with _connect(USERS_DB) as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(row) if row else None


def all_users():
    with _connect(USERS_DB) as conn:
        rows = conn.execute("SELECT username,role,full_name,email,active,created_at FROM users").fetchall()
    return [dict(r) for r in rows]


def register_user(username, password, role, full_name, email, created_by=None):
    try:
        with _connect(USERS_DB) as conn:
            conn.execute(
                "INSERT INTO users(username,password,role,full_name,email,created_by) VALUES(?,?,?,?,?,?)",
                (username, password, role, full_name, email, created_by)
            )
        return True, "User registered"
    except sqlite3.IntegrityError:
        return False, "Username already exists"


def update_user_password(username, new_password):
    with _connect(USERS_DB) as conn:
        conn.execute("UPDATE users SET password=? WHERE username=?", (new_password, username))


# ── Per-database helpers ──────────────────────────────────

def list_databases():
    dbs = []
    for f in sorted(os.listdir(DB_DIR)):
        if f.endswith(".db"):
            dbs.append(f[:-3])  # strip .db
    return dbs


def db_path(db_name):
    safe = "".join(c for c in db_name if c.isalnum() or c in "-_")
    return os.path.join(DB_DIR, f"{safe}.db")


def create_database(db_name):
    path = db_path(db_name)
    with _connect(path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS records (
                id          TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                email       TEXT NOT NULL,
                data        TEXT NOT NULL DEFAULT '',
                role        TEXT DEFAULT 'viewer',
                created_by  TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                deleted     INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id   TEXT NOT NULL,
                field       TEXT NOT NULL,
                old_value   TEXT,
                new_value   TEXT,
                modified_by TEXT NOT NULL,
                timestamp   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attachments (
                id           TEXT PRIMARY KEY,
                record_id    TEXT NOT NULL,
                filename     TEXT NOT NULL,
                stored_name  TEXT NOT NULL,
                file_type    TEXT NOT NULL,
                file_size    INTEGER DEFAULT 0,
                file_hash    TEXT NOT NULL,
                uploaded_by  TEXT NOT NULL,
                uploaded_at  TEXT NOT NULL,
                version      INTEGER DEFAULT 1,
                parent_id    TEXT DEFAULT NULL
            );
        """)
    return path


def delete_database(db_name):
    path = db_path(db_name)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


# ── Records ───────────────────────────────────────────────

def save_record(db_name, record):
    with _connect(db_path(db_name)) as conn:
        conn.execute("""
            INSERT INTO records(id,name,email,data,role,created_by,created_at,deleted)
            VALUES(:id,:name,:email,:data,:role,:created_by,:created_at,:deleted)
        """, {**record, "deleted": 1 if record.get("deleted") else 0})


def update_record_field(db_name, record_id, field, new_value):
    allowed = {"name", "email", "data", "role"}
    if field not in allowed:
        raise ValueError(f"Field '{field}' is not editable.")
    with _connect(db_path(db_name)) as conn:
        conn.execute(f"UPDATE records SET {field}=? WHERE id=?", (new_value, record_id))


def soft_delete_record(db_name, record_id):
    with _connect(db_path(db_name)) as conn:
        conn.execute("UPDATE records SET deleted=1 WHERE id=?", (record_id,))


def load_all_records(db_name):
    with _connect(db_path(db_name)) as conn:
        rows = conn.execute("SELECT * FROM records WHERE deleted=0 ORDER BY created_at ASC").fetchall()
    return [_row_dict(r) for r in rows]


def _row_dict(row):
    d = dict(row)
    d["deleted"] = bool(d.get("deleted", 0))
    return d


# ── History ───────────────────────────────────────────────

def save_history(db_name, record_id, field, old_value, new_value, modified_by, timestamp):
    with _connect(db_path(db_name)) as conn:
        conn.execute("""
            INSERT INTO history(record_id,field,old_value,new_value,modified_by,timestamp)
            VALUES(?,?,?,?,?,?)
        """, (record_id, field, old_value, new_value, modified_by, timestamp))


def load_history(db_name, record_id):
    with _connect(db_path(db_name)) as conn:
        rows = conn.execute("""
            SELECT record_id,field,old_value,new_value,modified_by,timestamp
            FROM history WHERE record_id=? ORDER BY id DESC
        """, (record_id,)).fetchall()
    return [dict(r) for r in rows]


def load_all_history(db_name):
    with _connect(db_path(db_name)) as conn:
        rows = conn.execute("""
            SELECT record_id,field,old_value,new_value,modified_by,timestamp
            FROM history ORDER BY id ASC
        """).fetchall()
    return [dict(r) for r in rows]


# ── Attachments ───────────────────────────────────────────

def save_attachment(db_name, att):
    with _connect(db_path(db_name)) as conn:
        conn.execute("""
            INSERT INTO attachments(id,record_id,filename,stored_name,file_type,file_size,
                                    file_hash,uploaded_by,uploaded_at,version,parent_id)
            VALUES(:id,:record_id,:filename,:stored_name,:file_type,:file_size,
                   :file_hash,:uploaded_by,:uploaded_at,:version,:parent_id)
        """, att)


def get_attachments(db_name, record_id):
    with _connect(db_path(db_name)) as conn:
        rows = conn.execute("""
            SELECT * FROM attachments WHERE record_id=? ORDER BY version DESC
        """, (record_id,)).fetchall()
    return [dict(r) for r in rows]


def get_attachment_by_id(db_name, att_id):
    with _connect(db_path(db_name)) as conn:
        row = conn.execute("SELECT * FROM attachments WHERE id=?", (att_id,)).fetchone()
    return dict(row) if row else None


def find_attachment_by_hash(db_name, record_id, file_hash):
    """Check if a file with same hash was previously uploaded to this record."""
    with _connect(db_path(db_name)) as conn:
        row = conn.execute(
            "SELECT * FROM attachments WHERE record_id=? AND file_hash=? ORDER BY version DESC LIMIT 1",
            (record_id, file_hash)
        ).fetchone()
    return dict(row) if row else None


def find_attachment_by_name(db_name, record_id, filename):
    """Find previous versions of a file with the same name."""
    with _connect(db_path(db_name)) as conn:
        rows = conn.execute(
            "SELECT * FROM attachments WHERE record_id=? AND filename=? ORDER BY version DESC",
            (record_id, filename)
        ).fetchall()
    return [dict(r) for r in rows]


def get_attachment_version_history(db_name, att_id):
    """Get all versions of a file (by tracing parent chain)."""
    versions = []
    current_id = att_id
    with _connect(db_path(db_name)) as conn:
        # Get the root (original) version
        root = conn.execute(
            "SELECT * FROM attachments WHERE id=?", (att_id,)
        ).fetchone()
        if not root:
            return []
        # Find all attachments with same filename + record_id
        rows = conn.execute(
            "SELECT * FROM attachments WHERE record_id=? AND filename=? ORDER BY version ASC",
            (root["record_id"], root["filename"])
        ).fetchall()
    return [dict(r) for r in rows]


# ── Permission Requests ───────────────────────────────────

def create_permission_request(requester, admin, permission, reason=""):
    with _connect(USERS_DB) as conn:
        conn.execute(
            "INSERT INTO permission_requests(requester,admin,permission,reason) VALUES(?,?,?,?)",
            (requester, admin, permission, reason)
        )
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_permission_requests_for_admin(admin):
    with _connect(USERS_DB) as conn:
        rows = conn.execute(
            "SELECT * FROM permission_requests WHERE admin=? ORDER BY created_at DESC",
            (admin,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_permission_requests_for_user(requester):
    with _connect(USERS_DB) as conn:
        rows = conn.execute(
            "SELECT * FROM permission_requests WHERE requester=? ORDER BY created_at DESC",
            (requester,)
        ).fetchall()
    return [dict(r) for r in rows]


def resolve_permission_request(req_id, status, resolved_by):
    from datetime import datetime
    with _connect(USERS_DB) as conn:
        conn.execute(
            "UPDATE permission_requests SET status=?, resolved_at=?, resolved_by=? WHERE id=?",
            (status, datetime.utcnow().isoformat(), resolved_by, req_id)
        )


def get_children_of_admin(admin_username):
    """Return all users created by this admin."""
    with _connect(USERS_DB) as conn:
        rows = conn.execute(
            "SELECT username,role,full_name,email,active,created_at,created_by FROM users WHERE created_by=?",
            (admin_username,)
        ).fetchall()
    return [dict(r) for r in rows]


def update_user_role(username, new_role):
    with _connect(USERS_DB) as conn:
        conn.execute("UPDATE users SET role=? WHERE username=?", (new_role, username))


def get_pending_request_count_for_admin(admin):
    with _connect(USERS_DB) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM permission_requests WHERE admin=? AND status='pending'",
            (admin,)
        ).fetchone()[0]
    return count