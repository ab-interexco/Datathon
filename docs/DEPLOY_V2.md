# AEGIS V2 – Deploy on the team's OVH server

Owner: tech-writer · 15 December 2026 · Branch `v2` · Decisions [D-074 … D-080](DECISIONS.md)

> **Not the chosen hosting (D-082, D-083).** The live V2 app runs on the **Render free plan + a Neon free database** (Frankfurt), at <https://aegis-v2-vys8.onrender.com>, set up with [render.yaml](../render.yaml). The models stay on the team's server and are called as an API. This page is kept as an **option, never run**: hosting AEGIS on the team's own VPS with Docker.

This page explains how the team puts AEGIS V2 on its own OVH VPS. A VPS (virtual private server) is a rented server that the team runs itself. AEGIS runs there next to the team's model service, so the app works without a laptop.

**What runs where.**
- **Docker** (a tool that runs an app in a sealed box called a *container*) runs AEGIS from the repository's [Dockerfile](../Dockerfile).
- **Caddy** (a web server that handles HTTPS and certificates by itself) already runs for the model service. It also forwards `https://<your-domain>` to AEGIS. `<your-domain>` is a placeholder for the team's address, for example `aegis.example.com`.
- **The model service** (container `aegis-api`, port 8090) is already running. AEGIS calls it over the internal Docker network. The browser never calls it.

**What is on the server.** The app, the public BIS data, the official runs, and the people the admin adds. The sealed list of known issues (`data/sealed/`, the answer key of the detection validation) is never copied there. The app refuses to start in public mode if that folder is in the container.

Files used: [deploy/docker-compose.aegis.yaml](../deploy/docker-compose.aegis.yaml), [deploy/.env.example](../deploy/.env.example), [deploy/Caddyfile.snippet](../deploy/Caddyfile.snippet). Every environment variable below was checked against the code (`api/`, `aegis/`) and the settings files that name them.

---

## Before you start

- SSH access to the VPS as a user who can run `docker` (SSH = a secure remote terminal).
- Docker with the Compose plugin on the VPS (`docker compose version` prints a version).
- The model stack is running: `docker ps` lists `aegis-api` and the Caddy container.
- A DNS **A record** for `<your-domain>` that points to the VPS address. Caddy needs it to get the HTTPS certificate.
- The model service access key. It is the same value the model service expects in its `X-Api-Key` header. Keep it out of chats, tickets and git.
- Read access to the git repository from the VPS (a deploy key or a personal access token).
- **The `v2` branch must be committed and pushed**, including the rebuilt interface in `web/dist`. The image copies `web/dist` as it is and does not build it.

---

## 1. Get the code (branch v2, without the sealed list of known issues)

Clone the `v2` branch (`git clone -b v2`). The sealed list of known issues (`data/sealed/`) is in git, and it must not sit on the server, not even outside the container. So clone without checking files out, then use a *sparse checkout*, which fetches everything except that folder.

```bash
cd /opt                                   # or any folder you use for apps
git clone -b v2 --no-checkout <repo-url> aegis
cd aegis
git sparse-checkout set --no-cone '/*' '!/data/sealed/'
git checkout v2
ls data                                   # must NOT list "sealed"
```

`<repo-url>` is the HTTPS or SSH address of the team's repository.

## 2. Files to copy

Only one file is created by hand on the server: `deploy/.env`. Everything else comes from git.

| File | Where it comes from | In git? |
|---|---|---|
| `Dockerfile`, `.dockerignore` | git | yes |
| `deploy/docker-compose.aegis.yaml` | git | yes |
| `deploy/Caddyfile.snippet` | git (copied into the Caddyfile of the model stack in step 8) | yes |
| `deploy/.env` | `cp deploy/.env.example deploy/.env`, then fill in | **never** |
| `render.yaml` | **v1 only** (Render, branch v1, team passcode). Not used for V2 on the VPS | yes |

Do **not** copy these from the team PC: `secrets.local.env` (team PC only), `users/` (the server starts with its own accounts), `governance/`, `data/sealed/`, `data/raw/`. `.gitignore` and `.dockerignore` already leave out `.env`, `deploy/.env` and `users/`.

