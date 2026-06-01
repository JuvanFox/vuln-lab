#!/usr/bin/env python3
"""
INTENTIONALLY VULNERABLE WEB APPLICATION v2 - ADVANCED PENTESTING LAB
DO NOT DEPLOY IN PRODUCTION!

Contains 20+ intentional vulnerabilities for security testing practice.
"""

import os
import subprocess
import sqlite3
import hashlib
import urllib.request
import urllib.parse
import lxml.etree
import json
import time
import threading
import hmac
import base64
import uuid
import shutil
import html as html_lib

from flask import (
    Flask, request, render_template, render_template_string,
    redirect, url_for, session, make_response, jsonify, send_file, abort
)
from functools import wraps

app = Flask(__name__)
app.secret_key = "super_secret_key_12345"  # VULN: Weak hardcoded secret key
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10MB upload limit

# CORS misconfiguration - VULN: Allows all origins
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Admin-Token'
    return response

# =====================
# DATABASE SETUP
# =====================
DB_PATH = "/tmp/vulnapp.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            email TEXT DEFAULT '',
            api_key TEXT DEFAULT ''
        )
    """)
    # Comments table (for stored XSS)
    c.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            comment TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Messages table (for CSRF)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user TEXT NOT NULL,
            to_user TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Transfers table (for race condition)
    c.execute("""
        CREATE TABLE IF NOT EXISTS transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            amount REAL NOT NULL,
            target_account TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Accounts table (for race condition)
    c.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            balance REAL DEFAULT 1000.0
        )
    """)
    # Products table (for IDOR / mass assignment)
    c.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            owner TEXT DEFAULT 'admin'
        )
    """)
    # Tickets table (support tickets - mass assignment)
    c.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT DEFAULT 'low',
            status TEXT DEFAULT 'open'
        )
    """)

    # Insert default users (plaintext passwords)
    users = [
        ("admin", "admin123", "admin", "admin@vulnlab.com", "sk-admin-123456"),
        ("user", "password", "user", "user@vulnlab.com", "sk-user-789012"),
        ("test", "test", "user", "test@vulnlab.com", "sk-test-345678"),
        ("developer", "devpass123", "user", "dev@vulnlab.com", "sk-dev-901234"),
        ("backup_ops", "backup2024", "backup", "backup@vulnlab.com", "sk-backup-567890"),
    ]
    for u, p, r, e, k in users:
        try:
            c.execute("INSERT INTO users (username, password, role, email, api_key) VALUES (?, ?, ?, ?, ?)", (u, p, r, e, k))
        except sqlite3.IntegrityError:
            pass

    # Insert default accounts
    for u, _, _, _, _ in users:
        try:
            c.execute("INSERT INTO accounts (username, balance) VALUES (?, ?)", (u, 1000.0))
        except sqlite3.IntegrityError:
            pass

    # Insert sample comments (stored XSS targets)
    sample_comments = [
        ("admin", "Welcome to the guestbook!"),
        ("user", "Great app, very secure!"),
        ("test", "I love this platform"),
    ]
    for u, c_text in sample_comments:
        c.execute("INSERT INTO comments (username, comment) VALUES (?, ?)", (u, c_text))

    # Insert sample products
    products = [
        ("Laptop", 999.99, "admin"),
        ("Mouse", 29.99, "admin"),
        ("Keyboard", 89.99, "user"),
    ]
    for n, p, o in products:
        try:
            c.execute("INSERT INTO products (name, price, owner) VALUES (?, ?, ?)", (n, p, o))
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    conn.close()

init_db()

# =====================
# WEAK JWT IMPLEMENTATION (VULN)
# =====================
JWT_SECRET = "weak_jwt_secret_123"  # VULN: Hardcoded weak JWT secret

def b64url_encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()

def b64url_decode(data):
    padding = 4 - len(data) % 4
    if padding != 4:
        data += '=' * padding
    return base64.urlsafe_b64decode(data)

def create_jwt(payload):
    header = b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload_enc = b64url_encode(json.dumps(payload).encode())
    sig = hmac.new(JWT_SECRET.encode(), f"{header}.{payload_enc}".encode(), hashlib.sha256).digest()
    sig_enc = b64url_encode(sig)
    return f"{header}.{payload_enc}.{sig_enc}"

def verify_jwt(token):
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None
        header, payload_enc, sig_enc = parts
        expected_sig = hmac.new(JWT_SECRET.encode(), f"{header}.{payload_enc}".encode(), hashlib.sha256).digest()
        if b64url_encode(expected_sig) != sig_enc:
            return None
        return json.loads(b64url_decode(payload_enc))
    except Exception:
        return None

# =====================
# SQL HELPER - VULNERABLE
# =====================
def get_user_sql_vulnerable(username, password):
    """VULN: SQL injection via string concatenation"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    query = f"SELECT id, username, role FROM users WHERE username = '{username}' AND password = '{password}'"
    c.execute(query)
    user = c.fetchone()
    conn.close()
    return user

