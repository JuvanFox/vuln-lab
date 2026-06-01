#!/usr/bin/env python3
"""
VULNERABLE FTP SERVER - Anonymous access allowed
Configured for Docker NAT compatibility with passive mode.
"""
import os
import socket
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

def run_ftp():
    authorizer = DummyAuthorizer()

    # VULN: Anonymous access with full permissions
    authorizer.add_anonymous("/var/www", perm="elradfmw")

    # Also add user accounts with weak perms
    authorizer.add_user("user", "password", "/home/user", perm="elradfmw")
    authorizer.add_user("admin", "admin123", "/root", perm="elradfmw")

    handler = FTPHandler
    handler.authorizer = authorizer
    handler.banner = "Welcome to Vulnerable FTP Server"

    # Get the container's IP
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    # Passive ports: use a range to map to Docker
    handler.passive_ports = range(60000, 60010)

    # Masquerade address for NAT/Docker (try to detect or use public IP)
    # For Docker port mapping, we use 0.0.0.0 to bind all interfaces
    server = FTPServer(("0.0.0.0", 21), handler)
    server.max_cons = 256
    server.max_cons_per_ip = 10

    print(f"[FTP] FTP Server running on 0.0.0.0:21 (anonymous access enabled)")
    print(f"[FTP] Container IP: {local_ip}")
    print(f"[FTP] Passive ports: 60000-60010")
    server.serve_forever()

if __name__ == "__main__":
    run_ftp()
