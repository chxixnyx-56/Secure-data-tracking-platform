# ============================================================
# app.py — SecureTrack v2
# Multi-DB + File uploads + Sign-up + Modification detection
# Run: pip install flask werkzeug && python app.py
# ============================================================

from flask import (Flask, render_template, request, redirect,
                   url_for, session, jsonify, send_file)
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from platform_engine import SecureDataPlatform, validate_username, validate_email, validate_password

app = Flask(__name__)
app.secret_key = "securetrack_v2_2026"
platform = SecureDataPlatform()


# ─── Helpers ─────────────────────────────────────────────
def logged_in():
    return "username" in session

def me():
    return session.get("username")

def guard():
    if not logged_in():
        return redirect(url_for("login"))
    return None

def api_guard():
    if not logged_in():
        return jsonify({"ok": False, "msg": "Not logged in"}), 401
    return None

def current_db():
    return session.get("current_db", platform.list_databases()[0])


# ─── Auth Pages ──────────────────────────────────────────
@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if logged_in():
        return redirect(url_for("dashboard"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        ok, user = platform.login(username, password)
        if ok:
            session["username"] = user["username"]
            session["role"]     = user["role"]
            session["fullname"] = user.get("full_name", username)
            session["current_db"] = platform.list_databases()[0]
            return redirect(url_for("dashboard"))
        error = "Invalid username or password."
    return render_template("login.html", error=error)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if logged_in():
        return redirect(url_for("dashboard"))
    error = None
    success = None
    if request.method == "POST":
        username  = request.form.get("username", "").strip()
        password  = request.form.get("password", "").strip()
        confirm   = request.form.get("confirm", "").strip()
        full_name = request.form.get("full_name", "").strip()
        email     = request.form.get("email", "").strip()

        ok_u, msg_u = validate_username(username)
        ok_e, msg_e = validate_email(email)
        ok_p, msg_p = validate_password(password)

        if not ok_u:
            error = msg_u
        elif not ok_e:
            error = msg_e
        elif not ok_p:
            error = msg_p
        elif password != confirm:
            error = "Passwords do not match."
        else:
            ok, msg = platform.rbac.register(username, password, "viewer", full_name, email)
            if ok:
                success = "Account created! You can now sign in."
            else:
                error = msg
    return render_template("signup.html", error=error, success=success)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ─── Page Routes ─────────────────────────────────────────
@app.route("/dashboard")
def dashboard():
    r = guard()
    if r: return r
    perms = platform.rbac.get_permissions(me())
    stats = platform.stats(current_db())
    recent = list(reversed(platform.get_records(me(), current_db())))[:5]
    dbs = platform.list_databases()
    return render_template("dashboard.html",
        user=me(), role=session.get("role"),
        fullname=session.get("fullname"),
        stats=stats, recent=recent, permissions=perms,
        databases=dbs, current_db=current_db())


@app.route("/switch_db/<db_name>")
def switch_db(db_name):
    r = guard()
    if r: return r
    if db_name in platform.list_databases():
        session["current_db"] = db_name
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/records")
def records():
    r = guard()
    if r: return r
    perms = platform.rbac.get_permissions(me())
    dbs = platform.list_databases()
    return render_template("records.html",
        user=me(), role=session.get("role"),
        fullname=session.get("fullname"), permissions=perms,
        databases=dbs, current_db=current_db())


@app.route("/history")
def history():
    r = guard()
    if r: return r
    perms = platform.rbac.get_permissions(me())
    all_records = platform.get_records(me(), current_db())
    dbs = platform.list_databases()
    return render_template("history.html",
        user=me(), role=session.get("role"),
        fullname=session.get("fullname"),
        permissions=perms, all_records=all_records,
        databases=dbs, current_db=current_db())


@app.route("/users")
def users():
    r = guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return redirect(url_for("dashboard"))
    perms = platform.rbac.get_permissions(me())
    all_users = platform.rbac.all_users()
    dbs = platform.list_databases()
    return render_template("users.html",
        user=me(), role=session.get("role"),
        fullname=session.get("fullname"),
        permissions=perms, all_users=all_users,
        databases=dbs, current_db=current_db())


# ─── API: Databases ──────────────────────────────────────
@app.route("/api/databases", methods=["GET"])
def api_list_databases():
    r = api_guard()
    if r: return r
    return jsonify({"ok": True, "databases": platform.list_databases()})


@app.route("/api/databases", methods=["POST"])
def api_create_database():
    r = api_guard()
    if r: return r
    body = request.get_json()
    name = (body.get("name", "") or "").strip()
    if not name:
        return jsonify({"ok": False, "msg": "Database name required."}), 400
    try:
        safe = platform.create_db(me(), name)
        return jsonify({"ok": True, "msg": f"Database '{safe}' created!", "name": safe})
    except (PermissionError, ValueError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/databases/<db_name>", methods=["DELETE"])
def api_delete_database(db_name):
    r = api_guard()
    if r: return r
    try:
        platform.delete_db(me(), db_name)
        if session.get("current_db") == db_name:
            session["current_db"] = platform.list_databases()[0]
        return jsonify({"ok": True, "msg": f"Database '{db_name}' deleted."})
    except (PermissionError, ValueError, KeyError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


# ─── API: Records ─────────────────────────────────────────
@app.route("/api/records", methods=["GET"])
def api_records():
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    q = request.args.get("q", "").strip()
    try:
        data = platform.search_records(me(), db_name, q) if q else platform.get_records(me(), db_name)
        return jsonify({"ok": True, "records": data})
    except PermissionError as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/records", methods=["POST"])
def api_create_record():
    r = api_guard()
    if r: return r
    body = request.get_json()
    db_name = (body.get("db") or current_db())
    name  = (body.get("name", "") or "").strip()
    email = (body.get("email", "") or "").strip()
    data  = (body.get("data", "") or "").strip()
    if not name or not email:
        return jsonify({"ok": False, "msg": "Name and email are required."}), 400
    ok_e, msg_e = validate_email(email)
    if not ok_e:
        return jsonify({"ok": False, "msg": f"Record email: {msg_e}"}), 400
    try:
        record = platform.create_record(me(), db_name, name, email, data)
        return jsonify({"ok": True, "msg": "Record created!", "record": record})
    except PermissionError as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/records/<record_id>", methods=["PUT"])
def api_update_record(record_id):
    r = api_guard()
    if r: return r
    body  = request.get_json()
    db_name = (body.get("db") or current_db())
    field = (body.get("field", "") or "").strip()
    value = (body.get("value", "") or "").strip()
    if not field or not value:
        return jsonify({"ok": False, "msg": "Field and value required."}), 400
    try:
        result = platform.update_record(me(), db_name, record_id, field, value)
        return jsonify({"ok": True, "msg": "Record updated!", "result": result})
    except (PermissionError, KeyError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/records/<record_id>", methods=["DELETE"])
def api_delete_record(record_id):
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    try:
        platform.delete_record(me(), db_name, record_id)
        return jsonify({"ok": True, "msg": "Record deleted."})
    except (PermissionError, KeyError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/undo", methods=["POST"])
def api_undo():
    r = api_guard()
    if r: return r
    body = request.get_json() or {}
    db_name = body.get("db", current_db())
    try:
        action, msg = platform.undo_last(me(), db_name)
        return jsonify({"ok": bool(action), "msg": msg, "action": action})
    except PermissionError as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/history/<record_id>", methods=["GET"])
def api_history(record_id):
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    try:
        history = platform.get_history(me(), db_name, record_id)
        return jsonify({"ok": True, "history": history})
    except PermissionError as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


# ─── API: File Uploads ────────────────────────────────────
@app.route("/api/records/<record_id>/files", methods=["POST"])
def api_upload_file(record_id):
    r = api_guard()
    if r: return r
    db_name = request.form.get("db", current_db())

    # Validate uploader email if provided (e.g. from form metadata)
    uploader_email = request.form.get("uploader_email", "").strip()
    if uploader_email:
        ok_e, msg_e = validate_email(uploader_email)
        if not ok_e:
            return jsonify({"ok": False, "msg": msg_e}), 400

    if "file" not in request.files:
        return jsonify({"ok": False, "msg": "No file uploaded."}), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify({"ok": False, "msg": "No file selected."}), 400
    try:
        result = platform.upload_file(me(), db_name, record_id, f)
        return jsonify({"ok": True, **result})
    except (PermissionError, ValueError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/records/<record_id>/files", methods=["GET"])
def api_get_files(record_id):
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    try:
        files = platform.get_attachments(me(), db_name, record_id)
        return jsonify({"ok": True, "files": files})
    except PermissionError as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


@app.route("/api/files/<att_id>/download", methods=["GET"])
def api_download_file(att_id):
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    try:
        path, name = platform.get_attachment_file_path(me(), db_name, att_id)
        return send_file(path, as_attachment=True, download_name=name)
    except (PermissionError, KeyError) as e:
        return jsonify({"ok": False, "msg": str(e)}), 403


# ─── API: Users ───────────────────────────────────────────
@app.route("/api/users", methods=["POST"])
def api_add_user():
    r = api_guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return jsonify({"ok": False, "msg": "No permission."}), 403
    body = request.get_json()
    username  = (body.get("username", "") or "").strip()
    password  = (body.get("password", "") or "").strip()
    role      = (body.get("role", "viewer") or "viewer").strip()
    full_name = (body.get("full_name", "") or "").strip()
    email     = (body.get("email", "") or "").strip()

    ok_u, msg_u = validate_username(username)
    if not ok_u:
        return jsonify({"ok": False, "msg": msg_u}), 400
    ok_e, msg_e = validate_email(email)
    if not ok_e:
        return jsonify({"ok": False, "msg": msg_e}), 400
    ok_p, msg_p = validate_password(password)
    if not ok_p:
        return jsonify({"ok": False, "msg": msg_p}), 400

    ok, msg = platform.rbac.register(username, password, role, full_name, email, created_by=me())
    return jsonify({"ok": ok, "msg": msg})


@app.route("/api/stats")
def api_stats():
    r = api_guard()
    if r: return r
    db_name = request.args.get("db", current_db())
    return jsonify({"ok": True, "stats": platform.stats(db_name)})


@app.route("/api/me")
def api_me():
    if not logged_in():
        return jsonify({"ok": False}), 401
    return jsonify({
        "ok": True,
        "username": me(),
        "role": session.get("role"),
        "fullname": session.get("fullname"),
        "permissions": platform.rbac.get_permissions(me()),
        "current_db": current_db(),
    })


import database as db_module

# ─── API: Permission Requests ─────────────────────────────

@app.route("/api/my_admin")
def api_my_admin():
    r = api_guard()
    if r: return r
    admin_username = platform.rbac.get_parent_admin(me())
    if not admin_username:
        return jsonify({"ok": True, "admin": None})
    admin = platform.rbac.get_user(admin_username)
    return jsonify({"ok": True, "admin": admin})


@app.route("/api/permission_requests", methods=["POST"])
def api_create_permission_request():
    r = api_guard()
    if r: return r
    body = request.get_json()
    permission = (body.get("permission", "") or "").strip()
    reason = (body.get("reason", "") or "").strip()

    admin_username = platform.rbac.get_parent_admin(me())
    if not admin_username:
        return jsonify({"ok": False, "msg": "You have no parent admin to request from."}), 400

    from rbac import ALL_GRANTABLE_PERMISSIONS
    if permission not in ALL_GRANTABLE_PERMISSIONS:
        return jsonify({"ok": False, "msg": f"Invalid permission '{permission}'."}), 400

    # Check if already has this permission
    if platform.rbac.has_permission(me(), permission):
        return jsonify({"ok": False, "msg": "You already have this permission."}), 400

    # Check for existing pending request
    existing = db_module.get_permission_requests_for_user(me())
    for req in existing:
        if req["permission"] == permission and req["status"] == "pending":
            return jsonify({"ok": False, "msg": "You already have a pending request for this permission."}), 400

    db_module.create_permission_request(me(), admin_username, permission, reason)
    return jsonify({"ok": True, "msg": f"Permission request for '{permission}' sent to {admin_username}."})


@app.route("/api/permission_requests/mine")
def api_my_requests():
    r = api_guard()
    if r: return r
    reqs = db_module.get_permission_requests_for_user(me())
    return jsonify({"ok": True, "requests": reqs})


@app.route("/api/permission_requests/incoming")
def api_incoming_requests():
    r = api_guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return jsonify({"ok": False, "msg": "No permission."}), 403
    reqs = db_module.get_permission_requests_for_admin(me())
    return jsonify({"ok": True, "requests": reqs})


@app.route("/api/permission_requests/<int:req_id>/resolve", methods=["POST"])
def api_resolve_permission_request(req_id):
    r = api_guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return jsonify({"ok": False, "msg": "No permission."}), 403

    body = request.get_json()
    action = (body.get("action", "") or "").strip()  # "approve" or "deny"
    if action not in ("approve", "deny"):
        return jsonify({"ok": False, "msg": "Action must be 'approve' or 'deny'."}), 400

    # Get the request
    incoming = db_module.get_permission_requests_for_admin(me())
    req = next((x for x in incoming if x["id"] == req_id), None)
    if not req:
        return jsonify({"ok": False, "msg": "Request not found or not yours."}), 404
    if req["status"] != "pending":
        return jsonify({"ok": False, "msg": "Request already resolved."}), 400

    status = "approved" if action == "approve" else "denied"
    db_module.resolve_permission_request(req_id, status, me())

    if action == "approve":
        platform.rbac.grant_extra_permission(req["requester"], req["permission"])
        return jsonify({"ok": True, "msg": f"Granted '{req['permission']}' to {req['requester']}."})
    else:
        return jsonify({"ok": True, "msg": f"Denied '{req['permission']}' request from {req['requester']}."})


@app.route("/api/children")
def api_children():
    r = api_guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return jsonify({"ok": False, "msg": "No permission."}), 403
    children = platform.rbac.get_children(me())
    return jsonify({"ok": True, "children": children})


@app.route("/api/pending_count")
def api_pending_count():
    r = api_guard()
    if r: return r
    if not platform.rbac.has_permission(me(), "manage_users"):
        return jsonify({"ok": True, "count": 0})
    count = platform.rbac.pending_request_count(me())
    return jsonify({"ok": True, "count": count})


if __name__ == "__main__":
    print("=" * 55)
    print("  SecureTrack v2 — http://localhost:5000")
    print("  Sign in: admin / admin123")
    print("  Sign up: /signup")
    print("=" * 55)
    app.run(debug=True, port=5000)