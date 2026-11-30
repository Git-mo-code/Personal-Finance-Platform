"""Run locally to store credentials. Never prints the key or calls the provider."""
import getpass
import json
import os
from pathlib import Path
import re
import tempfile

from finance.ai_insights import valid_api_key


def key_input_error(key):
    """Diagnose input mistakes without revealing any credential characters."""
    if not key:
        return 'No key was received. Copy key in AI Studio, then paste at the hidden prompt.'
    if key.startswith(('https://', 'http://')):
        return 'A web address was pasted instead of a key. Use Copy key in AI Studio.'
    if key.startswith(('export ', 'curl ', 'GEMINI_API_KEY=')):
        return 'A command or assignment was pasted. Paste only the key value.'
    if key[:1] in ('"', "'") or key[-1:] in ('"', "'"):
        return 'The input includes quotation marks. Paste the key without quotes.'
    if any(character.isspace() for character in key):
        return 'The input contains spaces or line breaks. Use Copy key, not the key name or quickstart.'
    if not 10 <= len(key) <= 4096:
        return 'The key length is outside the locally accepted range. Copy the full key, not its masked suffix.'
    if not valid_api_key(key):
        return 'The input contains non-ASCII or control characters. Copy the original key directly from AI Studio without translation or formatting.'
    return None


def main():
    directory=Path(os.environ.get('FINANCE_DATA_DIR') or Path(__file__).resolve().parent/'instance')
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    model=input('Gemini model ID (from your Google AI Studio account): ').strip()
    if not re.fullmatch(r'[a-zA-Z0-9._-]{1,100}', model):
        raise SystemExit('Model ID contains unsupported characters or has an invalid length. Nothing saved.')
    key=getpass.getpass('Gemini API key (input hidden; paste with Command+V, then Return): ').strip()
    problem=key_input_error(key)
    if problem:
        raise SystemExit(problem + ' Nothing saved. The key was not displayed or sent.')
    fd,temp=tempfile.mkstemp(dir=directory,prefix='.ai_config_')
    try:
        with os.fdopen(fd,'w') as file:
            json.dump(dict(model=model,api_key=key),file)
        os.replace(temp,directory/'ai_config.json')
    finally:
        if os.path.exists(temp):os.unlink(temp)
    print('Local configuration saved. Restart the application to load it. No API request was made.')


if __name__=='__main__':main()
