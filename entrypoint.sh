#!/bin/bash

# Start SSH server
echo "[+] Starting SSH server on port 22..."
/usr/sbin/sshd

# Start FTP server in background
echo "[+] Starting FTP server on port 21..."
cd /app && python ftp_server.py &
sleep 1

# Start Flask web app on port 80
echo "[+] Starting Web Application on port 80..."
cd /app && python app.py
