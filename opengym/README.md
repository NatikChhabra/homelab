# openGym + openNutrition on this server

Set up 2026-12-23. Tailscale only: nothing is open to the internet and no router ports are forwarded.
No passwords or tokens are kept in this file.

## Addresses (Tailscale must be on)

`<tailnet-host>` is this machine's Tailscale HTTPS name: see ORIGIN in opengym/.env and APP_URL in opennutrition/.env, or the Homarr tiles.

| App | Open it at | Version (pinned) | Stack folder |
|---|---|---|---|
| openGym | https://<tailnet-host>:8444 | 1.4.7 | C:\ServerData\Stacks\opengym |
| openGym AI access (MCP) | https://<tailnet-host>:8444/mcp | same | (mcp container) |
| openNutrition | https://<tailnet-host>:8445 | 0.3.3 | C:\ServerData\Stacks\opennutrition |

- HTTPS comes from `tailscale serve` (8444 to 127.0.0.1:8099, 8445 to 127.0.0.1:8100). Check with `tailscale serve status`.
- openGym signs in only on its exact address above (it checks the origin). http://<tailscale-ip>:8099 opens the page but sign-in fails there.
- Passkeys, the barcode camera and push reminders need these HTTPS addresses.
- Health checks: openGym `/api/health`, openNutrition `/api/v1/health`. Uptime Kuma watches both; both have a Homarr tile.

## Where the data is

| What | Where |
|---|---|
| openGym (users, workouts, plans, keys) | C:\ServerData\OpenGym\data |
| openNutrition database (PostgreSQL 17) | Docker volume `opennutrition_db` |
| openNutrition meal photos | Docker volume `opennutrition_uploads` |
| openGym settings | opengym\.env (holds no secrets) |
| openNutrition settings | opennutrition\.env (holds the database password: never share or print it) |

## Backups

- Daily at 04:00 by the task "ServerData - Daily Backup" (C:\ServerData\Stacks\backup-volumes.sh), to D:\Backups (a different drive from C:). Kept 14 days.
- openGym: `OpenGym_<date>.tar.gz` (the whole data folder).
- openNutrition: `opennutrition-pgdump_<date>.tar.gz` (a pg_dump, consistent while running), plus `opennutrition_uploads_<date>.tar.gz`.
- The backups hold private data and login keys. They stay on this server only.
- Log: C:\ServerData\Stacks\backup-volumes.log. Problems (a failed backup, a drive over 85% full) are also written to C:\ServerData\Stacks\logs\ALERTS.log.

## Restore

openGym (stop it, put the folder back, start it):
```
cd C:\ServerData\Stacks\opengym
docker compose stop
# move C:\ServerData\OpenGym\data aside, then extract OpenGym_<date>.tar.gz into C:\ServerData
docker compose up -d
```

openNutrition database (from upstream docs/backup-restore.md):
```
cd C:\ServerData\Stacks\opennutrition
# extract opennutrition.dump from opennutrition-pgdump_<date>.tar.gz
docker compose stop app
docker compose exec -T db dropdb -U opennutrition opennutrition
docker compose exec -T db createdb -U opennutrition opennutrition
docker compose exec -T db pg_restore -U opennutrition -d opennutrition --no-owner < opennutrition.dump
docker compose start app
```
Restore test done 2026-12-23: restored into a temporary database, 363 foods and all 31 tables came back, the temporary database was then dropped.

## Update (only when the owner asks)

1. Read the release notes: github.com/DuarteSantos8/openGym/releases and github.com/DuarteSantos8/openNutrition/releases.
2. Back up first: `bash C:/ServerData/Stacks/backup-volumes.sh`.
3. Change the pinned tag in docker-compose.yml (openGym: all three images; openNutrition: app and tools).
4. Pull: `bash C:/ServerData/Stacks/docker-pull.sh ghcr.io/duartesantos8/<image>:<new tag>`.
5. `docker compose up -d`. openNutrition migrates its database by itself on start (AUTO_MIGRATE=true).
6. Test: both health URLs answer, sign in on the phone, open today's workout and the food diary.

Nothing updates by itself: images are pinned, and update-audit only lists updates.

## Other

- Food data: the built-in seed is loaded (363 USDA foods, 14 supplement labels). Barcode lookups use Open Food Facts.
- AI meal photos: off (AI_PROVIDER=none).
- Both apps restart by themselves (restart: always) and Docker starts at boot through the task "ServerData - Boot Start (no login needed)".
- Time zone: the containers run on Asia/Kolkata. Units and week start are per profile, in each app's Settings.
- Connect openGym to Claude Code: `powershell -ExecutionPolicy Bypass -File C:\ServerData\Stacks\opengym\connect-claude.ps1` (asks for the token, hidden).
- The old Plans page (8098) was retired: C:\ServerData\Stacks\archive\plans-retired-20261223.
