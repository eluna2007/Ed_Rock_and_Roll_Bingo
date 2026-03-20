import base64
import csv
import hashlib
import os
import re
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests


# =========================
# CONFIG
# =========================
CLIENT_ID = "YOUR_SPOTIFY_CLIENT_ID"
REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPES = [
    # For public playlists this may be enough without extra scopes.
    # Add playlist-read-private if you need access to private playlists you can access.
    "playlist-read-private"
]

# Input playlist URL or ID
PLAYLIST_INPUT = "https://open.spotify.com/playlist/3Uscks6oDrTYFA5U0gZw34?si=HTlRzpNYQYOD1uW3HTNLkg"

# Output CSV
OUTPUT_CSV = "spotify_playlist_export.csv"


# =========================
# HELPERS
# =========================
def extract_playlist_id(playlist_input: str) -> str:
    playlist_input = playlist_input.strip()

    # If user pasted a raw ID
    if re.fullmatch(r"[A-Za-z0-9]+", playlist_input):
        return playlist_input

    # Handle spotify URL
    match = re.search(r"spotify\.com/playlist/([A-Za-z0-9]+)", playlist_input)
    if match:
        return match.group(1)

    # Handle spotify URI
    match = re.search(r"spotify:playlist:([A-Za-z0-9]+)", playlist_input)
    if match:
        return match.group(1)

    raise ValueError("Could not parse playlist ID from input.")


def b64url_sha256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")


# =========================
# LOCAL CALLBACK SERVER
# =========================
class CallbackHandler(BaseHTTPRequestHandler):
    auth_code = None
    error = None

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        if parsed.path != "/callback":
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found")
            return

        if "error" in params:
            CallbackHandler.error = params["error"][0]
        if "code" in params:
            CallbackHandler.auth_code = params["code"][0]

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(
            b"<html><body><h2>Authorization received.</h2>"
            b"<p>You can close this tab and return to your terminal.</p></body></html>"
        )

    def log_message(self, format, *args):
        # Silence default request logging
        return


def run_local_server(server: HTTPServer):
    server.handle_request()


# =========================
# AUTH: PKCE
# =========================
def get_access_token_pkce(client_id: str, redirect_uri: str, scopes: list[str]) -> str:
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = b64url_sha256(code_verifier)

    auth_params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "code_challenge_method": "S256",
        "code_challenge": code_challenge,
    }

    auth_url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(auth_params)

    server = HTTPServer(("127.0.0.1", 8888), CallbackHandler)
    thread = threading.Thread(target=run_local_server, args=(server,), daemon=True)
    thread.start()

    print("Opening browser for Spotify login...")
    print(auth_url)
    webbrowser.open(auth_url)

    thread.join(timeout=180)

    if CallbackHandler.error:
        raise RuntimeError(f"Spotify authorization failed: {CallbackHandler.error}")
    if not CallbackHandler.auth_code:
        raise RuntimeError("Did not receive authorization code. Check redirect URI and app settings.")

    token_resp = requests.post(
        "https://accounts.spotify.com/api/token",
        data={
            "client_id": client_id,
            "grant_type": "authorization_code",
            "code": CallbackHandler.auth_code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        },
        timeout=30,
    )
    token_resp.raise_for_status()
    token_data = token_resp.json()

    return token_data["access_token"]


# =========================
# SPOTIFY API
# =========================
def spotify_get(url: str, access_token: str, params: dict | None = None) -> dict:
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_playlist_tracks(access_token: str, playlist_id: str) -> list[dict]:
    items = []
    url = f"https://api.spotify.com/v1/playlists/{playlist_id}/items"
    params = {
        "limit": 100,
        "offset": 0,
        "fields": (
            "items("
            "added_at,"
            "added_by.id,"
            "track("
            "name,"
            "id,"
            "uri,"
            "href,"
            "duration_ms,"
            "explicit,"
            "track_number,"
            "disc_number,"
            "external_urls.spotify,"
            "album(name,release_date),"
            "artists(name)"
            ")"
            "),"
            "next,total"
        ),
        "additional_types": "track",
    }

    while url:
        data = spotify_get(url, access_token, params=params)
        items.extend(data.get("items", []))
        url = data.get("next")
        params = None  # next already includes paging params

    return items


def normalize_track_row(item: dict) -> dict | None:
    track = item.get("track")
    if not track:
        return None

    artists = ", ".join(a["name"] for a in track.get("artists", []))
    album = track.get("album", {}).get("name", "")
    release_date = track.get("album", {}).get("release_date", "")

    return {
        "Track Name": track.get("name", ""),
        "Artist Name": artists,
        "Album": album,
        "Release Date": release_date,
        "Spotify URI": track.get("uri", ""),
        "Spotify URL": track.get("external_urls", {}).get("spotify", ""),
        "Track ID": track.get("id", ""),
        "Duration (ms)": track.get("duration_ms", ""),
        "Explicit": track.get("explicit", ""),
        "Disc Number": track.get("disc_number", ""),
        "Track Number": track.get("track_number", ""),
        "Added At": item.get("added_at", ""),
        "Added By": (item.get("added_by") or {}).get("id", ""),
    }


def export_to_csv(rows: list[dict], output_csv: str) -> None:
    if not rows:
        raise ValueError("No tracks found to export.")

    fieldnames = list(rows[0].keys())
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# =========================
# MAIN
# =========================
def main():
    if CLIENT_ID == "YOUR_SPOTIFY_CLIENT_ID":
        raise ValueError("Set CLIENT_ID first.")

    playlist_id = extract_playlist_id(PLAYLIST_INPUT)
    print(f"Playlist ID: {playlist_id}")

    access_token = get_access_token_pkce(CLIENT_ID, REDIRECT_URI, SCOPES)
    print("Access token acquired.")

    items = fetch_playlist_tracks(access_token, playlist_id)
    print(f"Fetched {len(items)} playlist items.")

    rows = []
    for item in items:
        row = normalize_track_row(item)
        if row:
            rows.append(row)

    export_to_csv(rows, OUTPUT_CSV)
    print(f"CSV written to: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
