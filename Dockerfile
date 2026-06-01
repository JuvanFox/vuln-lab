# Vulnerable Docker Machine v2 - Advanced Pentesting Lab
# INTENTIONALLY VULNERABLE - DO NOT DEPLOY IN PRODUCTION!

FROM python:3.11-slim

LABEL description="Advanced intentionally vulnerable machine for pentesting practice"
LABEL author="Security Lab"

# Install all system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        openssh-server \
        openssh-client \
        netcat-openbsd \
        iputils-ping \
        curl \
        wget \
        vim \
        nano \
        sudo \
        netcat-traditional \
        cron \
        ca-certificates \
        && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# =====================
# SSH SETUP
# =====================
RUN useradd -m admin && \
    useradd -m user && \
    useradd -m test && \
    useradd -m developer && \
    useradd -m backup_ops && \
    echo 'root:toor' | chpasswd && \
    echo 'admin:admin123' | chpasswd && \
    echo 'user:password' | chpasswd && \
    echo 'test:test' | chpasswd && \
    echo 'developer:devpass123' | chpasswd && \
    echo 'backup_ops:backup2024' | chpasswd

RUN sed -i 's/#PermitRootLogin prohibit-password/PermitRootLogin yes/' /etc/ssh/sshd_config && \
    sed -i 's/#PasswordAuthentication yes/PasswordAuthentication yes/' /etc/ssh/sshd_config && \
    sed -i 's/#Port 22/Port 22/' /etc/ssh/sshd_config

# =====================
# FLAGS (for CTF challenges)
# =====================
RUN mkdir -p /var/www /var/www/.secret /var/backups /opt/notes

# Flag 1: Web root discovery
RUN echo "FLAG{web_r00t_d1sc0v3ry}" > /var/www/flag.txt

# Flag 2: Hidden directory
RUN echo "FLAG{h1dd3n_d1r_brut3f0rc3}" > /var/www/.secret/flag.txt

# Flag 3: SQL Injection
RUN echo "FLAG{sql_1nj3ct10n_m4st3r}" > /root/sql_flag.txt

# Flag 4: Command Injection
RUN echo "FLAG{cmd_1nj3ct10n_0wn3d}" > /root/cmd_flag.txt

# Flag 5: Privilege Escalation
RUN echo "FLAG{pr1v_3sc4l4t10n_c0mpl3t3}" > /root/root.txt && chmod 600 /root/root.txt

# Flag 6: Stored XSS
RUN echo "FLAG{st0r3d_xss_m4st3r}" > /root/xss_flag.txt

# Flag 7: File Upload RCE
RUN echo "FLAG{fil3_upload_rce}" > /root/upload_flag.txt

# Flag 8: SSTI
RUN echo "FLAG{sst1_expl01t3r}" > /root/ssti_flag.txt

# Flag 9: XXE
RUN echo "FLAG{xx3_m4st3r}" > /root/xxe_flag.txt

# Flag 10: JWT Forgery
RUN echo "FLAG{jwt_f0rg3ry}" > /root/jwt_flag.txt

# Flag 11: Race Condition
RUN echo "FLAG{rac3_w1nn3r}" > /root/race_flag.txt

# Flag 12: Backup exposure
RUN echo "FLAG{b4ckup_g00fy}" > /var/backups/flag.txt

# Flag 13: Notes exposure
RUN echo "FLAG{n0t3s_l34k}" > /opt/notes/admin_notes.txt

