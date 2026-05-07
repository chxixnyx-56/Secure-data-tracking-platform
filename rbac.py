# ============================================================
# rbac.py — SecureTrack v2  (DB-backed)
# ============================================================
import database as db

ROLES = {
    "admin":  ["create", "read", "update", "delete", "view_history", "manage_users", "manage_databases"],
    "editor": ["create", "read", "update", "view_history"],
    "viewer": ["read", "view_history"],
}


class RBACManager:
    def __init__(self):
        db.init_users_db()
        self._extra_perms = {}  # username -> set of extra granted permissions

    def register(self, username, password, role, full_name="", email="", created_by=""):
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
        if action in ROLES.get(user["role"], []):
            return True
        # Check DB-persisted extra permissions (survives server restarts/logouts)
        if action in db.get_user_extra_permissions(username):
            return True
        # Also check in-memory extra permissions
        return action in self._extra_perms.get(username, set())

    def get_permissions(self, username):
        user = db.get_user(username)
        if not user:
            return []
        base = list(ROLES.get(user["role"], []))
        # Merge in DB-persisted extra permissions
        extra = db.get_user_extra_permissions(username)
        # Merge in-memory extra permissions
        extra |= self._extra_perms.get(username, set())
        return list(set(base) | extra)
    # rbac.py — Add this method to the RBACManager class

    def delete_user(self, username):
        """
        Delete user record from the database and clear their 
        in-memory extra permissions.
        """
        # Call the database function you just created
        ok, msg = db.delete_user(username)
        
        # If database deletion is successful, clear in-memory extra permissions
        if ok and username in self._extra_perms:
            del self._extra_perms[username]
            
        return ok, msg
    # rbac.py — Add within the RBACManager class if not already present

    def grant_extra_permission(self, username, permission, granted_by="admin"):
        """Grants an additional permission - persisted to DB so it survives logout."""
        if username not in self._extra_perms:
            self._extra_perms[username] = set()
        self._extra_perms[username].add(permission)
        # Also persist to database so it works after logout/login
        db.grant_user_permission(username, permission, granted_by)

    def get_parent_admin(self, username):
        """Retrieves the username of the admin who registered this user."""
        user = db.get_user(username)
        return user.get("created_by") if user else None