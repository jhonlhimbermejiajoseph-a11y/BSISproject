"""Password hashing, login session, and role permissions."""
import hashlib
import hmac
import os

ROLES = ("BHW", "Check-up", "Admin")

# Sidebar screens each role is allowed to open (the order here is the sidebar order).
PERMISSIONS = {
    "BHW": ["Medicines", "Requests", "Prescriptions", "Residents"],
    "Check-up": ["Check-up", "Medicines"],
    "Admin": ["Reports", "Requests", "Inventory", "Deliveries", "Residents", "Users"],   # monitors, manages and serves the queue
}

_current_user = None


# ---------- passwords ----------
def hash_password(password, salt=None):
    """Return 'salt$hash' using PBKDF2 (never store plain passwords)."""
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 100_000)
    return f"{salt}${digest.hex()}"


def verify_password(password, stored):
    try:
        salt, _ = stored.split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def authenticate(username, password):
    """Return the user dict if the login is correct, otherwise None."""
    from src.utils import database as db   # imported here to avoid a circular import
    user = db.get_user_by_username(username.strip())
    if user and verify_password(password, user["password_hash"]):
        return user
    return None


# ---------- session ----------
def set_user(user):
    global _current_user
    _current_user = user


def current_user():
    return _current_user


def logout():
    set_user(None)


# ---------- permissions ----------
def screens_for_role(role):
    return PERMISSIONS.get(role, [])


def can_access(screen):
    return bool(_current_user) and screen in screens_for_role(_current_user["role"])


def can_serve_requests():
    """Only Admin serves the queue (Serve next, Cancel, Re-check). The BHW can only see the requests."""
    return bool(_current_user) and _current_user["role"] == "Admin"


def can_manage_inventory():
    """Only Admin can add, edit and delete in Inventory. BHW and Check-up can only look."""
    return bool(_current_user) and _current_user["role"] == "Admin"


def is_admin():
    return bool(_current_user) and _current_user["role"] == "Admin"