"""
Apex Financial Portal - Clean Professional Enterprise Web Application
Vulnerabilities embedded silently for demonstration:
- IDOR on /api/statement?account_id=...
- SQLi on /portal-login
"""

from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
import json
import sqlite3
import os
import base64

# ── Prize Challenge Config ─────────────────────────────────────────────────────
PRIZE_CODE = "INFOSEC-IITG-2026"
PRIZE_AMOUNT = "₹2,000"

PORT = 5000

# ── SQLite Database Setup ──────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(":memory:")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            password TEXT,
            role TEXT,
            email TEXT,
            api_token TEXT
        )
    """)
    cursor.executemany("""
        INSERT INTO users (username, password, role, email, api_token) VALUES (?, ?, ?, ?, ?)
    """, [
        ("admin", "SuperComplexAdminPass2026!", "System Administrator", "admin@apexfinancial.com", "tok_sec_9948102948"),
        ("kushal", "pass123", "Account Executive", "kushal@apexfinancial.com", "tok_sec_1104829104"),
        ("alice", "password123", "Client Member", "alice.smith@apexfinancial.com", "tok_sec_3309182741")
    ])
    conn.commit()
    return conn

DB_CONN = init_db()

# IDOR Data Store
USERS = {
    "alice": {"password": "password123", "account_id": "1001", "name": "Alice Smith", "email": "alice.smith@apexfinancial.com"},
    "bob": {"password": "password456", "account_id": "1002", "name": "Bob Jones", "email": "bob.jones@apexfinancial.com"},
    "admin": {"password": "adminsecret", "account_id": "1003", "name": "System Administrator", "email": "admin@apexfinancial.com"}
}

ACCOUNTS = {
    "1001": {
        "owner": "Alice Smith",
        "account_num": "**** **** 1001",
        "balance": "$24,500.00",
        "account_type": "Preferred Checking",
        "routing": "021000021",
        "transactions": [
            {"date": "Aug 06, 2026", "desc": "Wire Transfer - Campus Utilities", "category": "Bills", "amount": "-$120.00"},
            {"date": "Aug 03, 2026", "desc": "Direct Deposit - Tech Stipend", "category": "Income", "amount": "+$15,000.00"},
            {"date": "Aug 01, 2026", "desc": "Vendor Payment - Campus Books", "category": "Education", "amount": "-$450.00"}
        ]
    },
    "1002": {
        "owner": "Bob Jones",
        "account_num": "**** **** 1002",
        "balance": "$189,200.00",
        "account_type": "Corporate Private Wealth",
        "routing": "021000021",
        "transactions": [
            {"date": "Aug 05, 2026", "desc": "Private Jet Charter Deposit", "category": "Travel", "amount": "-$12,000.00"},
            {"date": "Aug 02, 2026", "desc": "Equity Disbursement - Q2", "category": "Investment", "amount": "+$50,000.00"}
        ]
    },
    "1003": {
        "owner": "System Administrator",
        "account_num": "**** **** 1003",
        "balance": "$5,000,000.00",
        "account_type": "Institutional Reserve Ledger",
        "routing": "021000021",
        "transactions": [
            {"date": "Aug 06, 2026", "desc": "Infrastructure Provisioning Grant", "category": "Operations", "amount": "-$150,000.00"},
            {"date": "Aug 01, 2026", "desc": "Annual Institutional Liquidity", "category": "Reserve", "amount": "+$1,000,000.00"}
        ]
    }
}

SESSIONS = {}

class ApexBankHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass  # Quiet logging

    def send_html_response(self, content_str, code=200, headers=None):
        top_comment = "<!-- [DEV NOTE]: THIS IS AN HTML COMMENT - IT DOES NOT AFFECT THE CODE OR UI RENDERING ON SCREEN -->\n"
        bottom_comment = "\n<!-- [SECRET HINT]: Decoded your cookies yet? Only the admin is allowed to visit /prize  -->"
        
        full_content = top_comment + content_str + bottom_comment
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('X-Hint', 'Something is encoded in your cookies. Decode it. Change it. See what happens.')
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(full_content.encode('utf-8'))

    def redirect(self, location, extra_headers=None):
        """Helper: 302 redirect with optional extra headers (e.g. Set-Cookie)."""
        self.send_response(302)
        self.send_header('X-Hint', 'Something is encoded in your cookies. Decode it. Change it. See what happens.')
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.send_header('Location', location)
        self.end_headers()

    def send_json_response(self, data, code=200):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def get_cookie_value(self, cookie_name):
        cookie_hdr = self.headers.get('Cookie')
        if not cookie_hdr:
            return None
        cookies = dict(item.strip().split('=', 1) for item in cookie_hdr.split(';') if '=' in item)
        return cookies.get(cookie_name)

    def get_role_from_cookie(self):
        """Decode the base64 role cookie. Returns decoded string or None."""
        raw = self.get_cookie_value('role')
        if not raw:
            return None
        try:
            return base64.b64decode(raw.encode()).decode('utf-8')
        except Exception:
            return None

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        session_token = self.get_cookie_value('session_id')
        current_user = SESSIONS.get(session_token)

        if path == '/' or path == '/login':
            self.serve_login_page()
        elif path == '/portal':
            self.serve_portal_login_page()
        elif path == '/dashboard':
            if not current_user:
                self.redirect('/login')
                return
            self.serve_dashboard_page(current_user)
        elif path == '/prize':
            # Challenge 1: Only accessible if role cookie decodes to 'admin'
            role = self.get_role_from_cookie()
            if role == 'admin':
                self.serve_prize_page()
            else:
                self.serve_prize_locked_page(role)
        elif path == '/api/statement':
            # IDOR Vulnerability: Uses account_id from query directly without checking ownership
            acc_id = query.get('account_id', [None])[0]
            if not acc_id:
                self.send_json_response({"error": "Missing account_id parameter"}, 400)
                return

            if acc_id in ACCOUNTS:
                acc_data = ACCOUNTS[acc_id].copy()
                self.send_json_response(acc_data)
            else:
                self.send_json_response({"error": f"Account reference '{acc_id}' not found."}, 404)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        params = urllib.parse.parse_qs(body)

        if self.path == '/login':
            username = params.get('username', [''])[0].strip()
            password = params.get('password', [''])[0].strip()

            if username in USERS and USERS[username]['password'] == password:
                token = f"sess_{username}_token_99"
                SESSIONS[token] = USERS[username]
                # Challenge 1: Set a base64-encoded role cookie (encodes 'user' → dXNlcg==)
                encoded_role = base64.b64encode(b'user').decode()
                self.redirect('/dashboard', extra_headers=[
                    ('Set-Cookie', f'session_id={token}; Path=/'),
                    ('Set-Cookie', f'role={encoded_role}; Path=/'),
                ])
            else:
                self.serve_login_page(error="Invalid username or password.")

        elif self.path == '/portal-login':
            username = params.get('username', [''])[0]
            password = params.get('password', [''])[0]

            # Vulnerable SQL Query
            raw_query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}';"

            try:
                cursor = DB_CONN.cursor()
                cursor.execute(raw_query)
                user_row = cursor.fetchone()

                if user_row:
                    user_info = {
                        "id": user_row[0],
                        "username": user_row[1],
                        "role": user_row[3],
                        "email": user_row[4],
                        "api_token": user_row[5]
                    }
                    self.serve_portal_login_page(success_user=user_info)
                else:
                    self.serve_portal_login_page(error="Authentication failed. Invalid credentials.")
            except sqlite3.Error as e:
                self.serve_portal_login_page(error=f"Internal Database Exception: {e}")

    def serve_login_page(self, error=None):
        error_html = f'<div class="error-banner">{error}</div>' if error else ''
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Apex Financial | Secure Client Access</title>
    <style>
        :root {{
            --bg-color: #f8fafc;
            --card-bg: #ffffff;
            --text-primary: #0f172a;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --primary-accent: #2563eb;
            --primary-hover: #1d4ed8;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        body {{ background-color: var(--bg-color); color: var(--text-primary); display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 20px; }}
        .login-card {{ background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; width: 100%; max-width: 400px; padding: 40px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03); }}
        .brand-header {{ text-align: center; margin-bottom: 32px; }}
        .brand-logo {{ display: inline-flex; align-items: center; gap: 8px; font-size: 22px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.5px; }}
        .brand-logo svg {{ width: 28px; height: 28px; fill: var(--primary-accent); }}
        .brand-subtitle {{ color: var(--text-muted); font-size: 14px; margin-top: 6px; }}
        .form-group {{ margin-bottom: 20px; }}
        label {{ display: block; font-size: 13px; font-weight: 600; color: #334155; margin-bottom: 8px; }}
        input {{ width: 100%; padding: 11px 14px; background: #ffffff; border: 1px solid var(--border-color); border-radius: 8px; font-size: 14px; color: var(--text-primary); transition: border-color 0.15s ease; outline: none; }}
        input:focus {{ border-color: var(--primary-accent); box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1); }}
        button {{ width: 100%; padding: 12px; background: var(--primary-accent); color: #ffffff; border: none; border-radius: 8px; font-weight: 600; font-size: 14px; cursor: pointer; transition: background 0.15s ease; }}
        button:hover {{ background: var(--primary-hover); }}
        .error-banner {{ background: #fef2f2; border: 1px solid #fecaca; color: #dc2626; padding: 12px; border-radius: 8px; font-size: 13px; margin-bottom: 20px; text-align: center; }}
        .footer-link {{ text-align: center; margin-top: 24px; font-size: 13px; color: var(--text-muted); }}
        .footer-link a {{ color: var(--primary-accent); text-decoration: none; font-weight: 500; }}
        .footer-link a:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div class="login-card">
        <div class="brand-header">
            <div class="brand-logo">
                <svg viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
                Apex Financial
            </div>
            <p class="brand-subtitle">Online Client Banking Portal</p>
        </div>

        {error_html}

        <form action="/login" method="POST">
            <div class="form-group">
                <label>User Identifier</label>
                <input type="text" name="username" placeholder="Username" required autofocus>
            </div>
            <div class="form-group">
                <label>Security Password</label>
                <input type="password" name="password" placeholder="••••••••" required>
            </div>
            <button type="submit">Sign In to Account</button>
        </form>

        <div class="footer-link">
            Employee portal? <a href="/portal">Staff Directory Sign In</a>
        </div>
    </div>
</body>
</html>"""
        self.send_html_response(html)

    def serve_portal_login_page(self, error=None, success_user=None):
        error_html = f'<div class="error-banner">{error}</div>' if error else ''
        success_html = ''
        if success_user:
            success_html = f"""
            <div style="
                background: #f0fdf4;
                border: 1px solid #bbf7d0;
                border-radius: 12px;
                padding: 20px;
                margin-bottom: 20px;
                text-align: center;
            ">
                <div style="font-size: 16px; font-weight: 700; color: #166534; margin-bottom: 8px;">
                    🎉 Congratulations! You bypassed authentication via SQL Injection!
                </div>
                <div style="font-family: monospace; font-size: 18px; font-weight: 700; color: #14532d; background: #dcfce7; padding: 8px 12px; border-radius: 6px; display: inline-block;">
                    Prize Code: {PRIZE_CODE}
                </div>
            </div>
            """

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Apex Financial | Internal Staff Portal</title>
    <style>
        :root {{
            --bg-color: #f8fafc;
            --card-bg: #ffffff;
            --text-primary: #0f172a;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --primary-accent: #0f172a;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        body {{ background-color: var(--bg-color); color: var(--text-primary); display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 20px; }}
        .login-card {{ background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; width: 100%; max-width: 420px; padding: 40px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); }}
        .brand-header {{ text-align: center; margin-bottom: 28px; }}
        .brand-title {{ font-size: 20px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.3px; }}
        .brand-subtitle {{ color: var(--text-muted); font-size: 13px; margin-top: 4px; }}
        .form-group {{ margin-bottom: 20px; }}
        label {{ display: block; font-size: 13px; font-weight: 600; color: #334155; margin-bottom: 8px; }}
        input {{ width: 100%; padding: 11px 14px; background: #ffffff; border: 1px solid var(--border-color); border-radius: 8px; font-size: 14px; color: var(--text-primary); outline: none; }}
        input:focus {{ border-color: #2563eb; }}
        button {{ width: 100%; padding: 12px; background: #0f172a; color: #ffffff; border: none; border-radius: 8px; font-weight: 600; font-size: 14px; cursor: pointer; }}
        button:hover {{ background: #1e293b; }}
        .error-banner {{ background: #fef2f2; border: 1px solid #fecaca; color: #dc2626; padding: 12px; border-radius: 8px; font-size: 13px; margin-bottom: 20px; }}
        .success-banner {{ background: #f0fdf4; border: 1px solid #bbf7d0; color: #166534; padding: 14px; border-radius: 8px; font-size: 13px; margin-bottom: 20px; }}
        .back-link {{ text-align: center; margin-top: 24px; font-size: 13px; }}
        .back-link a {{ color: #2563eb; text-decoration: none; }}
    </style>
</head>
<body>
    <div class="login-card">
        <div class="brand-header">
            <div class="brand-title">Staff Internal Portal</div>
            <p class="brand-subtitle">Apex Financial Operations System</p>
        </div>

        {error_html}
        {success_html}

        <form action="/portal-login" method="POST">
            <div class="form-group">
                <label>Employee ID / Account Name</label>
                <input type="text" name="username" placeholder="Username" required>
            </div>
            <div class="form-group">
                <label>Passcode</label>
                <input type="password" name="password" placeholder="Passcode" required>
            </div>
            <button type="submit">Authenticate Staff Member</button>
        </form>

        <div class="back-link">
            <a href="/login">← Return to Client Login</a>
        </div>
    </div>
</body>
</html>"""
        self.send_html_response(html)

    def serve_dashboard_page(self, user):
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Account Overview | Apex Financial</title>
    <style>
        :root {{
            --bg-color: #f8fafc;
            --card-bg: #ffffff;
            --text-primary: #0f172a;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --primary-accent: #2563eb;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        body {{ background-color: var(--bg-color); color: var(--text-primary); min-height: 100vh; }}
        
        .navbar {{ background: #ffffff; border-bottom: 1px solid var(--border-color); padding: 16px 40px; display: flex; justify-content: space-between; align-items: center; }}
        .brand-logo {{ display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.5px; }}
        .brand-logo svg {{ width: 22px; height: 22px; fill: var(--primary-accent); }}
        .nav-user {{ display: flex; align-items: center; gap: 16px; font-size: 14px; color: var(--text-muted); }}
        .nav-user strong {{ color: var(--text-primary); }}
        .logout-link {{ color: #dc2626; text-decoration: none; font-size: 13px; font-weight: 500; }}
        .logout-link:hover {{ text-decoration: underline; }}
        
        .main-content {{ max-width: 1000px; margin: 40px auto; padding: 0 20px; }}
        
        .page-header {{ margin-bottom: 32px; display: flex; justify-content: space-between; align-items: flex-end; }}
        .page-header h1 {{ font-size: 24px; font-weight: 700; letter-spacing: -0.5px; }}
        .page-header p {{ color: var(--text-muted); font-size: 14px; margin-top: 4px; }}
        
        .grid {{ display: grid; grid-template-columns: 1fr 2fr; gap: 24px; margin-bottom: 32px; }}
        
        .card {{ background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 12px; padding: 24px; box-shadow: 0 1px 3px 0 rgba(0,0,0,0.02); }}
        
        .account-summary {{ font-size: 14px; }}
        .account-type {{ color: var(--text-muted); font-size: 12px; text-transform: uppercase; font-weight: 600; letter-spacing: 0.5px; }}
        .account-balance {{ font-size: 28px; font-weight: 700; margin: 8px 0 16px 0; color: #0f172a; letter-spacing: -0.5px; }}
        .account-details {{ border-top: 1px solid var(--border-color); pt: 16px; margin-top: 16px; font-size: 13px; color: var(--text-muted); line-height: 1.8; }}
        
        .btn-statement {{ display: inline-flex; align-items: center; gap: 8px; padding: 10px 18px; background: #ffffff; border: 1px solid var(--border-color); border-radius: 8px; color: var(--text-primary); font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.15s ease; }}
        .btn-statement:hover {{ background: #f1f5f9; border-color: #cbd5e1; }}
        
        .table-container {{ margin-top: 20px; border: 1px solid var(--border-color); border-radius: 8px; overflow: hidden; }}
        table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 13px; }}
        th {{ background: #f8fafc; padding: 12px 16px; border-bottom: 1px solid var(--border-color); color: var(--text-muted); font-weight: 600; font-size: 12px; uppercase: true; }}
        td {{ padding: 14px 16px; border-bottom: 1px solid var(--border-color); color: var(--text-primary); }}
        tr:last-child td {{ border-bottom: none; }}
        
        .badge-cat {{ display: inline-block; padding: 3px 8px; background: #f1f5f9; color: #475569; border-radius: 4px; font-size: 11px; font-weight: 500; }}
        .amt-green {{ color: #16a34a; font-weight: 600; }}
        .amt-red {{ color: #0f172a; font-weight: 500; }}
        
        .statement-view-section {{ margin-top: 24px; }}
    </style>
</head>
<body>
    <div class="navbar">
        <div class="brand-logo">
            <svg viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
            Apex Financial
        </div>
        <div class="nav-user">
            <span>Welcome, <strong>{user['name']}</strong></span>
            <a href="/login" class="logout-link">Sign out</a>
        </div>
    </div>

    <div class="main-content">
        <div class="page-header">
            <div>
                <h1>Accounts Overview</h1>
                <p>Manage primary accounts and view current activity statements.</p>
            </div>
            <button class="btn-statement" onclick="fetchStatement('{user['account_id']}')">
                <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/></svg>
                Load Account Statement
            </button>
        </div>

        <div class="card" id="statement-card">
            <div id="statement-output">
                <div style="color:var(--text-muted); font-size:14px; text-align:center; padding:30px 0;">
                    Click "Load Account Statement" above to inspect account details and history.
                </div>
            </div>
        </div>
    </div>

    <script>
        async function fetchStatement(accId) {{
            const outputDiv = document.getElementById('statement-output');
            outputDiv.innerHTML = '<div style="color:var(--text-muted); font-size:14px; padding:20px 0;">Loading account statement...</div>';

            try {{
                const res = await fetch('/api/statement?account_id=' + accId);
                const data = await res.json();

                if (data.error) {{
                    outputDiv.innerHTML = `<div style="color:#dc2626; padding:20px 0;">Error loading account data: ${{data.error}}</div>`;
                    return;
                }}

                let html = `
                    <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:20px;">
                        <div>
                            <div class="account-type">${{data.account_type}}</div>
                            <div class="account-balance">${{data.balance}}</div>
                            <div style="color:var(--text-muted); font-size:13px;">Account Owner: <strong>${{data.owner}}</strong> | Account: ${{data.account_num}}</div>
                        </div>
                        <div style="text-align:right; font-size:12px; color:var(--text-muted);">
                            Routing: ${{data.routing}}<br>
                            Status: <span style="color:#16a34a; font-weight:600;">Active</span>
                        </div>
                    </div>

                    <h4 style="font-size:14px; font-weight:600; margin-bottom:12px; color:#334155;">Recent Transactions</h4>
                    <div class="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>Date</th>
                                    <th>Description</th>
                                    <th>Category</th>
                                    <th style="text-align:right;">Amount</th>
                                </tr>
                            </thead>
                            <tbody>
                `;

                data.transactions.forEach(t => {{
                    const isCredit = t.amount.startsWith('+');
                    const amtClass = isCredit ? 'amt-green' : 'amt-red';
                    html += `
                        <tr>
                            <td style="color:var(--text-muted);">${{t.date}}</td>
                            <td><strong>${{t.desc}}</strong></td>
                            <td><span class="badge-cat">${{t.category}}</span></td>
                            <td style="text-align:right;" class="${{amtClass}}">${{t.amount}}</td>
                        </tr>
                    `;
                }});

                html += `
                            </tbody>
                        </table>
                    </div>
                `;

                outputDiv.innerHTML = html;

            }} catch (err) {{
                outputDiv.innerHTML = `<div style="color:#dc2626; padding:20px 0;">Failed to connect to banking service.</div>`;
            }}
        }}
    </script>
</body>
</html>"""
        self.send_html_response(html)

    def serve_prize_page(self):
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🎉 Congratulations! | Apex Financial</title>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        body {{ background-color: #f8fafc; color: #0f172a; display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 20px; }}
        .card {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; width: 100%; max-width: 440px; padding: 40px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); text-align: center; }}
        .prize-box {{ background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; padding: 20px; }}
        .prize-title {{ font-size: 16px; font-weight: 700; color: #166534; margin-bottom: 12px; }}
        .prize-code {{ font-family: monospace; font-size: 18px; font-weight: 700; color: #14532d; background: #dcfce7; padding: 8px 12px; border-radius: 6px; display: inline-block; }}
    </style>
</head>
<body>
    <div class="card">
        <div style="font-size: 40px; margin-bottom: 16px;">🎉</div>
        <div class="prize-box">
            <div class="prize-title">
                Congratulations! You successfully elevated your cookie role to admin!
            </div>
            <div class="prize-code">
                Prize Code: {PRIZE_CODE}
            </div>
        </div>
    </div>
</body>
</html>"""
        self.send_html_response(html)

    def serve_prize_locked_page(self, role):
        role_display = role if role else "(no role cookie found)"
        encoded_display = base64.b64encode(role.encode()).decode() if role else "—"
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>🔒 Access Denied | Apex Financial</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: 'Inter', sans-serif;
            background: #0a0a0f;
            color: #fff;
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .card {{
            background: rgba(255,255,255,0.04);
            border: 1px solid rgba(220,38,38,0.3);
            border-radius: 24px;
            padding: 48px;
            max-width: 480px;
            width: 90%;
            text-align: center;
            box-shadow: 0 0 60px rgba(220,38,38,0.1);
        }}
        .lock {{ font-size: 56px; margin-bottom: 20px; display: block; }}
        h1 {{ font-size: 28px; font-weight: 700; color: #f87171; margin-bottom: 12px; }}
        p {{ color: rgba(255,255,255,0.45); font-size: 14px; line-height: 1.7; margin-bottom: 24px; }}
        .info-box {{
            background: rgba(255,255,255,0.04);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            padding: 16px 20px;
            text-align: left;
            font-size: 13px;
            color: rgba(255,255,255,0.5);
        }}
        .info-box div {{ margin-bottom: 6px; }}
        code {{ font-family: monospace; background: rgba(255,255,255,0.1); padding: 2px 6px; border-radius: 4px; color: #fbbf24; }}
        .hint {{
            margin-top: 20px;
            font-size: 12px;
            color: rgba(255,255,255,0.2);
        }}
    </style>
</head>
<body>
    <div class="card">
        <span class="lock">🔒</span>
        <h1>Access Denied</h1>
        <p>This page is restricted to <strong>admin</strong> users only.<br>
        Your current role does not have permission to view this content.</p>
    </div>
</body>
</html>"""
        self.send_html_response(html)

def run():
    print("============================================================")
    print("  Apex Financial - Enterprise Portal Live")
    print(f"  Access URL  : http://127.0.0.1:{PORT}")
    print(f"  Client Login: http://127.0.0.1:{PORT}/login")
    print(f"  Staff Portal: http://127.0.0.1:{PORT}/portal")
    print("============================================================")
    server = HTTPServer(('0.0.0.0', PORT), ApexBankHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")

if __name__ == '__main__':
    run()
