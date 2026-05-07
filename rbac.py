# ============================================================
# rbac.py — SecureTrack v2  (DB-backed, with parent-child & permission requests)
# ============================================================
import database as db

ROLES = {
    "admin":  ["create", "read", "update", "delete", "view_history", "manage_users", "manage_databases"],
    "editor": ["create", "read", "update", "view_history"],
    "viewer": ["read", "view_history"],
}

ALL_GRANTABLE_PERMISSIONS = ["create", "update", "delete", "view_history", "manage_databases"]


class RBACManager:
    def __init__(self):
        db.init_users_db()
        # In-memory store of extra permissions granted to users beyond their role
        self._extra_perms: dict[str, set] = {}

    def register(self, username, password, role, full_name="", email="", created_by=None):
        if role not in ROLES:
            return False, f"Invalid role '{role}'"
        return db.register_user(username, password, role, full_name, email, created_by)

    def authenticate(self, username, password):
        user = db.get_user(username)
        if not user or not user["active"]:
            return False, None
        if user["password"] == password:
            return True, {k: v for k, v in user.items() if k != "password"}
        return False, None

    def get_user(self, username):
        u = db.get_user(username)
        if u:
            return {k: v for k, v in u.items() if k != "password"}
        return None

    def all_users(self):
        return db.all_users()

    def has_permission(self, username, action):
        user = db.get_user(username)
        if not user or not user["active"]:
            return False
        base = set(ROLES.get(user["role"], []))
        extra = self._extra_perms.get(username, set())
        return action in (base | extra)

    def get_permissions(self, username):
        user = db.get_user(username)
        if not user:
            return []
        base = set(ROLES.get(user["role"], []))
        extra = self._extra_perms.get(username, set())
        return sorted(base | extra)

    def grant_extra_permission(self, username, permission):
        """Grant a one-off permission beyond the user's base role."""
        if username not in self._extra_perms:
            self._extra_perms[username] = set()
        self._extra_perms[username].add(permission)

    def revoke_extra_permission(self, username, permission):
        if username in self._extra_perms:
            self._extra_perms[username].discard(permission)

    def get_extra_permissions(self, username):
        return sorted(self._extra_perms.get(username, set()))

    def get_parent_admin(self, username):
        """Return the admin username who created this user, or None."""
        user = db.get_user(username)
        if user:
            return user.get("created_by")
        return None

    def get_children(self, admin_username):
        return db.get_children_of_admin(admin_username)

    def pending_request_count(self, admin_username):
        return db.get_pending_request_count_for_admin(admin_username)