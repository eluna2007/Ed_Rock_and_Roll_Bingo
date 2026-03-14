# 🎸 Rock & Roll Bingo AI Dashboard

An agentic AI-powered Spotify dashboard for running **Rock & Roll Bingo nights**. Features real-time now-playing tracking, session-based bingo boards, AI-generated playlists via Claude, and ngrok-accessible web dashboard.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🎵 **Now Playing** | Real-time track display with album art, progress bar, playback controls |
| 🎯 **Rock Bingo** | Session-based song tracking with visual bingo tile board |
| 📜 **Play History** | Persistent history with timestamps, clearable between games |
| 🤖 **AI Agent** | Claude-powered natural language commands ("make me a 70s rock playlist") |
| 🎸 **Playlist Builder** | AI-driven playlist creation from genre/mood/era/artist seeds |
| 🌐 **ngrok Dashboard** | Public URL for sharing the dashboard |
| ⏯ **Playback Control** | Play/pause/skip/shuffle/volume from the dashboard |

---

## 🚀 Quick Start

### 1. Prerequisites

- Python 3.10+
- A Spotify Premium account (required for playback control)
- A Spotify app (free): https://developer.spotify.com/dashboard
- An ngrok account (free): https://ngrok.com
- An Anthropic API key (optional, for AI features): https://console.anthropic.com

### 2. Set Up Spotify App

1. Go to https://developer.spotify.com/dashboard
2. Click **Create App**
3. Name it "Rock Bingo Dashboard"
4. Set Redirect URI to `http://localhost:8000/callback` (you'll update this after ngrok starts)
5. Copy your **Client ID** and **Client Secret**

### 3. Configure Environment

```bash
# Copy the example config
cp .env.example .env

# Edit .env with your credentials
nano .env   # or use any text editor
```

Fill in:
```
SPOTIFY_CLIENT_ID=your_actual_client_id
SPOTIFY_CLIENT_SECRET=your_actual_client_secret
ANTHROPIC_API_KEY=your_anthropic_key        # optional
NGROK_AUTHTOKEN=your_ngrok_authtoken        # from ngrok dashboard
```

### 4. Install & Run

```bash
# Install dependencies
pip install -r requirements.txt

# Start with ngrok (recommended)
python run.py

# OR start without ngrok (local only)
python main.py
```

### 5. First Time Setup

1. The launcher will display your **ngrok public URL**
2. Add that URL's `/callback` to your Spotify App's Redirect URIs:
   - Example: `https://abc123.ngrok-free.app/callback`
3. Open the dashboard URL in your browser
4. Click **Connect Spotify** and authorize
5. Start playing music on Spotify
6. 🎸 Rock on!

---

## 🎮 Running a Bingo Night

### Before the game:
1. Open the dashboard
2. Create an AI playlist using the **Playlist Builder** panel
   - Pick genre, era, mood
   - Click **Create AI Playlist** → opens directly in Spotify
3. Start playing the playlist in Spotify

### During the game:
1. Click **▶ Start** in the Bingo Session panel
2. Name your session (e.g., "Rock Bingo Night #1")
3. Songs are automatically tracked as they play
4. The **Bingo Board** tab shows all played songs as tiles
5. Players check off songs on their physical bingo cards

### Between rounds:
1. Click **■ Stop** to end the session
2. Click **🗑** to clear and start fresh for the next round
3. Or **Clear History** to wipe the play history too

---

## 🤖 AI Agent Commands

Type natural language commands in the AI Agent panel:

```
"Create a 25-song 70s classic rock playlist"
"Start a new bingo session called Friday Night Rocks"
"Make an energetic hard rock playlist with Led Zeppelin as seed"
"Create a 90s grunge playlist"
"Shuffle the music"
"Clear the history"
```

---

## 📡 API Endpoints

All endpoints available via REST:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Dashboard UI |
| `/login` | GET | Spotify OAuth login |
| `/api/status` | GET | App status |
| `/api/now-playing` | GET | Current track |
| `/api/history` | GET | Play history |
| `/api/history` | DELETE | Clear history |
| `/api/bingo` | GET | All bingo sessions |
| `/api/bingo/start` | POST | Start new session |
| `/api/bingo/stop` | POST | Stop active session |
| `/api/bingo/{id}` | DELETE | Delete session |
| `/api/playback` | POST | Control playback |
| `/api/playlists/create` | POST | Create AI playlist |
| `/api/playlists` | GET | Created playlists |
| `/api/playlists/spotify` | GET | Your Spotify playlists |
| `/api/agent/command` | POST | AI agent command |
| `/api/agent/log` | GET | Agent action log |
| `/api/search` | GET | Search Spotify |

### Example API calls:

```bash
# Get current track
curl http://localhost:8000/api/now-playing

# Start bingo session
curl -X POST http://localhost:8000/api/bingo/start \
  -H "Content-Type: application/json" \
  -d '{"session_name": "Friday Bingo"}'

# Create AI playlist
curl -X POST http://localhost:8000/api/playlists/create \
  -H "Content-Type: application/json" \
  -d '{
    "name": "70s Rock Classics",
    "genre": "classic rock",
    "era": "70s",
    "mood": "anthemic",
    "track_count": 30
  }'

# Playback control
curl -X POST http://localhost:8000/api/playback \
  -H "Content-Type: application/json" \
  -d '{"action": "next"}'

# AI agent command
curl -X POST http://localhost:8000/api/agent/command \
  -H "Content-Type: application/json" \
  -d '{"command": "create a 25-song 80s hair metal playlist"}'
```

---

## 🏗 Architecture

```
rockbingo/
├── main.py          # FastAPI backend + Spotify integration + AI agent
├── run.py           # ngrok launcher + startup script
├── requirements.txt # Python dependencies
├── .env.example     # Configuration template
├── .env             # Your config (git-ignored)
├── templates/
│   └── dashboard.html  # Full dashboard UI
└── static/          # Static assets (if any)
```

### How it works:

1. **FastAPI** serves the dashboard and REST API
2. **Background polling** checks Spotify every 3 seconds for the current track
3. **New tracks** are automatically added to play history and active bingo session
4. **AI playlist creation** uses Claude to generate smart search queries, then finds matching tracks on Spotify
5. **AI agent** interprets natural language commands and executes Spotify/dashboard actions
6. **ngrok** exposes the local server publicly for the Bingo night

---

## 🔧 Troubleshooting

**"Not authenticated" error**
→ Click "Connect Spotify" button or visit `/login`

**Playback controls not working**
→ Spotify Premium required; make sure Spotify is open on a device

**ngrok URL changes every restart**
→ Upgrade to ngrok free plan for static URLs, or update Redirect URI each time

**AI features not working**
→ Set `ANTHROPIC_API_KEY` in `.env`

**Tracks not tracking**
→ Make sure Spotify is actively playing (not paused for too long)

---

## 🎸 Rock On!

Built with ❤️ using FastAPI, Spotify Web API, Anthropic Claude, and ngrok.
