#!/usr/bin/env python3
"""
Rock & Roll Bingo - ngrok Launcher
Starts the app with ngrok tunnel and auto-configures Spotify redirect URI
"""

import os
import sys
import time
import asyncio
import subprocess
import threading
from pathlib import Path

# Load .env
def load_env():
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, _, val = line.partition('=')
                os.environ.setdefault(key.strip(), val.strip())

load_env()

NGROK_TOKEN = os.getenv("NGROK_AUTHTOKEN", "")
PORT = int(os.getenv("PORT", 8000))

def banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║          🎸  ROCK & ROLL BINGO AI DASHBOARD  🎸              ║
║              Agentic Spotify Dashboard                        ║
╚══════════════════════════════════════════════════════════════╝
    """)

def check_requirements():
    """Ensure all required packages are installed."""
    try:
        import fastapi, uvicorn, httpx, pyngrok
        print("✅ All packages installed")
    except ImportError as e:
        print(f"📦 Installing requirements...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "-q"], check=True)
        print("✅ Packages installed")

def setup_ngrok(port: int) -> str:
    """Start ngrok tunnel and return public URL."""
    if not NGROK_TOKEN:
        print("⚠️  NGROK_AUTHTOKEN not set - running locally only")
        print(f"   Dashboard: http://localhost:{port}")
        return None
    
    try:
        from pyngrok import ngrok, conf
        conf.get_default().auth_token = NGROK_TOKEN
        
        # Kill any existing tunnels
        ngrok.kill()
        time.sleep(1)
        
        tunnel = ngrok.connect(port, "http")
        public_url = tunnel.public_url
        
        if public_url.startswith("http://"):
            public_url = "https://" + public_url[7:]
        
        print(f"🌐 ngrok tunnel: {public_url}")
        
        # Update environment with ngrok URL as redirect URI
        redirect_uri = f"{public_url}/callback"
        os.environ["SPOTIFY_REDIRECT_URI"] = redirect_uri
        
        # Update .env file
        env_path = Path(__file__).parent / ".env"
        if env_path.exists():
            content = env_path.read_text()
            lines = content.splitlines()
            updated = []
            for line in lines:
                if line.startswith("SPOTIFY_REDIRECT_URI="):
                    updated.append(f"SPOTIFY_REDIRECT_URI={redirect_uri}")
                else:
                    updated.append(line)
            env_path.write_text("\n".join(updated) + "\n")
        
        print(f"🔄 Spotify Redirect URI: {redirect_uri}")
        print(f"\n⚠️  IMPORTANT: Add this to your Spotify App Redirect URIs:")
        print(f"   {redirect_uri}")
        print(f"   Go to: https://developer.spotify.com/dashboard")
        
        return public_url
        
    except Exception as e:
        print(f"❌ ngrok error: {e}")
        return None

def print_startup_info(public_url: str):
    url = public_url or f"http://localhost:{PORT}"
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  🚀 Dashboard is running!                                    ║
║                                                              ║
║  Local:   http://localhost:{PORT:<34} ║
║  ngrok:   {(url or 'N/A'):<51} ║
║                                                              ║
║  1. Open your dashboard URL                                   ║
║  2. Click "Connect Spotify" to authenticate                   ║
║  3. Make sure Spotify is playing on a device                  ║
║  4. Start your Rock & Roll Bingo session! 🎸                  ║
╚══════════════════════════════════════════════════════════════╝
    """)

def check_config():
    """Validate configuration."""
    warnings = []
    
    if not os.getenv("SPOTIFY_CLIENT_ID") or os.getenv("SPOTIFY_CLIENT_ID") == "your_spotify_client_id_here":
        warnings.append("❌ SPOTIFY_CLIENT_ID not set")
    else:
        print(f"✅ Spotify Client ID: {os.getenv('SPOTIFY_CLIENT_ID')[:8]}...")
    
    if not os.getenv("SPOTIFY_CLIENT_SECRET") or os.getenv("SPOTIFY_CLIENT_SECRET") == "your_spotify_client_secret_here":
        warnings.append("❌ SPOTIFY_CLIENT_SECRET not set")
    else:
        print("✅ Spotify Client Secret: set")
    
    if not os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY") == "your_anthropic_api_key_here":
        warnings.append("⚠️  ANTHROPIC_API_KEY not set - AI features disabled")
    else:
        print("✅ Anthropic API Key: set (AI features enabled)")
    
    for w in warnings:
        print(w)
    
    if any("❌" in w for w in warnings):
        print("\n💡 Configure your .env file before starting")
        print("   Copy .env.example to .env and fill in your credentials")
        print("   Get Spotify credentials: https://developer.spotify.com/dashboard")
        print("   Get Anthropic key: https://console.anthropic.com")
        if "--force" not in sys.argv:
            print("\n   Run with --force to start anyway")
            sys.exit(1)

def main():
    banner()
    
    print("── Checking configuration ──")
    check_config()
    
    print("\n── Installing packages ──")
    check_requirements()
    
    print("\n── Starting ngrok tunnel ──")
    public_url = setup_ngrok(PORT)
    
    print_startup_info(public_url)
    
    print("── Starting FastAPI server ──")
    
    # Start uvicorn
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=PORT,
        reload=False,
        log_level="info",
    )

if __name__ == "__main__":
    main()