## 3. Fill in `deploy/.env`

```bash
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env                     # only you can read it
nano deploy/.env                          # or vi
```

| Variable | Value | Read by | Why |
|---|---|---|---|
| `AEGIS_MODELS_NETWORK` | name of the model stack network (`docker network ls`) | the compose file only | AEGIS joins this existing network, so it can reach `aegis-api` and Caddy can reach AEGIS |
| `AEGIS_MODEL_API_KEY` | the model service key | `api/model_service.py` through `api_key_env` in [config/model_service_settings_v1.4.yaml](../config/model_service_settings_v1.4.yaml) (V2 default; earlier versions kept) | Sent as `X-Api-Key`. Never logged, never written to a run, never returned |
| `AEGIS_MODEL_SERVICE_URL` | `http://aegis-api:8090` | `api/model_service.py` (`base_url_env`) | Internal address of the service. It replaces the public `https://ia.blueseatra.com` of the settings |
| `AEGIS_MODEL_SERVICE_PREFIX` | empty, or `/aegis`, decided in step 6 | `api/model_service.py` (`path_prefix_env`) | Path before `/health`, `/models`, `/predict/...`. **Empty value = no prefix. Missing line = `/aegis`** (the settings value) |
| `AEGIS_USERS_DIR` | `/app/users` (keep this path: it exists in the image and belongs to the app user, so the volume is writable; a new path such as `/data/users` would be owned by root) | `api/accounts.py` (`users_dir_env` in [config/accounts_settings_v1.1.yaml](../config/accounts_settings_v1.1.yaml), the default; v1.0 kept) | Where the accounts are kept: the `aegis-users` volume |
| `AEGIS_TRUST_PROXY` | `1` | `api/accounts.py` (`trust_proxy_env`) | Caddy is a trusted proxy: AEGIS reads `X-Forwarded-Proto` and `X-Forwarded-For` |
| `AEGIS_SESSION_SECRET` | **set it:** a long random value (`openssl rand -hex 32`) | `api/accounts.py`, `api/public_mode.py` (`session_secret_env` in [config/deploy_settings_v1.1.yaml](../config/deploy_settings_v1.1.yaml)) | Signs the sign-in cookie. Set, a restart or rebuild does not sign everybody out. (If empty, AEGIS falls back to the random key kept in the users volume, `users/session.key`.) Changing it later signs everybody out |
| `AEGIS_ALLOWED_HOSTS` | `<your-domain>` (a full URL is accepted too; several names comma-separated) | `api/public_mode.py` (`allowed_hosts_env` in [config/deploy_settings_v1.1.yaml](../config/deploy_settings_v1.1.yaml), D-080) | Public mode answers only to known host names. Without this line every page says "This address is not allowed for this application." (HTTP 400) |
| `AEGIS_PUBLIC_MODE` | `1` | `api/public_mode.py` | Already set by the Dockerfile. Public mode: sealed list of known issues refused, other people's emails masked, security headers. Settings changes are allowed online with four-eyes approval (deploy settings v1.1, the default, D-080) |

Not needed on the server: `PORT` (the image listens on 8000), `AEGIS_BIND_HOST` (the Dockerfile binds `0.0.0.0` itself), `AEGIS_MODEL_SERVICE_SETTINGS`, `AEGIS_ACCOUNTS_SETTINGS`, `AEGIS_DEPLOY_SETTINGS`, `AEGIS_IDENTITY_SETTINGS`, `AEGIS_APP_SETTINGS`, `AEGIS_IMPORT_SETTINGS`, `AEGIS_RUNS_DIR`, `AEGIS_IMPORTS_DIR` (optional overrides for other settings files or folders). `AEGIS_EDITOR_PASSCODE` (the old team passcode) is no longer used in V2.

## 4. Build and start

From the repository folder:

```bash
docker compose -f deploy/docker-compose.aegis.yaml up -d --build
docker compose -f deploy/docker-compose.aegis.yaml ps     # wait for "healthy" (about 30 s)
```

