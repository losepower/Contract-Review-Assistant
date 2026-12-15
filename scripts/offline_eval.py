"""Isolated offline entry point for the bundled Windows CPython 3.12 dependencies."""
import hashlib
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
vendor=root/'vendor/windows-cp312'
manifest=json.loads((root/'vendor/manifest.json').read_text(encoding='utf-8'))
if sys.platform!='win32' or sys.version_info[:2]!=(3,12) or platform.architecture()[0]!='64bit':
    raise SystemExit('The offline bundle requires Windows 64-bit CPython 3.12. On another platform install requirements.txt and use python -m contract_review.')
for name,expected in manifest['files_sha256'].items():
    if hashlib.sha256((vendor/name).read_bytes()).hexdigest()!=expected:
        raise SystemExit('Offline dependency checksum mismatch: '+name)
sys.path.insert(0,str(vendor));sys.path.insert(0,str(root))
for package,expected in manifest['versions'].items():
    if importlib.metadata.version(package)!=expected:raise SystemExit('Offline dependency version mismatch: '+package)
from contract_review.__main__ import main

if __name__=='__main__':main()
