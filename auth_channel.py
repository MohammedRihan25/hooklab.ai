"""
Apex Visual Studio - One-Time YouTube Channel Authorization
Directly launches Chrome or Edge with the OAuth URL and listens on port 8088.
"""

import os
import sys
import pickle
import subprocess
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

BASE_DIR = Path(__file__).resolve().parent
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

def open_in_system_browser(url):
    """Launches Chrome or Edge with the given URL in the user's desktop."""
    if os.path.exists(CHROME_PATH):
        try:
            subprocess.Popen([CHROME_PATH, url])
            print(f"[BROWSER] Launched Google Chrome directly.", flush=True)
            return True
        except Exception as e:
            print(f"[BROWSER WARNING] Failed to launch Chrome: {e}", flush=True)

    if os.path.exists(EDGE_PATH):
        try:
            subprocess.Popen([EDGE_PATH, url])
            print(f"[BROWSER] Launched Microsoft Edge directly.", flush=True)
            return True
        except Exception as e:
            print(f"[BROWSER WARNING] Failed to launch Edge: {e}", flush=True)

    # Fallback to Windows 'start'
    os.system(f'start "" "{url}"')
    return True

def main():
    creds_path = BASE_DIR / "client_secret.json"
    token_pickle = BASE_DIR / "token.pickle"

    if not creds_path.exists():
        print(f"[ERROR] {creds_path} not found!", flush=True)
        return

    flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)

    # Custom prompt handler that launches Chrome/Edge
    original_auth_url = flow.authorization_url
    def patched_auth_url(**kwargs):
        url, state = original_auth_url(**kwargs)
        print("\n=======================================================", flush=True)
        print("🚀 OPENING YOUR BROWSER NOW (CHROME / EDGE):", flush=True)
        print(url, flush=True)
        print("=======================================================\n", flush=True)
        open_in_system_browser(url)
        return url, state

    flow.authorization_url = patched_auth_url

    print("[AUTH] Starting local OAuth listener on http://localhost:8088...", flush=True)
    try:
        creds = flow.run_local_server(
            host="localhost",
            port=8088,
            open_browser=False
        )
        with open(token_pickle, "wb") as f:
            pickle.dump(creds, f)

        print("\n" + "=" * 55, flush=True)
        print("🎉 SUCCESS! YOUTUBE CHANNEL AUTHORIZED & CONNECTED!", flush=True)
        print(f"Token saved to: {token_pickle}", flush=True)
        print("Your factory can now upload videos directly to your channel.", flush=True)
        print("=" * 55 + "\n", flush=True)
    except Exception as e:
        print(f"\n[AUTH ERROR] Authentication encountered an error: {e}", flush=True)

if __name__ == "__main__":
    main()