The first build downloads Python packages and takes a few minutes. The compose file:
- builds the image from the repository [Dockerfile](../Dockerfile) (Python 3.12, app user `aegis`, port 8000, health check on `/api/health`);
- joins the existing network named in `AEGIS_MODELS_NETWORK`;
- opens **no public port**. Only Caddy reaches the app (step 8).

If compose says `Set AEGIS_MODELS_NETWORK in deploy/.env`, or that the network "could not be found", fix the name in step 3.

## 5. Persistent volumes

A *volume* is storage that Docker keeps when the container is rebuilt or restarted. The compose file creates four named volumes:

| Volume | Path in the container | What it keeps |
|---|---|---|
| `aegis-runs` | `/app/runs` | every check and its proof folder, including `model_opinions.jsonl` and `reviews.jsonl` |
| `aegis-users` | `/app/users` | `users.json`, `users_log.jsonl` (every account change, append-only), `session.key` |
| `aegis-imported` | `/app/data/imported` | uploaded CSV files |
| `aegis-reviewer-time` | `/app/reviewer_time` | reviewer timing test sessions |

**Not on volumes, on purpose:** `config/` and `governance/` (settings change log, four-eyes approvals, active profile). A volume over `config/` would hide the new settings files of later releases. See step 7: settings changes made on the server are reset at the next rebuild.

On the first start, Docker fills empty volumes from the image. For example, `aegis-runs` receives the official runs. Later rebuilds do **not** replace what is in a volume. So new official runs in git reach the server only if you copy them into the volume, or start from a new volume.

## 6. Find the model service prefix (empty or `/aegis`)

The public address `https://ia.blueseatra.com/aegis` has an `/aegis` prefix. That prefix is usually added by Caddy, so inside the network the service may answer at its root. Test it from inside the AEGIS container. The key is read from the container's environment, so it never appears in your shell history:

```bash
docker compose -f deploy/docker-compose.aegis.yaml exec aegis-app python -c "
import os, urllib.request as u
for path in ('/health', '/aegis/health'):
    req = u.Request('http://aegis-api:8090' + path, headers={'X-Api-Key': os.environ['AEGIS_MODEL_API_KEY']})
    try:
        print(path, u.urlopen(req, timeout=5).status)
    except Exception as e:
        print(path, 'no:', e)
"
```

- `/health 200` → keep `AEGIS_MODEL_SERVICE_PREFIX=` (empty).
- `/aegis/health 200` → set `AEGIS_MODEL_SERVICE_PREFIX=/aegis`.
- Neither answers → `aegis-api` is not on the same network, or the name or port differs. Check with `docker inspect aegis-api --format '{{json .NetworkSettings.Networks}}'`.

After changing `deploy/.env`, apply it with `docker compose -f deploy/docker-compose.aegis.yaml up -d` (this recreates the container; the volumes stay).

## 7. Your domain must be accepted by public mode

Public mode answers only to the host names in `allowed_hosts` of [config/deploy_settings_v1.1.yaml](../config/deploy_settings_v1.1.yaml): `*.trycloudflare.com`, `*.onrender.com`, `localhost` and `127.0.0.1`. It also accepts the names in the environment variable **`AEGIS_ALLOWED_HOSTS`** (D-080). So `deploy/.env` must contain `AEGIS_ALLOWED_HOSTS=<your-domain>` (step 3). If it is missing or misspelt, every page answers **"This address is not allowed for this application."** (HTTP 400).

Settings v1.1 is the default (`api/public_mode.py`). v1.0 is kept unchanged and is not used unless `AEGIS_DEPLOY_SETTINGS` names it.

**Settings changes made on the server reset when you rebuild; to keep one, make it in git.** With settings v1.1, settings changes are allowed online: an analyst asks, a different approver approves (four-eyes). The approved change writes a new profile file in `/app/config/` and a line in `/app/governance/`. Neither folder is a volume (step 5). So the change, and the log that names it, last only until the next rebuild (step 10). After the rebuild AEGIS is back to the settings in git. **For the demo this is accepted. Make lasting settings changes in git:** on the team PC, through **Settings & changes**, then commit the new profile file and push it.

