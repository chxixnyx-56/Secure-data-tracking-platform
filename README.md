# SecureTrack v2 — User Guide

A multi-user secure data platform with role-based access control, permission requests, and record management.

---

## Getting Started

### Requirements
- Python 3.8 or higher
- pip

### Installation

1. Extract the zip and open a terminal inside the `backend/` folder.

2. Install dependencies:
   ```bash
   pip install flask werkzeug
   ```

3. Start the server:
   ```bash
   python app.py
   ```

4. Open your browser and go to:
   ```
   http://localhost:5000
   ```

> **Note:** Do not run multiple instances at the same time. If you see a port error, make sure nothing else is using port 5000.

---

## Default Accounts

| Username | Password   | Role   |
|----------|------------|--------|
| admin    | admin123   | Admin  |
| editor1  | editor123  | Editor |
| viewer1  | viewer123  | Viewer |

> Change these passwords after first login for security.

---

## Roles & Permissions

Each user has a role that determines what they can do by default.

| Permission        | Admin | Editor | Viewer |
|-------------------|:-----:|:------:|:------:|
| read              | ✅    | ✅     | ✅     |
| create            | ✅    | ✅     | ❌     |
| update            | ✅    | ✅     | ❌     |
| delete            | ✅    | ❌     | ❌     |
| view_history      | ✅    | ✅     | ✅     |
| manage_users      | ✅    | ❌     | ❌     |
| manage_databases  | ✅    | ❌     | ❌     |

Admins can grant extra permissions to individual users beyond their role (see [Permission Management](#permission-management) below).

---

## Pages

### Dashboard
The main screen after login. Shows:
- Record count, database count, registered users, and undo stack stats
- **Request Access** form (for Viewers and Editors) to ask an admin for extra permissions
- **My Request Status** table showing all your pending/approved/denied requests
- Quick action buttons based on your current permissions
- Database switcher

### Records
View, search, create, edit, and delete records depending on your permissions. Each record has:
- Name, Email, Data fields
- File attachments (upload, download, version history)
- Edit history and undo support

### History
A full log of all record changes — who changed what and when.

### Users *(Admin only)*
Manage all user accounts — add new users, manage permissions, or delete users.

---

## Signing Up

New users can self-register at:
```
http://localhost:5000/signup
```
Self-registered accounts are created as **Viewer** by default. An admin can later grant additional permissions.

---

## Permission Management

### As a Viewer or Editor — Requesting Access

1. Go to **Dashboard**
2. In the **Request Access** section, select:
   - **Select Admin** — choose which admin to send the request to
   - **Permission Level** — what permission you need
   - **Reason** — a short explanation
3. Click **Send Request**
4. Track your request status in **My Request Status** below the form

The admin does **not** need to be online — the request is saved and they will see it next time they log in.

### As an Admin — Approving or Denying Requests

1. Log in as admin
2. On the **Dashboard**, scroll to **Incoming Permission Requests**
3. Click **Approve** or **Deny** on each request

Approved permissions take effect immediately — the user does not need to log out.

### As an Admin — Managing Permissions Directly

1. Go to **Users** page
2. Click **🔑 Permissions** next to any user
3. The modal shows:
   - **Base Role Permissions** — what the role gives them (cannot be removed here)
   - **Extra Granted Permissions** — individually granted permissions with a **✕ Revoke** button
   - **Grant New Permission** — dropdown to grant any permission directly without a request

---

## Managing Records

### Adding a Record
Click **＋ Add Record** on the Records page. Fill in Name, Email, and optionally Data and file attachments. Requires `create` permission.

### Editing a Record
Click the **Edit** button on any record row. Change any field and save. Requires `update` permission.

### Deleting a Record
Click **Delete** on any record row. This can be undone using the **Undo** button. Requires `delete` permission.

### File Attachments
Each record supports multiple file attachments. Re-uploading a file with the same name creates a new version — old versions are preserved in history.

### Undo
The platform keeps an undo stack per database. Click **Undo Last Action** on the dashboard or records page to reverse the most recent create, update, or delete.

---

## Managing Databases

Admins can create and delete isolated databases from the dashboard. Each database has its own records and history. Switch between databases using the **DB:** dropdown in the top navigation bar.

---

## Managing Users *(Admin only)*

Go to the **Users** page to:
- **Add User** — create a new account with a chosen role
- **🔑 Permissions** — view, grant, and revoke extra permissions for any user
- **🗑 Delete** — permanently remove a user and their permission history

> The `admin` account and your own account cannot be deleted.

---

## Troubleshooting

**"You have no parent admin to request from"**
You are using an old `users.db`. Stop the server, delete the `users.db` file from the `backend/` folder, and restart. The database will be recreated automatically.

**Permission approved but button still not showing**
The permissions are now persisted to the database — simply refresh the page. You do not need to log out.

**Port already in use**
Another process is using port 5000. Either stop that process or change the port at the bottom of `app.py`:
```python
app.run(debug=True, port=5001)
```

**Server won't start / import errors**
Make sure you are running the command from inside the `backend/` folder, not the root project folder.

---

## File Structure

```
backend/
├── app.py               # Main Flask application & API routes
├── database.py          # SQLite database layer
├── rbac.py              # Role-based access control
├── platform_engine.py   # Core business logic
├── data_structures.py   # Data models
├── users.db             # User accounts & permissions (auto-created)
├── databases/
│   └── default.db       # Default record database
├── uploads/             # Uploaded file attachments
├── templates/           # HTML templates
└── static/
    ├── css/
    └── js/
```

---
