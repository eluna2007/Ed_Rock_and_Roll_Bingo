"""
Rock & Roll Bingo - Agentic AI Spotify Dashboard
FastAPI backend with Spotify Web API integration and AI-powered playlist generation
"""

import os
import json
import asyncio
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── Config ───────────────────────────────────────────────────────────────────
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "YOUR_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "YOUR_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "http://localhost:8000/callback")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
PORT = int(os.getenv("PORT", 8000))

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"

SCOPES = " ".join([
    "user-read-currently-playing",
    "user-read-playback-state",
    "user-modify-playback-state",
    "playlist-modify-public",
    "playlist-modify-private",
    "playlist-read-private",
    "user-library-read",
    "user-top-read",
])

# ─── State ────────────────────────────────────────────────────────────────────
app_state = {
    "access_token": None,
    "refresh_token": None,
    "token_expires": 0,
    "current_track": None,
    "play_history": [],        # list of track dicts with timestamp
    "bingo_session_id": None,
    "bingo_sessions": {},      # session_id -> list of tracks
    "playlists": [],           # created playlists
    "agent_log": [],           # AI agent actions
    "polling_active": False,
}

# ─── Models ───────────────────────────────────────────────────────────────────
class PlaylistRequest(BaseModel):
    name: str
    description: str = ""
    genre: str = "rock"
    mood: str = "energetic"
    era: str = "mixed"
    track_count: int = 20
    seed_track: Optional[str] = None
    seed_artist: Optional[str] = None

class BingoSessionRequest(BaseModel):
    session_name: str = "Rock Bingo Night"

class AgentCommandRequest(BaseModel):
    command: str

class PlaybackControlRequest(BaseModel):
    action: str  # play, pause, next, previous, shuffle
    value: Optional[Any] = None

# ─── FastAPI App ──────────────────────────────────────────────────────────────
app = FastAPI(title="Rock & Roll Bingo AI Dashboard", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_path = Path(__file__).parent / "static"
static_path.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# ─── Spotify OAuth ────────────────────────────────────────────────────────────
@app.get("/login")
async def spotify_login():
    import urllib.parse
    params = {
        "client_id": SPOTIFY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": SPOTIFY_REDIRECT_URI,
        "scope": SCOPES,
        "show_dialog": "true",
    }
    auth_url = f"{SPOTIFY_AUTH_URL}?{urllib.parse.urlencode(params)}"
    return RedirectResponse(url=auth_url)

@app.get("/callback")
async def spotify_callback(code: str = None, error: str = None):
    if error:
        return HTMLResponse(f"<h1>Auth Error: {error}</h1>")
    
    import base64
    credentials = base64.b64encode(
        f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()
    ).decode()
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            SPOTIFY_TOKEN_URL,
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": SPOTIFY_REDIRECT_URI,
            },
        )
    
    if response.status_code != 200:
        return HTMLResponse(f"<h1>Token Error: {response.text}</h1>")
    
    token_data = response.json()
    import time
    app_state["access_token"] = token_data["access_token"]
    app_state["refresh_token"] = token_data.get("refresh_token")
    app_state["token_expires"] = time.time() + token_data["expires_in"] - 60
    
    logger.info("Spotify authentication successful")
    _agent_log("system", "Spotify authentication successful - ready to rock!")
    
    return RedirectResponse(url="/")

async def _ensure_token():
    """Refresh Spotify access token if expired."""
    import time, base64
    if not app_state["access_token"]:
        raise HTTPException(401, "Not authenticated. Visit /login first.")
    
    if time.time() > app_state["token_expires"] and app_state["refresh_token"]:
        credentials = base64.b64encode(
            f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()
        ).decode()
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                SPOTIFY_TOKEN_URL,
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": app_state["refresh_token"],
                },
            )
        
        if response.status_code == 200:
            token_data = response.json()
            app_state["access_token"] = token_data["access_token"]
            app_state["token_expires"] = time.time() + token_data["expires_in"] - 60