**Fallback only.** If `AEGIS_ALLOWED_HOSTS` cannot be set, Caddy can send `Host: localhost` to AEGIS instead (the commented `header_up Host localhost` line in [deploy/Caddyfile.snippet](../deploy/Caddyfile.snippet)). Caddy serves only `<your-domain>`, so the host is still checked, by Caddy.

## 8. Connect Caddy

1. Check that `deploy/.env` has `AEGIS_ALLOWED_HOSTS=<your-domain>` (step 7).
2. Open the Caddyfile of the model stack (where `ia.blueseatra.com` is configured).
3. Paste the block of [deploy/Caddyfile.snippet](../deploy/Caddyfile.snippet) and replace `<your-domain>`:

   ```
   <your-domain> {
       encode gzip
       reverse_proxy aegis-app:8000 {
           header_up -CF-Connecting-IP
       }
   }
   ```

   - `aegis-app:8000` is the container name and port of the compose file.
   - `header_up -CF-Connecting-IP` removes a header that visitors could fake to get round the sign-in brake. Delete this line only if the domain is proxied by Cloudflare.
   - The snippet also has an optional, commented `basic_auth` block. It adds a shared password in front of AEGIS, because AEGIS sign-in is by email only.
4. Reload Caddy (the container name may differ): `docker exec <caddy-container> caddy reload --config /etc/caddy/Caddyfile`.
5. If Caddy runs on the host and not in Docker, use `reverse_proxy 127.0.0.1:8000` and uncomment the `ports` lines in the compose file.

Check: `curl -s https://<your-domain>/api/health` answers `{"ok": true, ...}`.

## 9. First sign-in (superadmin)

