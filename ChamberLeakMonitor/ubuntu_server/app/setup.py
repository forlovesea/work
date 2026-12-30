"""Provision independent client tokens. File contains only SHA-256 fingerprints."""
import argparse, hashlib, json, os, secrets
from pathlib import Path

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def provision(path):
    tokens = {name:secrets.token_urlsafe(32) for name in
              ['station','operator','viewer2','viewer3','viewer4','viewer5']}
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
        json.dump({digest(t):name for name,t in tokens.items()},f)
    return tokens

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('path',type=Path)
    args=parser.parse_args()
    print(json.dumps(provision(args.path),indent=2))
