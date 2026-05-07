# ============================================================
# platform_engine.py — SecureTrack v2
# Multi-database engine with file upload & version detection
# ============================================================

import uuid, os, hashlib, re
from datetime import datetime
from werkzeug.utils import secure_filename

from data_structures import RecordStore, ModificationHistory, UndoStack
from rbac import RBACManager
import database as db


# All file types are accepted; only block truly dangerous server-side executables
BLOCKED_EXTENSIONS = {
    'exe', 'bat', 'cmd', 'sh', 'ps1', 'vbs', 'js', 'msi',
    'com', 'scr', 'pif', 'reg', 'cpl', 'dll', 'sys', 'drv',
}

MAX_FILE_SIZE_MB = 50  # 50 MB per upload


# ─── Validation helpers ───────────────────────────────────────────────────────

USERNAME_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]{2,29}$')

def validate_username(username: str):
    """
    Rules:
    - 3–30 characters
    - Must start with a letter
    - Only letters, digits, underscores allowed
    Returns (ok: bool, message: str)
    """
    if not username:
        return False, "Username is required."
    if len(username) < 3:
        return False, "Username must be at least 3 characters long."
    if len(username) > 30:
        return False, "Username must be 30 characters or fewer."
    if not username[0].isalpha():
        return False, "Username must start with a letter."
    if not USERNAME_RE.match(username):
        return False, "Username may only contain letters, digits, and underscores."
    return True, ""


EMAIL_RE = re.compile(
    r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'
)

def validate_email(email: str):
    """Basic RFC-ish email check."""
    if not email:
        return False, "Email is required."
    if not EMAIL_RE.match(email):
        return False, "Please enter a valid email address (e.g. you@example.com)."
    return True, ""


def validate_password(password: str):
    """
    Rules:
    - At least 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    - At least one special character (!@#$%^&*...)
    Returns (ok: bool, message: str)
    """
    if not password:
        return False, "Password is required."
    errors = []
    if len(password) < 8:
        errors.append("at least 8 characters")
    if not re.search(r'[A-Z]', password):
        errors.append("one uppercase letter")
    if not re.search(r'[a-z]', password):
        errors.append("one lowercase letter")
    if not re.search(r'\d', password):
        errors.append("one digit")
    if not re.search(r'[!@#$%^&*()\-_=+\[\]{};:\'",.<>?/\\|`~]', password):
        errors.append("one special character (!@#$%^&* etc.)")
    if errors:
        return False, "Password must contain " + ", ".join(errors) + "."
    return True, ""


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _hash_file(file_storage):
    """Compute SHA-256 of an uploaded file without consuming it."""
    h = hashlib.sha256()
    file_storage.stream.seek(0)
    for chunk in iter(lambda: file_storage.stream.read(8192), b""):
        h.update(chunk)
    file_storage.stream.seek(0)
    return h.hexdigest()


def _allowed(filename):
    """Accept everything except server-side executables."""
    if "." not in filename:
        return True
    ext = filename.rsplit(".", 1)[1].lower()
    return ext not in BLOCKED_EXTENSIONS


