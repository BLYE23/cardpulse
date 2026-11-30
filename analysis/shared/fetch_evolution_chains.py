"""Fetch the PokéAPI evolution chains that the project cache does not contain (one-time, cached).

The project's data/_cache already holds pokemon + pokemon-species responses for all 403 species;
only /evolution-chain/{id} is missing. This script downloads each needed chain ONCE into
analysis/inputs/_cache_evolution_chain/ (git-ignored; never into data/), politely (0.3 s apart,
generic User-Agent), and skips files that already exist.

Run:  python analysis/shared/fetch_evolution_chains.py
"""
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "_cache"
OUT = ROOT / "analysis" / "inputs" / "_cache_evolution_chain"
OUT.mkdir(parents=True, exist_ok=True)

urls = sorted({json.load(open(f))["evolution_chain"]["url"] for f in SRC.glob("pokeapi.co_api_v2_pokemon-species_*.json")},
              key=lambda u: int(u.rstrip("/").split("/")[-1]))
fetched = 0
for u in urls:
    cid = u.rstrip("/").split("/")[-1]
    dest = OUT / f"evolution-chain_{cid}.json"
    if dest.exists():
        continue
    req = urllib.request.Request(u, headers={"User-Agent": "cardpulse-analysis/1.0 (course project)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        dest.write_bytes(r.read())
    fetched += 1
    time.sleep(0.3)
print(f"{len(urls)} chains needed, {fetched} fetched, {len(list(OUT.glob('*.json')))} cached")