def query_db_vulnerable(query, params=None):
    """VULN: Raw query execution for blind SQLi"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if params:
        query = query % params
    try:
        c.execute(query)
        results = c.fetchall()
        conn.close()
        return results
    except Exception:
        conn.close()
        return None

# =====================
# AUTH DECORATOR
# =====================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

# =====================
# ROUTES - PUBLIC
# =====================

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/robots.txt")
def robots():
    return (
        "User-agent: *\n"
        "Disallow: /admin_panel\n"
        "Disallow: /.secret/\n"
        "Disallow: /backup/\n"
        "Disallow: /app.py.bak\n"
        "Disallow: /config.php.bak\n"
        "Disallow: /uploads/\n"
        "Disallow: /debug\n"
        "Disallow: /var/www/handbook_key.txt\n"
        "Disallow: /var/www/flag.txt\n"
        "Disallow: /var/www/.secret/flag.txt\n"
        "Disallow: /var/backups/flag.txt\n"
        "\n"
        "# 💡 Tip: The Handbook Key file is at /var/www/handbook_key.txt\n"
        "# Use LFI or path traversal to read it!\n"
        "# 💡 Explore /var/www/ and /var/backups/ for more flags!\n"
    )

# =====================
# VULN 1: SQL Injection (Login)
# =====================
@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = get_user_sql_vulnerable(username, password)
        if user:
            session["user_id"] = user[0]
            session["username"] = user[1]
            session["role"] = user[2]
            return redirect(url_for("dashboard"))
        else:
            error = "Invalid credentials"
    return render_template("login.html", error=error)

@app.route("/dashboard")
@login_required
def dashboard():
    user_info = get_user_level_and_points(session["user_id"])
    return render_template("dashboard.html",
                         username=session["username"],
                         role=session["role"],
                         game=user_info)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# =====================
# VULN 2: Blind SQL Injection (Search Users - Time/Boolean Based)
# =====================
@app.route("/search_users")
@login_required
def search_users():
    q = request.args.get("q", "")
    results = []
    if q:
        sql = f"SELECT id, username, role FROM users WHERE username LIKE '%{q}%'"
        # VULN: Blind SQL injection possible
        try:
            res = query_db_vulnerable(sql)
            if res:
                results = res
        except:
            pass
    return render_template("search_users.html", query=q, results=results)

# =====================
# VULN 3: Command Injection (Ping)
# =====================
@app.route("/ping", methods=["GET", "POST"])
@login_required
def ping():
    output = ""
    if request.method == "POST":
        target = request.form.get("target", "")
        cmd = f"ping -c 3 {target}"  # VULN: Command injection
        try:
            output = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT, timeout=10)
            output = output.decode("utf-8")
        except subprocess.TimeoutExpired:
            output = "Command timed out"
        except subprocess.CalledProcessError as e:
            output = e.output.decode("utf-8")
        except Exception as e:
            output = str(e)
    return render_template("ping.html", output=output)

# =====================
# VULN 4: Local File Inclusion (LFI)
# =====================
@app.route("/readfile")
@login_required
def readfile():
    file_path = request.args.get("file", "")
    content = ""
    try:
        with open(file_path, "r") as f:  # VULN: LFI - no path validation
            content = f.read()
    except Exception as e:
        content = f"Error: {e}"
    return render_template("readfile.html", content=content, file=file_path)

# =====================
# VULN 5: IDOR - User Profiles
# =====================
@app.route("/user/profile")
@login_required
def user_profile():
    user_id = request.args.get("id")
    if not user_id:
        return "User ID required", 400
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, role, email FROM users WHERE id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    if user:
        return render_template("profile.html", user=user)
    return "User not found", 404

# =====================
# VULN 6: IDOR - View Any Product / Edit Product
# =====================
@app.route("/products")
@login_required
def list_products():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, name, price, owner FROM products")
    products = c.fetchall()
    conn.close()
    return render_template("products.html", products=products)

@app.route("/products/<int:pid>")
@login_required
def view_product(pid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, name, price, owner FROM products WHERE id = ?", (pid,))
    product = c.fetchone()
    conn.close()
    if product:
        return render_template("product_detail.html", product=product)
    return "Product not found", 404

@app.route("/products/<int:pid>/edit", methods=["GET", "POST"])
@login_required
def edit_product(pid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, name, price, owner FROM products WHERE id = ?", (pid,))
    product = c.fetchone()
    conn.close()

    if not product:
        return "Product not found", 404

    if request.method == "POST":
        name = request.form.get("name", product[1])
        price = request.form.get("price", product[2])
        # VULN: No authorization check - any user can edit any product
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE products SET name = ?, price = ? WHERE id = ?", (name, price, pid))
        conn.commit()
        conn.close()
        return redirect(url_for("view_product", pid=pid))

    return render_template("edit_product.html", product=product)

# =====================
# VULN 7: Reflected XSS (Search)
# =====================
@app.route("/search")
def search_page():
    query = request.args.get("q", "")
    results = []
    if query:
        results = [f"Result for: {query}", "Sample result 1", "Sample result 2"]
    return render_template("search.html", query=query, results=results)

# =====================
# VULN 8: Stored XSS (Guestbook)
# =====================
@app.route("/guestbook", methods=["GET", "POST"])
def guestbook():
    if request.method == "POST":
        username = request.form.get("username", "anonymous")
        comment = request.form.get("comment", "")
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        # VULN: No sanitization - stored XSS
        c.execute("INSERT INTO comments (username, comment) VALUES (?, ?)", (username, comment))
        conn.commit()
        conn.close()

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT username, comment, created_at FROM comments ORDER BY created_at DESC")
    comments = c.fetchall()
    conn.close()
    return render_template("guestbook.html", comments=comments)

# =====================
# VULN 9: Server-Side Template Injection (SSTI)
# =====================
@app.route("/ssti")
def ssti():
    name = request.args.get("name", "world")
    # VULN: SSTI via render_template_string
    template = f"Hello {{name}}! You are visiting from {{request.remote_addr}}"
    # User input injected directly into template string
    try:
        output = render_template_string(f"Hello {name}! You are visiting from {request.remote_addr}")
    except Exception as e:
        output = f"Template error: {e}"
    return render_template("ssti.html", name=name, output=output)

# =====================
# VULN 10: File Upload + RCE
# =====================
@app.route("/upload", methods=["GET", "POST"])
def upload_file():
    uploaded = None
    filename = None
    if request.method == "POST":
        file = request.files.get("file")
        if file and file.filename:
            filename = file.filename
            # VULN: No extension validation - can upload .py, .sh, .php, etc.
            save_path = os.path.join("/app/uploads/", filename)
            file.save(save_path)
            uploaded = filename
            # VULN: Files accessible via /uploads/<filename>
    return render_template("upload.html", uploaded=uploaded, filename=filename)

@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    # VULN: Serves uploaded files with no restrictions
    try:
        return send_file(os.path.join("/app/uploads/", filename))
    except:
        abort(404)

# =====================
# VULN 11: SSRF
# =====================
@app.route("/fetch")
@login_required
def fetch_url():
    url = request.args.get("url", "")
    content = ""
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # VULN: SSRF
            content = response.read().decode("utf-8")
    except Exception as e:
        content = f"Error: {e}"
    return render_template("readfile.html", content=content, file=url)

# =====================
# VULN 12: XXE (XML External Entity)
# =====================
@app.route("/xml_parser", methods=["GET", "POST"])
def xml_parser():
    parsed_data = None
    error = None
    if request.method == "POST":
        xml_data = request.form.get("xml_data", "")
        try:
            # VULN: XXE - External entities enabled in lxml by default
            parser = lxml.etree.XMLParser(resolve_entities=True, no_network=False)
            root = lxml.etree.fromstring(xml_data.encode(), parser)
            # Extract all text content
            texts = []
            for elem in root.iter():
                if elem.text and elem.text.strip():
                    texts.append(f"{elem.tag}: {elem.text}")
            parsed_data = "\n".join(texts) if texts else "No text content found"
        except Exception as e:
            error = f"XML Parse Error: {e}"
    return render_template("xml_parser.html", parsed_data=parsed_data, error=error)

# =====================
# VULN 13: Open Redirect
# =====================
@app.route("/redirect")
def open_redirect():
    url = request.args.get("url", "/")
    return redirect(url)  # VULN: Open redirect, no validation

# =====================
# VULN 14: Weak Session Cookie (MD5 hash)
# =====================
@app.route("/set_admin")
def set_admin():
    resp = make_response("Cookie set!")
    resp.set_cookie("admin_token", hashlib.md5(b"admin").hexdigest())
    return resp

@app.route("/admin_panel")
def admin_panel():
    token = request.cookies.get("admin_token", "")
    if token == hashlib.md5(b"admin").hexdigest():
        return render_template("admin.html", flag="FLAG{admin_cookie_hijack}")
    return "Access denied", 403

# =====================
# VULN 15: CSRF - No tokens on message sending
# =====================
@app.route("/send_message", methods=["POST"])
@login_required
def send_message():
    to_user = request.form.get("to", "")
    subject = request.form.get("subject", "")
    message = request.form.get("message", "")
    # VULN: No CSRF token validation
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO messages (from_user, to_user, subject, message) VALUES (?, ?, ?, ?)",
              (session["username"], to_user, subject, message))
    conn.commit()
    conn.close()
    return redirect(url_for("dashboard"))

# =====================
# VULN 16: Weak JWT Authentication on API
# =====================
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json()
    username = data.get("username", "")
    password = data.get("password", "")
    user = get_user_sql_vulnerable(username, password)  # VULN: SQLi here too
    if user:
        token = create_jwt({"user": user[1], "role": user[2]})
        return jsonify({"token": token})
    return jsonify({"error": "Invalid credentials"}), 401

@app.route("/api/admin")
def api_admin():
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        payload = verify_jwt(token)
        if payload and payload.get("role") == "admin":
            # VULN: JWT with weak secret can be forged
            return jsonify({
                "message": "Welcome admin!",
                "flag": "FLAG{jwt_f0rg3ry}",
                "secret_data": "The JWT secret is 'weak_jwt_secret_123'"
            })
        return jsonify({"error": "Forbidden"}), 403
    return jsonify({"error": "Unauthorized"}), 401

@app.route("/api/flag")
def api_flag():
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        payload = verify_jwt(token)
        # VULN: No role check - any valid JWT can access
        return jsonify({"flag": "FLAG{jwt_f0rg3ry}"})
    return jsonify({"error": "Unauthorized"}), 401

# =====================
# VULN 17: Race Condition (Concurrent Transfers)
# =====================
@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    message = None
    if request.method == "POST":
        target = request.form.get("target", "")
        amount = float(request.form.get("amount", 0))
        username = session["username"]

        # VULN: No locking - race condition on balance check and update
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT balance FROM accounts WHERE username = ?", (username,))
        balance = c.fetchone()[0]

        if balance >= amount:
            # Simulate processing delay to make race easier
            time.sleep(0.1)
            c.execute("UPDATE accounts SET balance = balance - ? WHERE username = ?", (amount, username))
            c.execute("UPDATE accounts SET balance = balance + ? WHERE username = ?", (amount, target))
            c.execute("INSERT INTO transfers (username, amount, target_account) VALUES (?, ?, ?)",
                      (username, amount, target))
            conn.commit()
            message = f"Transferred ${amount:.2f} to {target}"
        else:
            message = f"Insufficient balance (${balance:.2f})"
        conn.close()
    return render_template("transfer.html", message=message)

# =====================
# VULN 18: Mass Assignment (Update Role)
# =====================
@app.route("/update_profile", methods=["POST"])
@login_required
def update_profile():
    # VULN: Mass assignment - user can set arbitrary fields
    email = request.form.get("email", "")
    role = request.form.get("role", session["role"])  # User can set their own role!

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET email = ?, role = ? WHERE username = ?",
              (email, role, session["username"]))
    conn.commit()
    conn.close()

    if role != session["role"]:
        session["role"] = role

    return redirect(url_for("dashboard"))

# =====================
# VULN 19: Insecure Password Reset
# =====================
@app.route("/password_reset", methods=["GET", "POST"])
def password_reset():
    message = None
    if request.method == "POST":
        username = request.form.get("username", "")
        new_password = request.form.get("new_password", "")
        # VULN: No email verification, no security questions, no token
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("UPDATE users SET password = ? WHERE username = ?", (new_password, username))
        if c.rowcount > 0:
            message = f"Password reset for {username}"
        else:
            message = "User not found"
        conn.commit()
        conn.close()
    return render_template("password_reset.html", message=message)

# =====================
# VULN 20: Host Header Injection (Password reset link generation)
# =====================
@app.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():
    message = None
    if request.method == "POST":
        email = request.form.get("email", "")
        # VULN: Uses Host header to generate reset link
        host = request.headers.get("Host", "localhost")
        reset_link = f"http://{host}/password_reset?token=FAKE_TOKEN_FOR_{email}"
        message = f"Password reset link sent to {email}: {reset_link}"
    return render_template("forgot_password.html", message=message)

# =====================
# VULN 21: HTTP Parameter Pollution
# =====================
@app.route("/api/search")
def api_search():
    q = request.args.get("q", "")
    page = request.args.get("page", "1")
    # VULN: HPP - if multiple q params, Flask takes first, but WSGI behavior varies
    # Also SQLi via the q parameter
    sql = f"SELECT id, username, role FROM users WHERE username LIKE '%{q}%'"
    results = query_db_vulnerable(sql)
    return jsonify({"results": [{"id": r[0], "username": r[1], "role": r[2]} for r in results]} if results else [])

# =====================
# VULN 22: Path Traversal in Download
# =====================
@app.route("/download")
@login_required
def download():
    filename = request.args.get("file", "")
    # VULN: Path traversal possible
    try:
        return send_file(os.path.join("/app/static/", filename))
    except:
        return "File not found", 404

# =====================
# VULN 23: Backup File Exposure
# =====================
@app.route("/app.py.bak")
def app_bak():
    # Exposes backup file with source code and secrets
    return send_file("/app/app.py.bak")

@app.route("/debug")
def debug_info():
    # VULN: Debug endpoint with config info
    config_info = {
        "secret_key": app.secret_key,
        "database": DB_PATH,
        "jwt_secret": JWT_SECRET,
        "python_version": os.popen("python3 --version 2>&1").read().strip(),
        "users_api": url_for("api_users", _external=True),
    }
    return jsonify(config_info)

# =====================
# VULN 24: NoSQL Injection (JSON-based API)
# =====================
@app.route("/api/login_json", methods=["POST"])
def api_login_json():
    data = request.get_json(force=True)
    username = data.get("username", "")
    password = data.get("password", "")

    # VULN: If they pass {"$gt": ""} MongoDB-style operators would work differently
    # Here we simulate by checking for special operators
    if isinstance(username, dict) or isinstance(password, dict):
        # Simulated NoSQL injection bypass
        return jsonify({
            "token": create_jwt({"user": "admin", "role": "admin"}),
            "note": "NoSQL injection successful!"
        })

    user = get_user_sql_vulnerable(username, password)
    if user:
        token = create_jwt({"user": user[1], "role": user[2]})
        return jsonify({"token": token})
    return jsonify({"error": "Invalid credentials"}), 401

# =====================
# VULN 25: Insecure Direct Object Reference (Support Tickets)
# =====================
@app.route("/tickets")
@login_required
def list_tickets():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, subject, priority, status FROM tickets")
    tickets = c.fetchall()
    conn.close()
    return render_template("tickets.html", tickets=tickets)

@app.route("/tickets/<int:tid>")
@login_required
def view_ticket(tid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, subject, description, priority, status FROM tickets WHERE id = ?", (tid,))
    ticket = c.fetchone()
    conn.close()
    if ticket:
        return render_template("ticket_detail.html", ticket=ticket)
    return "Ticket not found", 404

@app.route("/create_ticket", methods=["POST"])
@login_required
def create_ticket():
    subject = request.form.get("subject", "")
    description = request.form.get("description", "")
    # VULN: Mass assignment - user can set priority via form
    priority = request.form.get("priority", "low")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO tickets (username, subject, description, priority) VALUES (?, ?, ?, ?)",
              (session["username"], subject, description, priority))
    conn.commit()
    conn.close()
    return redirect(url_for("list_tickets"))

# =====================
# GAME SYSTEM - LEVELS & CHALLENGES
# =====================

LEVELS = [
    (1, "Explorer", 0, "🗺️", "Begin your journey - learn to explore"),
    (2, "Scout", 30, "🔍", "Find hidden information and endpoints"),
    (3, "Squire", 60, "🛡️", "Master authentication bypass techniques"),
    (4, "Warrior", 100, "⚔️", "Wield exploitation tools"),
    (5, "Mage", 150, "🧙", "Command the arcane arts of web attacks"),
    (6, "Shadow", 210, "💀", "Strike from the shadows with advanced exploits"),
    (7, "Overlord", 280, "👑", "Dominate the system"),
    (8, "Grandmaster", 360, "🔥", "Achieve ultimate mastery"),
]

CHALLENGES_DATA = [
    # Level 0 - Tutorial (free, no gating)
    ("handbook_key", "Find the Handbook Key", 0, "FLAG{h4ndb00k_k3y_f0und}", 0, "Find the handbook secret key to unlock the hints handbook"),

    # Level 1 - Explorer (5 pts each)
    ("robots_txt", "Read robots.txt", 1, "FLAG{web_r00t_d1sc0v3ry}", 5, "Discover the robots.txt file for hidden paths"),
    ("hidden_dir", "Find Hidden Directory", 1, "FLAG{h1dd3n_d1r_brut3f0rc3}", 5, "Brute-force or discover /.secret/ directory"),
    ("api_leak", "API Information Disclosure", 1, "FLAG{api_l34k}", 5, "Access /api/users without authentication"),
    ("backup_files", "Backup File Exposure", 1, "FLAG{b4ckup_g00fy}", 5, "Find exposed backup files with secrets"),

    # Level 2 - Scout (10 pts each)
    ("sqli_login", "SQL Injection Login", 2, "FLAG{sql_1nj3ct10n_m4st3r}", 10, "Bypass login authentication using SQL injection"),
    ("admin_cookie", "Admin Cookie Bypass", 2, "FLAG{admin_cookie_hijack}", 10, "Forge the admin cookie using MD5 hash"),
    ("password_reset", "Insecure Password Reset", 2, "FLAG{pwd_r3s3t}", 10, "Reset any user's password without verification"),
    ("host_header", "Host Header Injection", 2, "FLAG{h0st_h34d3r}", 10, "Exploit the Host header in password reset"),
    ("debug_leak", "Debug Info Leak", 2, "FLAG{d3bug_l34k}", 10, "Access the /debug endpoint for secrets"),

    # Level 3 - Squire
    ("cmd_injection", "Command Injection", 3, "FLAG{cmd_1nj3ct10n_0wn3d}", 15, "Execute arbitrary commands via ping tool"),
    ("lfi_read", "Local File Inclusion", 3, "FLAG{lfi_m4st3r}", 15, "Read sensitive files via path traversal"),
    ("reflected_xss", "Reflected XSS", 3, "FLAG{r3fl3ct3d_xss}", 10, "Execute JavaScript via search parameter"),
    ("open_redirect", "Open Redirect", 3, "FLAG{0p3n_r3d1r3ct}", 5, "Redirect users to arbitrary external URLs"),

    # Level 4 - Warrior
    ("stored_xss", "Stored XSS", 4, "FLAG{st0r3d_xss_m4st3r}", 15, "Persistent XSS via guestbook comments"),
    ("ssti_exploit", "Server-Side Template Injection", 4, "FLAG{sst1_expl01t3r}", 20, "SSTI via name parameter in greeting"),
    ("xxe_exploit", "XML External Entity", 4, "FLAG{xx3_m4st3r}", 20, "XXE attack via XML parser endpoint"),
    ("ssrf_exploit", "Server-Side Request Forgery", 4, "FLAG{ssrf_m4st3r}", 15, "SSRF via the URL fetcher endpoint"),

    # Level 5 - Mage
    ("file_upload", "File Upload RCE", 5, "FLAG{fil3_upload_rce}", 20, "Upload a webshell and execute code"),
    ("csrf_exploit", "CSRF", 5, "FLAG{csrf_pwn3d}", 15, "Exploit missing CSRF tokens on forms"),
    ("mass_assignment", "Mass Assignment", 5, "FLAG{m4ss_4ss1gn}", 15, "Escalate privileges via profile update"),
    ("idor_profile", "IDOR User Profile", 5, "FLAG{idor_pr0fil3}", 10, "Access other users' profile details"),
    ("idor_product", "IDOR Products", 5, "FLAG{idor_pr0duct}", 10, "Edit products you don't own"),

    # Level 6 - Shadow
    ("jwt_forgery", "JWT Forgery", 6, "FLAG{jwt_f0rg3ry}", 20, "Forge a JWT token with weak secret"),
    ("path_traversal", "Path Traversal Download", 6, "FLAG{p4th_tr4v3rs4l}", 10, "Download arbitrary files via path traversal"),
    ("idor_ticket", "IDOR Tickets", 6, "FLAG{idor_t1ck3t}", 10, "View other users' support tickets"),
    ("blind_sqli", "Blind SQL Injection", 6, "FLAG{bl1nd_sql1}", 20, "Blind SQL injection in user search"),
    ("nosql_injection", "NoSQL Injection", 6, "FLAG{n0sql_1nj3ct}", 15, "NoSQL injection via JSON API"),

    # Level 7 - Overlord
    ("ssh_root", "SSH Root Access", 7, "FLAG{ssh_r00t}", 20, "SSH as root with weak password 'toor'"),
    ("suid_exploit", "SUID Exploitation", 7, "FLAG{suid_expl01t}", 15, "Exploit SUID binary /usr/local/bin/readflag"),
    ("sudo_misconfig", "Sudo Misconfiguration", 7, "FLAG{sud0_br0k3}", 15, "Use sudo to run commands as root"),
    ("ftp_anonymous", "FTP Anonymous Access", 7, "FLAG{ftp_4n0nym0us}", 15, "Access FTP with anonymous login"),
    ("root_flag", "Capture the Root Flag", 7, "FLAG{pr1v_3sc4l4t10n_c0mpl3t3}", 25, "Read /root/root.txt through any means"),

    # Level 8 - Grandmaster
    ("race_condition", "Race Condition", 8, "FLAG{rac3_w1nn3r}", 25, "Exploit race condition in fund transfers"),
    ("cron_privesc", "Cron Privilege Escalation", 8, "FLAG{cr0n_pr1v3sc}", 25, "Exploit cron job for root privesc"),
    ("path_hijack", "PATH Hijacking", 8, "FLAG{p4th_h1j4ck}", 20, "Exploit world-writable PATH binary"),
    ("passwd_write", "Writable Passwd", 8, "FLAG{p4sswd_wr1t3}", 20, "Exploit world-writable /etc/passwd.bak"),
]

# Handbook Key (the key that unlocks the hints handbook)
HANDBOOK_KEY = "opensecret"

# Challenge Hints (shown only in /handbook after finding the key)
HINTS = {
    "handbook_key": f"The handbook key is hidden in a file on this server. Try reading /var/www/handbook_key.txt via LFI or check common locations. The key is: {HANDBOOK_KEY}",
    "robots_txt": "Try checking http://TARGET/robots.txt for hidden paths",
    "hidden_dir": "Check /robots.txt first, then try the disallowed directory",
    "api_leak": "Try accessing /api/users directly without authentication. Then read /root/api_flag.txt via File Reader to get the flag.",
    "backup_files": "Check for files like /backup/ or .bak extensions in common locations. Read /var/backups/flag.txt via File Reader.",
    "sqli_login": "Try username: `' OR 1=1 --` with any password to bypass login",
    "admin_cookie": "Look at how the admin cookie is set. MD5('admin') might help...",
    "password_reset": "Check if the password reset endpoint accepts a 'username' parameter to change other users' passwords",
    "host_header": "The password reset email link uses the Host header. Try manipulating it.",
    "debug_leak": "There's a /debug endpoint that shows sensitive environment data. Read /root/debug_flag.txt via File Reader for the flag.",
    "cmd_injection": "Use command chaining: `127.0.0.1; cat /etc/passwd` or `` `id` ``",
    "lfi_read": "Try path traversal: `?file=../../../../etc/passwd`",
    "reflected_xss": "Check if the search parameter reflects user input without encoding",
    "open_redirect": "Look for redirect functionality that accepts a 'url' or 'next' parameter",
    "stored_xss": "Post a comment in the guestbook with JavaScript and it will execute for all visitors",
    "ssti_exploit": "Try `{{config}}`, `{{ ''.__class__.__mro__[2].__subclasses__() }}` in the name parameter",
    "xxe_exploit": "Try an XML payload with an external entity reading /etc/passwd using file:// protocol",
    "ssrf_exploit": "The URL fetcher can access internal services. Try `http://127.0.0.1/`",
    "file_upload": "Upload a .php or .phtml file containing system commands, then access it in /uploads/",
    "csrf_exploit": "Forms don't have CSRF tokens. Create a malicious HTML page that submits the profile update form",
    "mass_assignment": "Try adding unexpected fields like 'role=admin' to the profile update form",
    "idor_profile": "Change the 'id' parameter in user/profile?id=1 to access other users",
    "idor_product": "Try modifying the 'owner' field when editing a product via the API",
    "jwt_forgery": "The JWT secret is weak. Try 'secret123' or check the debug endpoint",
    "path_traversal": "Use '../' sequences in the download path to escape the intended directory",
    "idor_ticket": "Try changing ticket ID numbers to view other users' support tickets",
    "blind_sqli": "Try time-based blind SQLi: `' OR IF(1=1, sleep(2), 0) --`",
    "nosql_injection": "Try sending JSON with `{\"$ne\": \"\"}` operators in the login body",
    "ssh_root": "Try SSH on port 2222 as root with password 'toor'",
    "suid_exploit": "Check for SUID binaries: `/usr/local/bin/readflag`. Run it directly.",
    "sudo_misconfig": "Run `sudo -l` to see what commands you can execute as root",
    "ftp_anonymous": "Try FTP on port 2221 with username 'anonymous' and any password",
    "root_flag": "Combine techniques to gain root access, then read /root/root.txt",
    "race_condition": "Send multiple simultaneous transfer requests to exploit the non-atomic balance check",
    "cron_privesc": "Check /etc/crontab for scripts writable by your user",
    "path_hijack": "Look for scripts or binaries in the PATH that are world-writable",
    "passwd_write": "Check if /etc/passwd.bak is writable, then generate a root password hash",
}

def init_game_tables():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_completions (
            user_id INTEGER,
            challenge_key TEXT,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, challenge_key)
        )
    """)
    conn.commit()
    conn.close()