class DatabaseEngine:
    """Manages one logical database (records + history + attachments in one SQLite file)."""

    def __init__(self, db_name):
        self.db_name = db_name
        self.store = RecordStore()
        self.undo_stack = UndoStack()
        self._histories = {}
        db.create_database(db_name)
        self._load()

    def _load(self):
        for record in db.load_all_records(self.db_name):
            self.store.insert(record)
        for h in db.load_all_history(self.db_name):
            rid = h["record_id"]
            if rid not in self._histories:
                self._histories[rid] = ModificationHistory()
            self._histories[rid].add(
                rid, h["field"], h["old_value"],
                h["new_value"], h["modified_by"], h["timestamp"]
            )

    def _history(self, record_id):
        if record_id not in self._histories:
            self._histories[record_id] = ModificationHistory()
        return self._histories[record_id]

    def _add_history(self, record_id, field, old_val, new_val, username, ts):
        self._history(record_id).add(record_id, field, old_val, new_val, username, ts)
        db.save_history(self.db_name, record_id, field, old_val, new_val, username, ts)

    # ── Records ──────────────────────────────────────────
    def create_record(self, username, name, email, data, role="viewer"):
        record = {
            "id": str(uuid.uuid4())[:8],
            "name": name, "email": email, "data": data,
            "role": role, "created_by": username,
            "created_at": _now(), "deleted": False,
        }
        self.store.insert(record)
        db.save_record(self.db_name, record)
        self._add_history(record["id"], "__created__", None, name, username, _now())
        return record

    def get_records(self):
        return self.store.get_all()

    def get_record(self, record_id):
        r = self.store.get_by_id(record_id)
        if not r:
            raise KeyError(f"Record '{record_id}' not found.")
        return r

    def search_records(self, query):
        return self.store.search(query)

    def update_record(self, username, record_id, field, new_value):
        ok, old_value = self.store.update_field(record_id, field, new_value)
        if not ok:
            raise KeyError(f"Record '{record_id}' not found.")
        ts = _now()
        self.undo_stack.push({
            "record_id": record_id, "field": field,
            "old_value": old_value, "new_value": new_value,
            "by": username, "at": ts,
        })
        db.update_record_field(self.db_name, record_id, field, new_value)
        self._add_history(record_id, field, old_value, new_value, username, ts)
        return {"record_id": record_id, "field": field, "old": old_value, "new": new_value}

    def undo_last(self, username):
        action = self.undo_stack.pop()
        if not action:
            return None, "Nothing to undo"
        ts = _now()
        # Handle undo of a record deletion — restore the record
        if action.get("field") == "__deleted__":
            record_id = action["record_id"]
            # Restore in-memory store
            idx = self.store._id_index.get(record_id)
            if idx is not None:
                self.store._records[idx]["deleted"] = False
            # Restore in database
            db.restore_record(self.db_name, record_id)
            self._add_history(record_id, "__restored__", True, False, username, ts)
            return action, "Undo successful: record restored"
        # Handle undo of a field edit
        ok, _ = self.store.update_field(action["record_id"], action["field"], action["old_value"])
        if not ok:
            return None, "Cannot undo: record no longer exists"
        db.update_record_field(self.db_name, action["record_id"], action["field"], action["old_value"])
        self._add_history(
            action["record_id"], action["field"],
            action["new_value"], action["old_value"], username, ts
        )
        return action, "Undo successful"

    def delete_record(self, username, record_id):
        record = self.store.get_by_id(record_id)
        if not record:
            raise KeyError(f"Record '{record_id}' not found.")
        if not self.store.delete(record_id):
            raise KeyError(f"Record '{record_id}' not found.")
        # Push to undo stack so deletion can be reversed
        self.undo_stack.push({
            "record_id": record_id,
            "field": "__deleted__",
            "old_value": False,
            "new_value": True,
            "by": username,
            "at": _now(),
            "snapshot": record,
        })
        db.soft_delete_record(self.db_name, record_id)
        self._add_history(record_id, "__deleted__", False, True, username, _now())
        return True

    def get_history(self, record_id):
        return self._history(record_id).get_all()

    def stats(self):
        return {
            "total_records": self.store.count(),
            "undo_stack_depth": self.undo_stack.size(),
        }

    # ── File Attachments ─────────────────────────────────
    def upload_file(self, username, record_id, file_storage):
        """
        Upload a file to a record.
        - Detects if same filename was uploaded before → creates new version
        - Detects if identical content (same hash) → flags as duplicate
        - Returns dict with upload info + modification detection result
        """
        if not _allowed(file_storage.filename):
            blocked = ', '.join(sorted(BLOCKED_EXTENSIONS))
            raise ValueError(f"Executable/script files are not allowed ({blocked}).")

        filename = secure_filename(file_storage.filename)
        file_hash = _hash_file(file_storage)
        file_storage.stream.seek(0)
        content = file_storage.stream.read()
        file_size = len(content)

        # Check file size limit
        if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            raise ValueError(f"File too large. Maximum size is {MAX_FILE_SIZE_MB} MB.")

        ext = filename.rsplit(".", 1)[1].lower() if "." in filename else "bin"

        # Check for same hash (exact duplicate)
        existing_hash = db.find_attachment_by_hash(self.db_name, record_id, file_hash)
        if existing_hash:
            return {
                "status": "duplicate",
                "message": f"This exact file was already uploaded (version {existing_hash['version']}) — no changes detected.",
                "existing": dict(existing_hash),
            }

        # Check for same filename (modified re-upload)
        prev_versions = db.find_attachment_by_name(self.db_name, record_id, filename)
        is_modification = len(prev_versions) > 0
        new_version = (prev_versions[0]["version"] + 1) if is_modification else 1
        parent_id = prev_versions[0]["id"] if is_modification else None

        # Store the file on disk
        att_id = str(uuid.uuid4())[:12]
        stored_name = f"{att_id}_{filename}"
        dest = os.path.join(db.UPLOAD_DIR, stored_name)
        with open(dest, "wb") as f:
            f.write(content)

        att = {
            "id": att_id, "record_id": record_id,
            "filename": filename, "stored_name": stored_name,
            "file_type": ext, "file_size": file_size,
            "file_hash": file_hash, "uploaded_by": username,
            "uploaded_at": _now(), "version": new_version,
            "parent_id": parent_id,
        }
        db.save_attachment(self.db_name, att)

        # Write to modification history
        if is_modification:
            self._add_history(
                record_id,
                f"file_modified:{filename}",
                f"v{prev_versions[0]['version']} ({prev_versions[0]['file_hash'][:10]}...)",
                f"v{new_version} ({file_hash[:10]}...)",
                username, _now()
            )
            return {
                "status": "modified",
                "message": f"Modified file detected! New version v{new_version} saved.",
                "attachment": att,
                "previous_version": prev_versions[0],
            }
        else:
            self._add_history(record_id, f"file_added:{filename}", None, att_id, username, _now())
            return {
                "status": "new",
                "message": "File uploaded successfully.",
                "attachment": att,
            }

    def get_attachments(self, record_id):
        return db.get_attachments(self.db_name, record_id)

    def get_attachment_versions(self, record_id, filename):
        return db.find_attachment_by_name(self.db_name, record_id, filename)