async def _spotify_get(endpoint: str) -> dict:
    await _ensure_token()
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{SPOTIFY_API_BASE}{endpoint}",
            headers={"Authorization": f"Bearer {app_state['access_token']}"},
        )
    if response.status_code == 204:
        return {}
    if response.status_code not in (200, 201):
        raise HTTPException(response.status_code, response.text)
    return response.json()

async def _spotify_post(endpoint: str, body: dict) -> dict:
    await _ensure_token()
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{SPOTIFY_API_BASE}{endpoint}",
            headers={
                "Authorization": f"Bearer {app_state['access_token']}",
                "Content-Type": "application/json",
            },
            json=body,
        )
    if response.status_code == 204:
        return {}
    if response.status_code not in (200, 201):
        raise HTTPException(response.status_code, response.text)
    return response.json()

async def _spotify_put(endpoint: str, body: dict = None) -> dict:
    await _ensure_token()
    async with httpx.AsyncClient() as client:
        response = await client.put(
            f"{SPOTIFY_API_BASE}{endpoint}",
            headers={
                "Authorization": f"Bearer {app_state['access_token']}",
                "Content-Type": "application/json",
            },
            json=body or {},
        )
    if response.status_code == 204:
        return {}
    if response.status_code not in (200, 201):
        raise HTTPException(response.status_code, response.text)
    return response.json()

def _format_track(item: dict) -> dict:
    """Extract clean track data from Spotify response."""
    if not item or not item.get("item"):
        return None
    track = item["item"]
    return {
        "id": track["id"],
        "name": track["name"],
        "artists": [a["name"] for a in track["artists"]],
        "artist_ids": [a["id"] for a in track["artists"]],
        "album": track["album"]["name"],
        "album_art": track["album"]["images"][0]["url"] if track["album"]["images"] else None,
        "duration_ms": track["duration_ms"],
        "progress_ms": item.get("progress_ms", 0),
        "is_playing": item.get("is_playing", False),
        "spotify_url": track["external_urls"]["spotify"],
        "uri": track["uri"],
        "timestamp": datetime.now().isoformat(),
        "popularity": track.get("popularity", 0),
    }

def _agent_log(agent: str, message: str, data: dict = None):
    entry = {
        "timestamp": datetime.now().isoformat(),
        "agent": agent,
        "message": message,
        "data": data,
    }
    app_state["agent_log"].insert(0, entry)
    if len(app_state["agent_log"]) > 100:
        app_state["agent_log"] = app_state["agent_log"][:100]

# ─── Spotify Polling ───────────────────────────────────────────────────────────
async def _poll_spotify():
    """Background task: poll Spotify every 3s for current track."""
    while app_state["polling_active"]:
        try:
            if app_state["access_token"]:
                data = await _spotify_get("/me/player/currently-playing")
                track = _format_track(data)
                
                if track:
                    # Detect new track
                    prev = app_state["current_track"]
                    if not prev or prev["id"] != track["id"]:
                        app_state["play_history"].insert(0, {**track, "played_at": datetime.now().isoformat()})
                        if len(app_state["play_history"]) > 200:
                            app_state["play_history"] = app_state["play_history"][:200]
                        
                        # Add to active bingo session
                        if app_state["bingo_session_id"]:
                            sess_id = app_state["bingo_session_id"]
                            if sess_id not in app_state["bingo_sessions"]:
                                app_state["bingo_sessions"][sess_id] = {"tracks": [], "name": sess_id, "created": datetime.now().isoformat()}
                            app_state["bingo_sessions"][sess_id]["tracks"].insert(0, track)
                        
                        _agent_log("tracker", f"Now playing: {track['name']} by {', '.join(track['artists'])}")
                    
                    app_state["current_track"] = track
        except Exception as e:
            pass  # Silent fail on polling errors
        
        await asyncio.sleep(3)

