"""Run locally to store credentials. Never prints the key or calls the provider."""
import getpass
import json
import os
from pathlib import Path
import re
import tempfile


def main():
    directory=Path(os.environ.get('FINANCE_DATA_DIR') or Path(__file__).resolve().parent/'instance')
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    model=input('Gemini model ID (from your Google AI Studio account): ').strip()
    key=getpass.getpass('Gemini API key (input hidden): ').strip()
    if not re.fullmatch(r'[a-zA-Z0-9._-]{1,100}',model) or not re.fullmatch(r'[A-Za-z0-9_-]{10,256}',key):
        raise SystemExit('Invalid model ID or key format. Nothing saved.')
    fd,temp=tempfile.mkstemp(dir=directory,prefix='.ai_config_')
    try:
        with os.fdopen(fd,'w') as file:
            json.dump(dict(model=model,api_key=key),file)
        os.replace(temp,directory/'ai_config.json')
    finally:
        if os.path.exists(temp):os.unlink(temp)
    print('Local configuration saved. Restart the application to load it. No API request was made.')


if __name__=='__main__':main()
