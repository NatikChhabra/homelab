# Kali runbook (tool-to-task lookup)

Scope: the harness is locked to your lab only (192.168.56.0/24, localhost, plus any ranges you add in harness.py). THM/HTB boxes are practised on the VM directly, not through these tools (the harness refuses non-lab targets). Recon first, ask before anything that changes a target. The harness runs read-only tools freely; login attacks (hydra, wpscan password mode) need the user's approval.

Recon / enumeration (read-only, no approval):
- Full staged assessment (recommended first step): `harness.py assess TARGET` (top-1000 + versions, all-port sweep, UDP top-50, OS, per-service enum, banner + searchsploit leads, verify, report)
- Port/service scan: `nmap -sV TARGET` (full ports: add `-p-`). Read-only NSE only, e.g. `nmap --script ssh2-enum-algos,http-headers,ssl-cert,ssl-enum-ciphers -p PORT TARGET`. Note: `-sC` and `-A` are refused by the harness (they pull in intrusive scripts); name read-only scripts explicitly.
- Web fingerprint: `whatweb -a 1 http://TARGET:PORT`
- Web dir/file enum: `ffuf -u http://TARGET:PORT/FUZZ -w /usr/share/wordlists/dirb/common.txt -mc 200,204,301,302,307,401,403` OR `gobuster dir -u http://TARGET -w /usr/share/wordlists/dirb/common.txt`
- Web vuln sweep: `nikto -h http://TARGET:PORT`
- SMB enum: `enum4linux-ng -A TARGET` ; `smbclient -L //TARGET -N`
- SSH config/algorithm audit: `ssh-audit -p 22 TARGET`
- Known-exploit lookup (offline, no target): `searchsploit PRODUCT VERSION` (e.g. `searchsploit vsftpd 2.3.4`)

WordPress (wpscan is gated — all wpscan runs need the user's approval):
- WP enumeration: `wpscan --url http://TARGET --no-update --enumerate vp,vt,u`
- WP login attack: `wpscan --url http://TARGET --no-update --usernames admin --passwords /usr/share/wordlists/rockyou.txt` (use wpscan, not raw hydra http-post-form, for WordPress)

Login attacks (INTRUSIVE — needs the user's approval each time):
- Login brute HTTP form (non-WordPress): `hydra -L users.txt -P /usr/share/wordlists/rockyou.txt TARGET http-post-form "/login:user=^USER^&pass=^PASS^:F=incorrect"`
- Login brute SSH: `hydra -L users.txt -P rockyou.txt ssh://TARGET`
- Login brute FTP: `hydra -L users.txt -P rockyou.txt ftp://TARGET`

Offline (no target, no approval):
- Hash crack: `john --wordlist=/usr/share/wordlists/rockyou.txt hash.txt` OR `hashcat -m MODE hash.txt rockyou.txt`

Wordlists: `/usr/share/wordlists` and `/usr/share/seclists`