# Additional flags for the gamified challenge system
RUN echo "FLAG{api_l34k}" > /root/api_flag.txt && \
    echo "FLAG{pwd_r3s3t}" > /root/pwd_reset_flag.txt && \
    echo "FLAG{h0st_h34d3r}" > /root/host_header_flag.txt && \
    echo "FLAG{d3bug_l34k}" > /root/debug_flag.txt && \
    echo "FLAG{lfi_m4st3r}" > /root/lfi_flag.txt && \
    echo "FLAG{r3fl3ct3d_xss}" > /root/xss_reflected_flag.txt && \
    echo "FLAG{0p3n_r3d1r3ct}" > /root/open_redirect_flag.txt && \
    echo "FLAG{ssrf_m4st3r}" > /root/ssrf_flag.txt && \
    echo "FLAG{csrf_pwn3d}" > /root/csrf_flag.txt && \
    echo "FLAG{m4ss_4ss1gn}" > /root/mass_assign_flag.txt && \
    echo "FLAG{idor_pr0fil3}" > /root/idor_profile_flag.txt && \
    echo "FLAG{idor_pr0duct}" > /root/idor_product_flag.txt && \
    echo "FLAG{p4th_tr4v3rs4l}" > /root/path_traversal_flag.txt && \
    echo "FLAG{idor_t1ck3t}" > /root/idor_ticket_flag.txt && \
    echo "FLAG{bl1nd_sql1}" > /root/blind_sqli_flag.txt && \
    echo "FLAG{n0sql_1nj3ct}" > /root/nosql_flag.txt && \
    echo "FLAG{ssh_r00t}" > /root/ssh_flag.txt && \
    echo "FLAG{suid_expl01t}" > /root/suid_flag.txt && \
    echo "FLAG{sud0_br0k3}" > /root/sudo_flag.txt && \
    echo "FLAG{ftp_4n0nym0us}" > /root/ftp_flag.txt && \
    echo "FLAG{cr0n_pr1v3sc}" > /root/cron_flag.txt && \
    echo "FLAG{p4th_h1j4ck}" > /root/path_hijack_flag.txt && \
    echo "FLAG{p4sswd_wr1t3}" > /root/passwd_flag.txt && \
    echo "FLAG{admin_cookie_hijack}" > /root/admin_cookie_flag.txt

# Handbook key file (discoverable via LFI/path traversal)
RUN printf "Handbook Key: opensecret\n\nFlag: FLAG{h4ndb00k_k3y_f0und}\n" > /var/www/handbook_key.txt

# =====================
# PYTHON APP SETUP
# =====================
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY ftp_server.py .
COPY init_db.py .
COPY templates/ ./templates/
COPY static/ ./static/
COPY uploads/ ./uploads/

# =====================
# PRIVILEGE ESCALATION PATHS
# =====================

# Sudo misconfigurations
RUN echo "user ALL=(ALL) NOPASSWD: /usr/bin/vim" >> /etc/sudoers && \
    echo "admin ALL=(ALL) NOPASSWD: /usr/bin/nano" >> /etc/sudoers && \
    echo "developer ALL=(ALL) NOPASSWD: /usr/bin/python3 /app/*.py" >> /etc/sudoers && \
    echo "backup_ops ALL=(ALL) NOPASSWD: /bin/tar" >> /etc/sudoers

# SUID binary
RUN echo '#!/bin/bash\ncat /root/root.txt' > /usr/local/bin/readflag && \
    chmod +x /usr/local/bin/readflag && \
    chmod u+s /usr/local/bin/readflag

# World-writable /etc/passwd backup (privesc via passwd write)
RUN cp /etc/passwd /etc/passwd.bak && \
    chmod 777 /etc/passwd.bak

# Writable script in PATH (PATH hijacking)
RUN echo '#!/bin/bash\necho "Backup script placeholder"' > /usr/local/bin/backup && \
    chmod 777 /usr/local/bin/backup

# =====================
# CRON JOBS (Privilege Escalation)
# =====================
RUN echo '#!/bin/bash\ncp /root/root.txt /tmp/root_flag_backup.txt 2>/dev/null; chmod 777 /tmp/root_flag_backup.txt 2>/dev/null' > /etc/cron.daily/flag_sync && \
    chmod +x /etc/cron.daily/flag_sync

# A cron job running as root that executes a user-writable script
RUN echo '#!/bin/bash\nchown root:root /home/developer/* 2>/dev/null' > /usr/local/bin/cleanup.sh && \
    chmod +x /usr/local/bin/cleanup.sh && \
    echo '*/5 * * * * root /usr/local/bin/cleanup.sh' > /etc/cron.d/cleanup && \
    chmod 0644 /etc/cron.d/cleanup

# Make /home/developer/scripts writable for PATH hijacking via cron
RUN mkdir -p /home/developer/scripts && \
    chown developer:developer /home/developer/scripts && \
    chmod 777 /home/developer/scripts

# =====================
# BACKUP FILES (Info Disclosure)
# =====================
RUN cp /app/app.py /app/app.py.bak && \
    cp /app/app.py /app/app.py.old && \
    echo "# Backup config\nDB_PASSWORD = 'supersecretdbpass'\nAPI_KEY = 'sk-1234567890abcdef'\nSECRET = 'super_s3cr3t_k3y!'" > /var/www/config.php.bak && \
    echo "# Old version" > /var/www/.htaccess.old

# =====================
# EXPOSED PORTS
# =====================
EXPOSE 80
EXPOSE 22
EXPOSE 21
EXPOSE 5000
EXPOSE 60000-60010

# =====================
# ENTRYPOINT
# =====================
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