@app.on_event("startup")
async def startup():
    app_state["polling_active"] = True
    asyncio.create_task(_poll_spotify())
    logger.info(f"Rock & Roll Bingo AI Dashboard starting on port {PORT}")

@app.on_event("shutdown")
async def shutdown():
    app_state["polling_active"] = False

# ─── API Routes ───────────────────────────────────────────────────────────────
@app.get("/api/status")
async def get_status():
    return {
        "authenticated": app_state["access_token"] is not None,
        "current_track": app_state["current_track"],
        "history_count": len(app_state["play_history"]),
        "bingo_session": app_state["bingo_session_id"],
        "playlists_created": len(app_state["playlists"]),
        "polling": app_state["polling_active"],
    }

@app.get("/api/now-playing")
async def get_now_playing():
    try:
        data = await _spotify_get("/me/player/currently-playing")
        track = _format_track(data)
        app_state["current_track"] = track
        return {"track": track, "raw_playing": data.get("is_playing", False)}
    except HTTPException as e:
        if e.status_code == 401:
            return {"track": None, "error": "not_authenticated"}
        raise

@app.get("/api/history")
async def get_history():
    return {
        "tracks": app_state["play_history"],
        "count": len(app_state["play_history"]),
    }

@app.delete("/api/history")
async def clear_history():
    app_state["play_history"] = []
    _agent_log("system", "Play history cleared")
    return {"message": "History cleared"}

# ─── Bingo Sessions ───────────────────────────────────────────────────────────
@app.post("/api/bingo/start")
async def start_bingo_session(req: BingoSessionRequest):
    import uuid
    sess_id = str(uuid.uuid4())[:8]
    app_state["bingo_session_id"] = sess_id
    app_state["bingo_sessions"][sess_id] = {
        "tracks": [],
        "name": req.session_name,
        "created": datetime.now().isoformat(),
        "active": True,
    }
    _agent_log("bingo", f"New bingo session started: {req.session_name} (ID: {sess_id})")
    return {"session_id": sess_id, "name": req.session_name}

@app.post("/api/bingo/stop")
async def stop_bingo_session():
    sess_id = app_state["bingo_session_id"]
    if sess_id and sess_id in app_state["bingo_sessions"]:
        app_state["bingo_sessions"][sess_id]["active"] = False
        app_state["bingo_sessions"][sess_id]["ended"] = datetime.now().isoformat()
    app_state["bingo_session_id"] = None
    _agent_log("bingo", "Bingo session ended")
    return {"message": "Session ended"}

@app.delete("/api/bingo/{session_id}")
async def delete_bingo_session(session_id: str):
    if session_id in app_state["bingo_sessions"]:
        del app_state["bingo_sessions"][session_id]
    if app_state["bingo_session_id"] == session_id:
        app_state["bingo_session_id"] = None
    _agent_log("bingo", f"Bingo session {session_id} deleted")
    return {"message": "Session deleted"}

@app.get("/api/bingo")
async def get_bingo_sessions():
    return {
        "active_session": app_state["bingo_session_id"],
        "sessions": app_state["bingo_sessions"],
    }

@app.get("/api/bingo/{session_id}")
async def get_bingo_session(session_id: str):
    if session_id not in app_state["bingo_sessions"]:
        raise HTTPException(404, "Session not found")
    return app_state["bingo_sessions"][session_id]

# ─── Playback Control ─────────────────────────────────────────────────────────
@app.post("/api/playback")
async def control_playback(req: PlaybackControlRequest):
    action = req.action.lower()
    
    if action == "play":
        await _spotify_put("/me/player/play")
        _agent_log("playback", "Playback resumed")
    elif action == "pause":
        await _spotify_put("/me/player/pause")
        _agent_log("playback", "Playback paused")
    elif action == "next":
        await _spotify_post("/me/player/next", {})
        _agent_log("playback", "Skipped to next track")
    elif action == "previous":
        await _spotify_post("/me/player/previous", {})
        _agent_log("playback", "Went to previous track")
    elif action == "shuffle":
        state = str(req.value).lower() == "true"
        await _spotify_put(f"/me/player/shuffle?state={str(state).lower()}")
        _agent_log("playback", f"Shuffle {'enabled' if state else 'disabled'}")
    elif action == "volume":
        vol = max(0, min(100, int(req.value or 50)))
        await _spotify_put(f"/me/player/volume?volume_percent={vol}")
        _agent_log("playback", f"Volume set to {vol}%")
    else:
        raise HTTPException(400, f"Unknown action: {action}")
    
    return {"action": action, "status": "ok"}

