# VulnLab — Advanced Pentesting Practice Lab

A deliberately vulnerable Docker-based web application containing **20+ intentional security vulnerabilities** for ethical hacking and penetration testing practice.

> ⚠️ **WARNING**: This application is intentionally vulnerable. **DO NOT DEPLOY IN PRODUCTION** or expose to untrusted networks.

---

## 🚀 Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/engine/install/) & [Docker Compose](https://docs.docker.com/compose/install/)

### Run the Lab

```bash
# Start the vulnerable machine
docker compose up -d --build

# Services are now running:
#   Web App:  http://localhost:80
#   SSH:      localhost:2222
#   FTP:      localhost:2221
```

### Stop the Lab

```bash
docker compose down
```

---

## 🎯 Vulnerabilities & Challenges

| # | Challenge | Type | Difficulty | Points |
|---|-----------|------|------------|--------|
| 1 | SQL Injection (Login Bypass) | SQLi | ⭐ | 5 |
| 2 | Stored XSS (Guestbook) | XSS | ⭐ | 5 |
| 3 | Reflected XSS (Search) | XSS | ⭐ | 5 |
| 4 | Command Injection (Ping) | Cmd Injection | ⭐⭐ | 10 |
| 5 | IDOR (Transfer Funds) | IDOR | ⭐⭐ | 10 |
| 6 | File Upload (Reverse Shell) | File Upload | ⭐⭐ | 10 |
| 7 | Path Traversal (File Reader) | LFI | ⭐⭐ | 10 |
| 8 | SSTI (Template Injection) | SSTI | ⭐⭐⭐ | 15 |
| 9 | XML External Entity (XXE) | XXE | ⭐⭐⭐ | 15 |
| 10 | SQL Injection (Search Users) | SQLi | ⭐⭐ | 10 |
| 11 | Hardcoded Credentials | Info Disc | ⭐ | 5 |
| 12 | Weak JWT Secret (JWT Forgery) | JWT | ⭐⭐⭐ | 15 |
| 13 | Admin Cookie Hijack | Cookie | ⭐⭐ | 10 |
| 14 | Insecure Direct Object Reference (API) | IDOR | ⭐⭐ | 10 |
| 15 | SQL Injection (Product Edit) | SQLi | ⭐⭐⭐ | 15 |
| 16 | Session Fixation | Session | ⭐⭐ | 10 |
| 17 | Race Condition (Transfer) | Race Cond | ⭐⭐⭐⭐ | 20 |
| 18 | API Token Leak | Info Disc | ⭐⭐ | 10 |
| 19 | Backup File Exposure | Info Disc | ⭐⭐ | 10 |
| 20 | Debug Endpoint Leak | Info Disc | ⭐⭐ | 10 |
| 21 | SUID Exploitation | Priv Esc | ⭐⭐⭐⭐ | 15 |
| 22 | Root Flag (Full Priv Esc) | Priv Esc | ⭐⭐⭐⭐⭐ | 25 |

---

## 🧰 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Web Framework** | Flask (Python 3.11) |
| **Database** | SQLite3 |
| **Container** | Docker |
| **SSH Server** | OpenSSH |
| **FTP Server** | Custom Python FTP |

## 📁 Project Structure

```
vulnlab/
├── docker-compose.yml      # Docker Compose config
├── Dockerfile              # Multi-stage Docker build
├── app.py                  # Main Flask app (intentionally vulnerable)
├── ftp_server.py           # FTP server for exploitation practice
├── init_db.py              # Database initialization
├── entrypoint.sh           # Container startup script
├── requirements.txt        # Python dependencies
├── .gitignore
├── README.md
├── flag/                   # Flag directory (capture flags here)
│   └── .gitkeep
├── static/
│   └── style.css
├── templates/              # Jinja2 HTML templates
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── admin.html
│   ├── challenges.html
│   ├── leaderboard.html
│   ├── profile.html
│   ├── search.html
│   ├── search_users.html
│   ├── products.html
│   ├── product_detail.html
│   ├── edit_product.html
│   ├── transfer.html
│   ├── tickets.html
│   ├── ticket_detail.html
│   ├── ping.html
│   ├── upload.html
│   ├── readfile.html
│   ├── ssti.html
│   ├── xml_parser.html
│   ├── guestbook.html
│   ├── forgot_password.html
│   ├── password_reset.html
│   ├── handbook.html
│   └── admin_game.html
├── uploads/                # File upload directory (runtime)
│   └── readme.txt
└── backup/                 # Backup files for exploitation
```

## 🔧 Infrastructure Details

### Ports
| Port | Service |
|------|---------|
| `80` | Web Application (Flask) |
| `2222` | SSH Server |
| `2221` | FTP Server |

### Default Credentials
- **Admin**: `admin` / `admin123`
- **User**: `user1` / `password123`

### Flag Format
All flags follow the format: `FLAG{description_of_vulnerability}`

Flags can be submitted through the web app at the `/submit_flag` endpoint or the challenge dashboard.

---

## 🛡️ Disclaimer

This lab is created **for educational purposes only**. It is designed to be used in:
- Security training and workshops
- CTF competitions
- Personal pentesting practice
- Classroom environments

Always ensure you have proper authorization before testing against any systems you do not own.

---

## 📜 License

MIT — For educational use only.