class SecureDataPlatform:
    """
    Top-level engine. Manages multiple DatabaseEngines (one per DB name).
    """

    def __init__(self):
        self.rbac = RBACManager()
        self._engines = {}  # db_name -> DatabaseEngine

        # Load all existing databases
        for name in db.list_databases():
            self._engines[name] = DatabaseEngine(name)

        # Ensure a default DB exists
        if not self._engines:
            self._engines["default"] = DatabaseEngine("default")

    def _require(self, username, action):
        if not self.rbac.has_permission(username, action):
            raise PermissionError(f"User '{username}' lacks '{action}' permission.")

    def _engine(self, db_name):
        if db_name not in self._engines:
            # Fall back to default instead of crashing (e.g. stale session)
            if "default" in self._engines:
                return self._engines["default"]
            raise KeyError(f"Database '{db_name}' not found.")
        return self._engines[db_name]

    # ── Database Management ───────────────────────────────
    def list_databases(self):
        return list(self._engines.keys())

    def create_db(self, username, db_name):
        self._require(username, "manage_databases")
        safe = "".join(c for c in db_name if c.isalnum() or c in "-_")
        if not safe:
            raise ValueError("Invalid database name.")
        if safe in self._engines:
            raise ValueError(f"Database '{safe}' already exists.")
        self._engines[safe] = DatabaseEngine(safe)
        return safe

    def delete_db(self, username, db_name):
        self._require(username, "manage_databases")
        if db_name == "default":
            raise ValueError("Cannot delete the default database.")
        if db_name not in self._engines:
            raise KeyError(f"Database '{db_name}' not found.")
        del self._engines[db_name]
        db.delete_database(db_name)
        return True

    # ── Auth ──────────────────────────────────────────────
    def login(self, username, password):
        ok, user = self.rbac.authenticate(username, password)
        return (True, user) if ok else (False, "Invalid credentials")

    # ── Delegated Record ops ──────────────────────────────
    def create_record(self, username, db_name, name, email, data, role="viewer"):
        self._require(username, "create")
        return self._engine(db_name).create_record(username, name, email, data, role)

    def get_records(self, username, db_name):
        self._require(username, "read")
        return self._engine(db_name).get_records()

    def search_records(self, username, db_name, query):
        self._require(username, "read")
        return self._engine(db_name).search_records(query)

    def update_record(self, username, db_name, record_id, field, new_value):
        self._require(username, "update")
        return self._engine(db_name).update_record(username, record_id, field, new_value)

    def undo_last(self, username, db_name):
        self._require(username, "update")
        return self._engine(db_name).undo_last(username)

    def delete_record(self, username, db_name, record_id):
        self._require(username, "delete")
        return self._engine(db_name).delete_record(username, record_id)

    def get_history(self, username, db_name, record_id):
        self._require(username, "view_history")
        return self._engine(db_name).get_history(record_id)

    def upload_file(self, username, db_name, record_id, file_storage):
        self._require(username, "create")
        return self._engine(db_name).upload_file(username, record_id, file_storage)

    def get_attachments(self, username, db_name, record_id):
        self._require(username, "read")
        return self._engine(db_name).get_attachments(record_id)

    def get_attachment_file_path(self, username, db_name, att_id):
        self._require(username, "read")
        att = db.get_attachment_by_id(db.db_path(db_name), att_id)
        # Re-query properly
        import sqlite3
        from database import _connect, db_path as _dbp
        with _connect(_dbp(db_name)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM attachments WHERE id=?", (att_id,)).fetchone()
        if not row:
            raise KeyError("Attachment not found")
        att = dict(row)
        return os.path.join(db.UPLOAD_DIR, att["stored_name"]), att["filename"]

    def stats(self, db_name=None):
        if db_name:
            e = self._engines.get(db_name)
            s = e.stats() if e else {}
        else:
            total = sum(e.stats()["total_records"] for e in self._engines.values())
            undo  = sum(e.stats()["undo_stack_depth"] for e in self._engines.values())
            s = {"total_records": total, "undo_stack_depth": undo}
        s["registered_users"] = len(self.rbac.all_users())
        s["total_databases"] = len(self._engines)
        return s
