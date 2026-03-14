# 🎸 Rock & Roll Bingo AI Dashboard

Agentic AI Spotify dashboard for Rock & Roll Bingo nights.  
Deployed as a single Docker container on a GCP Compute Engine VM — no nginx, no reverse proxy, no Terraform, no Makefile.

---

## Architecture

```
Your laptop                    GCP Compute Engine VM
                               (e2-micro · Debian 12 · $7/mo)
  deploy.sh          SSH/SCP  ┌──────────────────────────────┐
  docker build  ─────────────▶│  docker compose up           │
  gcloud scp                  │                              │
                              │  ┌────────────────────────┐  │
  Browser        :8888        │  │  rockbingo container   │  │
  ─────────────────────────── │  │  FastAPI + uvicorn     │  │
                              │  │  port 8888             │  │
                              │  └────────────────────────┘  │
                              └──────────────────────────────┘
                                       │           │
                                  Spotify API  Anthropic API
```

One container. One port. GCP firewall rule lets traffic in. That's it.

---

## Files

```
rockbingo/
├── main.py                 # FastAPI app — Spotify + AI agent
├── Dockerfile              # Multi-stage Python 3.12 image
├── docker-compose.yml      # Single service, port 8888
├── requirements.txt        # fastapi, uvicorn, httpx, python-dotenv
├── deploy.sh               # Build → SCP → run on GCP VM
├── teardown.sh             # Delete VM + firewall when done
├── .env.example            # Config template
├── .gitignore
└── templates/
    └── dashboard.html      # Dashboard UI
```

---

## Setup

### 1. Create a Spotify App

Go to https://developer.spotify.com/dashboard → Create App.  
Add `http://YOUR_VM_IP:8888/callback` as a Redirect URI (you'll fill in the IP after deploy).

### 2. Configure .env

```bash
cp .env.example .env
```

Edit `.env`:
```
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://YOUR_VM_IP:8888/callback   # update after deploy
ANTHROPIC_API_KEY=your_anthropic_key                   # optional, enables AI
GCP_PROJECT_ID=your-gcp-project-id
GCP_ZONE=us-central1-a
```

### 3. Authenticate gcloud

```bash
gcloud auth login
gcloud auth application-default login
```

### 4. Deploy

```bash
chmod +x deploy.sh
./deploy.sh
```

The script will:
1. Enable the Compute Engine API
2. Open port 8888 via a firewall rule
3. Create an `e2-micro` VM with Docker pre-installed via startup script
4. Build the Docker image locally
5. SCP the image + files to the VM
6. Start the container with `docker compose up -d`
7. Print your dashboard URL and the Spotify Redirect URI to register

### 5. Register the Redirect URI

Copy the `http://<VM_IP>:8888/callback` URL the deploy script prints and add it to your Spotify App settings at https://developer.spotify.com/dashboard.

### 6. Open the dashboard

```
http://<VM_IP>:8888
```

Click **Connect Spotify**, authorize, make sure Spotify is playing on a device, and rock on. 🎸

---

## Day-to-day commands

### View logs
```bash
gcloud compute ssh rockbingo-vm --zone=us-central1-a \
  --command='docker logs -f rockbingo'
```

### SSH to VM
```bash
gcloud compute ssh rockbingo-vm --zone=us-central1-a
```

### Restart the container
```bash
gcloud compute ssh rockbingo-vm --zone=us-central1-a \
  --command='docker compose -f /opt/rockbingo/docker-compose.yml restart'
```

### Redeploy after code changes
```bash
./deploy.sh
```

The script is fully idempotent — re-running it rebuilds the image, SCPs the new version, and restarts the container.

### Stop billing (tear down everything)
```bash
./teardown.sh
```

---

## ngrok (optional — for a public URL without a domain)

If you want a public HTTPS URL without pointing a domain at the VM, run ngrok as a second container alongside the app:

```bash
# On the VM
gcloud compute ssh rockbingo-vm --zone=us-central1-a

# Start ngrok sidecar pointing at the app container
docker run -d --name rockbingo-ngrok \
  --network container:rockbingo \
  -e NGROK_AUTHTOKEN=your_ngrok_token \
  ngrok/ngrok:latest http 8888

# Get the public URL
docker logs rockbingo-ngrok 2>&1 | grep -o 'https://[^ ]*\.ngrok.*'
```

Then update `SPOTIFY_REDIRECT_URI` in `/opt/rockbingo/.env` to `https://<ngrok-url>/callback`, update your Spotify App, and restart the app container:

```bash
docker compose -f /opt/rockbingo/docker-compose.yml restart
```

---

## AI Agent commands

Type natural language in the Agent panel (requires `ANTHROPIC_API_KEY`):

```
create a 25-song 70s classic rock playlist
start a bingo session called Friday Night Rocks
make an energetic 80s hair metal playlist seeded by Def Leppard
shuffle the music
clear the history
```

---

## Cost

| Resource | Spec | Monthly cost |
|----------|------|-------------|
| Compute Engine VM | e2-micro, us-central1 | ~$7 (free tier: 1 e2-micro free/mo) |
| Persistent disk | 20 GB pd-standard | ~$0.80 |
| Egress | Minimal (Spotify API calls) | ~$0 |
| **Total** | | **~$0–8/mo** |

Run `./teardown.sh` between bingo nights to pay nothing when not in use.

---

## Troubleshooting

**Can't reach the dashboard**  
→ Check the firewall rule exists: `gcloud compute firewall-rules list --filter="name=allow-rockbingo"`

**`INVALID_CLIENT` on Spotify callback**  
→ The Redirect URI in Spotify's dashboard must exactly match `SPOTIFY_REDIRECT_URI` in `.env`

**Playback controls don't work**  
→ Spotify Premium required for Web API playback control

**Container not starting**  
```bash
gcloud compute ssh rockbingo-vm --zone=us-central1-a \
  --command='docker compose -f /opt/rockbingo/docker-compose.yml logs'
```

**Docker not found on VM after creation**  
→ The startup script takes ~60 seconds on first boot. Wait and retry, or SSH in and run `sudo systemctl status docker`.