1. Open `https://<your-domain>`. The sign-in page asks for an email. There is no password.
2. Type **`admin@societe-generale.fr`**. This is the superadmin. AEGIS creates it by itself on the first start ([API.md](API.md) §15).
3. Go to **Settings → Access management** (French: **Gestion d'accès**). Add each team member with an `@societe-generale.fr` email and their roles: viewer, reviewer, analyst, approver. Only the superadmin can give the admin role.
4. Check the model service: **Settings → Model service → Check connection** should say **Reachable**.

From the command line (same result):

```bash
docker compose -f deploy/docker-compose.aegis.yaml exec aegis-app python -m aegis users list
docker compose -f deploy/docker-compose.aegis.yaml exec aegis-app python -m aegis users add first.last@societe-generale.fr --roles reviewer
```

> **Known risk – say it plainly.** Signing in is **identification, not proof of identity** (D-078). Anyone who knows the address of the site and types an allowed email is signed in as that person. That includes `admin@societe-generale.fr`. The user accepted this for the demo. Ways to reduce it: share the address only with the people who need it, turn on the optional `basic_auth` block in Caddy, and deactivate or delete accounts after the demo. Real sign-in (company single sign-on) is a next step ([ROADMAP_V2.md](ROADMAP_V2.md)).

## 10. Update to a new version

```bash
cd /opt/aegis
git pull                                                     # branch v2; data/sealed stays excluded
docker compose -f deploy/docker-compose.aegis.yaml up -d --build
docker compose -f deploy/docker-compose.aegis.yaml ps        # wait for "healthy"
```

The volumes are kept, so accounts, checks and decisions survive. Settings changes made on the server since the last rebuild are reset (step 7). If `deploy/.env.example` gained a new line, copy it into `deploy/.env`.

## 11. Backups

Back up the four volumes, at least before each update. Example for one volume (repeat for each name in step 5):

```bash
mkdir -p /opt/aegis-backups
docker run --rm -v aegis-runs:/data:ro -v /opt/aegis-backups:/backup alpine \
  tar czf /backup/aegis-runs-$(date +%Y%m%d-%H%M).tgz -C /data .
```

Restore into an empty volume (with the app stopped):

```bash
docker run --rm -v aegis-runs:/data -v /opt/aegis-backups:/backup alpine \
  sh -c "cd /data && tar xzf /backup/aegis-runs-<date>.tgz"
```

Keep `deploy/.env` in a safe place too (a password manager), not in the backup folder of the server.

## 12. Logs

```bash
docker compose -f deploy/docker-compose.aegis.yaml logs -f --tail 200 aegis-app
```

The log never contains the model service key. A failed model call is also written, with its plain message, in `model_opinions.jsonl` of the run.

## 13. Stop

```bash
docker compose -f deploy/docker-compose.aegis.yaml down        # stops and removes the container; volumes kept
docker compose -f deploy/docker-compose.aegis.yaml up -d       # starts again
```

Do **not** use `down -v`: it deletes the volumes (checks, decisions, accounts). To take the site off the internet, also remove the `<your-domain>` block from the Caddyfile and reload Caddy.

## 14. If something goes wrong

| What you see | Likely cause | What to do |
|---|---|---|
| "This address is not allowed for this application." | Public mode does not know your domain | `AEGIS_ALLOWED_HOSTS=<your-domain>` in `deploy/.env` (step 7), then `up -d` |
| Caddy answers 502 | AEGIS not running or not on the network | `docker compose ... ps`, `logs`; check `AEGIS_MODELS_NETWORK` |
| "Public mode refused to start: these folders must not be on the server: data/sealed" | the sealed list of known issues got into the image | rebuild from a sparse checkout (step 1); `.dockerignore` must exclude `data/sealed` |
| "The model service is not set up on this computer (no access key)." | `AEGIS_MODEL_API_KEY` empty or missing | step 3, then `up -d` |
| "The model service could not be reached …" | wrong URL, prefix or network | step 6 |
| "The model service did not accept the access key." | wrong key | fix the key in `deploy/.env`, then `up -d` |
| "This email has no access to AEGIS. Ask your administrator." | the person was not added, or was deactivated or deleted | Settings → Access management (reactivate, or add again) |
| Everybody signed out after an update | `AEGIS_SESSION_SECRET` not set or changed, or the `aegis-users` volume was lost | set the secret once and keep it; keep the volume |
| "Settings can only be changed on the team PC." | the server uses deploy settings v1.0 (`AEGIS_DEPLOY_SETTINGS` points to it) | remove `AEGIS_DEPLOY_SETTINGS` so v1.1 is used |
| After an update, a settings change made on the server is gone | expected: `config/` and `governance/` are not volumes (step 7) | make lasting settings changes in git |
| "The sealed list of known issues is not on this server. Compare on the team PC." | the sealed list is never on the server | expected: the stored detection validation results still show |

Limits of the deployment: [LIMITATIONS.md](LIMITATIONS.md) §0. Not tested here: this guide was written from the code and settings. The compose file was checked as valid YAML, but Docker was not available on the team PC to run it.

## 15. Render (free) + Neon (free) – nothing lost on restart or sleep (D-083)

Render's free plan has a temporary disk: without a database, people, checks, decisions and imports disappear when the service restarts or wakes up. AEGIS can keep them in a free Neon Postgres database ([API.md](API.md) §16).

1. In Neon, create a project and copy its connection string (`postgresql://…?sslmode=require`).
2. In the Render dashboard, service `aegis-v2` → Environment, set **`DATABASE_URL`** to that string (`render.yaml` declares it with `sync: false`: it is never in git). Keep `AEGIS_SESSION_SECRET` (generated by Render) so sign-ins survive a restart.
3. Deploy. On start the log shows `Persistence: N file(s) restored from the storage database`; the first start sends the official runs (about 20 MB).
4. Check as an administrator: `GET /api/persistence/status` → `enabled: true`, `last_error: null`.

Environment names: `DATABASE_URL` (connection string, secret), `AEGIS_SESSION_SECRET`, optional `AEGIS_PERSISTENCE_SETTINGS` (another settings file). On the team PC, leave `DATABASE_URL` unset.