# ─── AI Agent Playlist Creation ───────────────────────────────────────────────
@app.post("/api/playlists/create")
async def create_ai_playlist(req: PlaylistRequest):
    """Use Claude AI to intelligently build a Spotify playlist."""
    _agent_log("ai-agent", f"Starting playlist creation: {req.name}")
    
    # Step 1: Use Claude to generate search strategies
    search_queries = await _ai_generate_search_queries(req)
    
    # Step 2: Search Spotify for tracks
    track_uris = await _search_spotify_tracks(search_queries, req.track_count)
    
    # Step 3: Get user profile for playlist creation
    user_data = await _spotify_get("/me")
    user_id = user_data["id"]
    
    # Step 4: Create the playlist
    playlist_data = await _spotify_post(
        f"/users/{user_id}/playlists",
        {
            "name": req.name,
            "description": req.description or f"AI-generated {req.genre} playlist - {req.mood} vibes from {req.era}",
            "public": True,
        }
    )
    
    playlist_id = playlist_data["id"]
    
    # Step 5: Add tracks in batches of 100
    for i in range(0, len(track_uris), 100):
        batch = track_uris[i:i+100]
        await _spotify_post(f"/playlists/{playlist_id}/tracks", {"uris": batch})
    
    playlist_info = {
        "id": playlist_id,
        "name": req.name,
        "track_count": len(track_uris),
        "url": playlist_data["external_urls"]["spotify"],
        "genre": req.genre,
        "mood": req.mood,
        "era": req.era,
        "created_at": datetime.now().isoformat(),
    }
    
    app_state["playlists"].insert(0, playlist_info)
    _agent_log("ai-agent", f"Playlist created: {req.name} with {len(track_uris)} tracks", playlist_info)
    
    return playlist_info

async def _ai_generate_search_queries(req: PlaylistRequest) -> List[str]:
    """Use Claude to generate smart Spotify search queries."""
    if not ANTHROPIC_API_KEY:
        return _fallback_queries(req)
    
    prompt = f"""You are a rock music expert AI. Generate 8-12 Spotify search queries to find great tracks for this playlist:

Name: {req.name}
Genre: {req.genre}
Mood: {req.mood}
Era: {req.era}
Track Count Target: {req.track_count}
Seed Artist: {req.seed_artist or 'none'}
Seed Track: {req.seed_track or 'none'}

Generate diverse search queries that will find authentic, high-quality rock tracks. Consider subgenres, famous bands, iconic albums.

Respond ONLY with a JSON array of strings. Example: ["query1", "query2", ...]"""

    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1000,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30,
        )
    
    if response.status_code != 200:
        return _fallback_queries(req)
    
    try:
        data = response.json()
        text = data["content"][0]["text"]
        # Strip any markdown
        text = text.strip().strip("```json").strip("```").strip()
        queries = json.loads(text)
        _agent_log("ai-agent", f"Generated {len(queries)} search queries via Claude")
        return queries
    except:
        return _fallback_queries(req)