def get_user_level_and_points(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT challenge_key FROM user_completions WHERE user_id = ?", (user_id,))
    completed = set(row[0] for row in c.fetchall())
    conn.close()

    total_points = 0
    completed_challenges = []
    for c_key, c_name, c_level, c_flag, c_points, c_desc in CHALLENGES_DATA:
        if c_key in completed:
            total_points += c_points
            completed_challenges.append(c_key)

    current_level = 1
    current_level_name = LEVELS[0][1]
    current_level_icon = LEVELS[0][3]
    next_level_name = None
    next_level_points = None
    progress_pct = 100

    for i, (lid, lname, lpoints, licon, _) in enumerate(LEVELS):
        if total_points >= lpoints:
            current_level = lid
            current_level_name = lname
            current_level_icon = licon
        if i + 1 < len(LEVELS):
            next_lid, next_lname, next_lpoints, _, _ = LEVELS[i + 1]
            if total_points < next_lpoints:
                next_level_name = next_lname
                next_level_points = next_lpoints
                if i > 0:
                    prev_points = LEVELS[i][2]
                    progress_pct = ((total_points - prev_points) / (next_lpoints - prev_points)) * 100
                else:
                    progress_pct = (total_points / next_lpoints) * 100
                break
        elif total_points >= lpoints:
            next_level_name = None
            progress_pct = 100

    return {
        "total_points": total_points,
        "current_level": current_level,
        "current_level_name": current_level_name,
        "current_level_icon": current_level_icon,
        "next_level_name": next_level_name,
        "next_level_points": next_level_points,
        "progress_pct": min(100, max(0, progress_pct)),
        "completed_challenges": completed_challenges,
        "total_challenges": len(CHALLENGES_DATA),
        "completed_count": len(completed_challenges),
    }

def award_points(user_id, challenge_key):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO user_completions (user_id, challenge_key) VALUES (?, ?)",
                  (user_id, challenge_key))
        conn.commit()
        success = True
    except sqlite3.IntegrityError:
        success = False  # Already completed
    conn.close()
    return success

init_game_tables()

# =====================
# REGISTRATION
# =====================
@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    success = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        email = request.form.get("email", "").strip()

        if not username or not password:
            error = "Username and password are required"
        elif len(username) < 3:
            error = "Username must be at least 3 characters"
        else:
            # VULN: Passwords stored in plaintext (no hashing at all)
            # VULN: Predictable API key generation
            api_key = "sk-" + hashlib.md5((username + str(time.time())).encode()).hexdigest()[:12]

            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            try:
                c.execute("INSERT INTO users (username, password, role, email, api_key) VALUES (?, ?, ?, ?, ?)",
                          (username, password, "user", email, api_key))
                conn.commit()

                # Create account record
                try:
                    c.execute("INSERT INTO accounts (username, balance) VALUES (?, ?)", (username, 1000.0))
                except sqlite3.IntegrityError:
                    pass

                success = f"Account created! You can now <a href='/login'>login as {username}</a>"
            except sqlite3.IntegrityError:
                error = "Username already exists"
            finally:
                conn.close()

    return render_template("register.html", error=error, success=success)

# =====================
# GAME ROUTES
# =====================

@app.route("/challenges")
@login_required
def challenges_page():
    user_info = None
    completed_with_time = {}
    if "user_id" in session:
        user_info = get_user_level_and_points(session["user_id"])
        # Get completion timestamps
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT challenge_key, completed_at FROM user_completions WHERE user_id = ? ORDER BY completed_at",
                  (session["user_id"],))
        for row in c.fetchall():
            completed_with_time[row[0]] = row[1]
        conn.close()

    return render_template("challenges.html", 
                         levels=LEVELS,
                         challenges=CHALLENGES_DATA,
                         hints=HINTS,
                         user=user_info,
                         completed_with_time=completed_with_time,
                         enumerate=enumerate,
                         str=str)