def _fallback_queries(req: PlaylistRequest) -> List[str]:
    """Fallback search queries when AI is unavailable."""
    era_map = {
        "60s": "year:1960-1969",
        "70s": "year:1970-1979",
        "80s": "year:1980-1989",
        "90s": "year:1990-1999",
        "2000s": "year:2000-2009",
        "mixed": "",
    }
    era_filter = era_map.get(req.era, "")
    genre = req.genre.lower()
    
    base_queries = [
        f"genre:{genre} {era_filter}",
        f"{genre} rock classics",
        f"best {genre} songs",
        f"{req.mood} {genre}",
        f"{genre} hits",
        f"greatest {genre} bands",
        f"iconic {genre} anthems",
        f"{genre} album tracks",
    ]
    
    if req.seed_artist:
        base_queries.append(f"artist:{req.seed_artist}")
    if req.seed_track:
        base_queries.append(req.seed_track)
    
    return base_queries

async def _search_spotify_tracks(queries: List[str], target_count: int) -> List[str]:
    """Search Spotify and return unique track URIs."""
    track_uris = []
    seen_ids = set()
    
    per_query = max(5, target_count // len(queries) + 2)
    
    for query in queries:
        if len(track_uris) >= target_count:
            break
        try:
            import urllib.parse
            encoded = urllib.parse.quote(query)
            data = await _spotify_get(f"/search?q={encoded}&type=track&limit={per_query}")
            
            for track in data.get("tracks", {}).get("items", []):
                if track["id"] not in seen_ids:
                    seen_ids.add(track["id"])
                    track_uris.append(track["uri"])
        except:
            pass
    
    return track_uris[:target_count]

@app.get("/api/playlists")
async def get_playlists():
    return {"playlists": app_state["playlists"]}

@app.get("/api/playlists/spotify")
async def get_spotify_playlists():
    data = await _spotify_get("/me/playlists?limit=50")
    return {"playlists": data.get("items", [])}

# ─── AI Agent Command ─────────────────────────────────────────────────────────
@app.post("/api/agent/command")
async def agent_command(req: AgentCommandRequest):
    """Natural language command to the AI agent."""
    if not ANTHROPIC_API_KEY:
        return {"response": "AI agent unavailable - set ANTHROPIC_API_KEY", "actions": []}
    
    context = {
        "current_track": app_state["current_track"],
        "history_count": len(app_state["play_history"]),
        "active_bingo_session": app_state["bingo_session_id"],
        "playlists_created": len(app_state["playlists"]),
        "recent_tracks": [t["name"] + " by " + t["artists"][0] for t in app_state["play_history"][:5]],
    }
    
    prompt = f"""You are the Rock & Roll Bingo AI agent. Help the user control their Spotify dashboard.

Current state: {json.dumps(context, indent=2)}

Available actions you can suggest:
- play/pause/next/previous/shuffle
- start_bingo_session(name)
- clear_history
- create_playlist(name, genre, mood, era, count)

User command: {req.command}

Respond with JSON: {{"response": "...", "actions": [{{"type": "...", "params": {{}}}}]}}
Keep response friendly and rock-themed. Suggest specific actions when appropriate."""

    async with httpx.AsyncClient() as client:
        api_response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 500,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=20,
        )
    
    if api_response.status_code != 200:
        return {"response": "Agent error", "actions": []}
    
    try:
        data = api_response.json()
        text = data["content"][0]["text"]
        text = text.strip().strip("```json").strip("```").strip()
        result = json.loads(text)
        _agent_log("ai-agent", f"Command: {req.command} → {result['response']}")
        return result
    except:
        return {"response": "Rock on! I'm processing your request.", "actions": []}

@app.get("/api/agent/log")
async def get_agent_log():
    return {"log": app_state["agent_log"]}

@app.get("/api/search")
async def search_spotify(q: str, type: str = "track,artist"):
    import urllib.parse
    encoded = urllib.parse.quote(q)
    data = await _spotify_get(f"/search?q={encoded}&type={type}&limit=10")
    return data

# ─── Dashboard HTML ───────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def dashboard():
    html_path = Path(__file__).parent / "templates" / "dashboard.html"
    if html_path.exists():
        return HTMLResponse(html_path.read_text())
    return HTMLResponse("<h1>Dashboard loading...</h1><p>Visit <a href='/login'>/login</a> first</p>")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)