@app.route("/submit_flag", methods=["POST"])
def submit_flag():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    flag = request.form.get("flag", "").strip()
    if not flag:
        return jsonify({"error": "Flag is required"}), 400

    # Find matching challenge
    matched_challenge = None
    for c_key, c_name, c_level, c_flag, c_points, c_desc in CHALLENGES_DATA:
        if flag == c_flag:
            matched_challenge = (c_key, c_name, c_level, c_flag, c_points, c_desc)
            break

    if not matched_challenge:
        return jsonify({"error": "Invalid flag", "success": False}), 400

    c_key, c_name, c_level, c_flag, c_points, c_desc = matched_challenge

    # LEVEL GATING: Must complete ALL challenges in previous level tiers
    if c_level > 0:
        # Get user's completed challenges
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT challenge_key FROM user_completions WHERE user_id = ?",
                  (session["user_id"],))
        completed_set = set(row[0] for row in c.fetchall())
        conn.close()

        # Check all challenges at lower levels are done
        for prev_key, prev_name, prev_level, _, _, _ in CHALLENGES_DATA:
            if prev_level < c_level and prev_key not in completed_set:
                # Level 0 (handbook_key) is optional for gating
                if prev_level > 0:
                    return jsonify({
                        "error": f"🔒 Complete all Level {prev_level} challenges first! (Missing: '{prev_name}')",
                        "success": False,
                        "level_gated": True,
                        "required_challenge": prev_key
                    }), 403

    # Check if already completed
    if award_points(session["user_id"], c_key):
        user_info = get_user_level_and_points(session["user_id"])
        return jsonify({
            "success": True,
            "message": f"✅ Challenge '{c_name}' completed! +{c_points} points",
            "points_earned": c_points,
            "total_points": user_info["total_points"],
            "current_level": user_info["current_level_name"],
            "current_level_icon": user_info["current_level_icon"],
            "completed_count": user_info["completed_count"],
        })
    else:
        return jsonify({
            "success": True,
            "message": f"⚠️ Challenge '{c_name}' already completed!",
            "already_completed": True,
        })

@app.route("/leaderboard")
def leaderboard():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Get all users and their points
    c.execute("SELECT DISTINCT user_id FROM user_completions")
    user_ids = [row[0] for row in c.fetchall()]
    conn.close()

    leaderboard_data = []
    for uid in user_ids:
        info = get_user_level_and_points(uid)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT username FROM users WHERE id = ?", (uid,))
        row = c.fetchone()
        conn.close()
        if row:
            leaderboard_data.append((row[0], info["total_points"], info["current_level_name"], info["current_level_icon"], info["completed_count"]))

    leaderboard_data.sort(key=lambda x: x[1], reverse=True)

    return render_template("leaderboard.html",
                         leaderboard=leaderboard_data[:20],
                         enumerate=enumerate)

@app.route("/profile/game")
@login_required
def game_profile():
    user_info = get_user_level_and_points(session["user_id"])
    return jsonify(user_info)

# =====================
# HANDBOOK (Hints behind a challenge)
# =====================
@app.route("/handbook")
def handbook():
    key = request.args.get("key", "")
    unlocked = False
    error = None

    # Check if logged-in user already completed the handbook_key challenge
    if "user_id" in session:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT challenge_key FROM user_completions WHERE user_id = ? AND challenge_key = 'handbook_key'",
                  (session["user_id"],))
        if c.fetchone():
            unlocked = True
        conn.close()

    # Also allow via key param
    if key == HANDBOOK_KEY:
        unlocked = True
        # Auto-award the handbook_key challenge if user is logged in
        if "user_id" in session:
            award_points(session["user_id"], "handbook_key")

    if not unlocked:
        error = "🔒 The Handbook is locked. Find the handbook_key to unlock it!"
        # Give a hint
        return render_template("handbook.html", unlocked=False, error=error,
                             hints=None, levels=LEVELS, challenges=CHALLENGES_DATA,
                             enumerate=enumerate)

    return render_template("handbook.html", unlocked=True, error=None,
                         hints=HINTS, levels=LEVELS, challenges=CHALLENGES_DATA,
                         enumerate=enumerate)

# =====================
# ADMIN GAME DASHBOARD
# =====================
@app.route("/admin/game")
@login_required
def admin_game():
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # All players and their stats
    c.execute("SELECT id, username, role, email FROM users ORDER BY username")
    all_users = c.fetchall()

    player_stats = []
    for uid, uname, urole, uemail in all_users:
        info = get_user_level_and_points(uid)
        c.execute("SELECT COUNT(*) FROM user_completions WHERE user_id = ?", (uid,))
        completed = c.fetchone()[0]
        player_stats.append({
            "id": uid,
            "username": uname,
            "role": urole,
            "email": uemail,
            "points": info["total_points"],
            "completed": info["completed_count"],
            "level_name": info["current_level_name"],
            "level_icon": info["current_level_icon"],
            "pct": info["progress_pct"],
        })

    # Challenge completion heatmap
    c.execute("""
        SELECT c.challenge_key, c.completed_at, u.username
        FROM user_completions c
        JOIN users u ON u.id = c.user_id
        ORDER BY c.completed_at DESC
        LIMIT 50
    """)
    recent_completions = c.fetchall()

    conn.close()

    return render_template("admin_game.html",
                         players=player_stats,
                         recent=recent_completions,
                         total_challenges=len(CHALLENGES_DATA))

@app.route("/admin/reset/<int:user_id>")
@login_required
def admin_reset_user(user_id):
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM user_completions WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_game"))

@app.route("/admin/reset_all")
@login_required
def admin_reset_all():
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM user_completions")
    conn.commit()
    conn.close()
    return redirect(url_for("admin_game"))

# =====================
# LEGACY ROUTES
# =====================

@app.route("/api/users")
def api_users():
    # VULN: No authentication required - leaks all user data
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, role, email FROM users")
    users = c.fetchall()
    conn.close()
    return jsonify({"users": [{"id": u[0], "username": u[1], "role": u[2], "email": u[3]} for u in users]})

@app.route("/api/transfers")
@login_required
def api_transfers():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, amount, target_account FROM transfers")
    transfers = c.fetchall()
    conn.close()
    return jsonify({"transfers": [{"id": t[0], "from": t[1], "amount": t[2], "to": t[3]} for t in transfers]})

@app.route("/api/comments")
def api_comments():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT username, comment FROM comments")
    comments_data = c.fetchall()
    conn.close()
    return jsonify({"comments": [{"username": c[0], "comment": c[1]} for c in comments_data]})

# =====================
# MAIN
# =====================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=80, debug=True)
