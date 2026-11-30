"""Build enriched Pokémon (species) and card metadata for round-2 analyses. Read-only on the project.

Inputs (all pre-existing, not modified):
  data/_cache/pokeapi.co_api_v2_pokemon_*.json           height, weight, types, stats
  data/_cache/pokeapi.co_api_v2_pokemon-species_*.json   generation, legendary/mythical, baby, colour, shape,
                                                          habitat, egg groups, evolves_from, varieties (Mega forms)
  data/_cache/api.tcgdex.net_v2_en_cards_*.json           TCG energy type, card stage, attacks, retreat
  analysis/inputs/_cache_evolution_chain/*.json            fetched once by fetch_evolution_chains.py (git-ignored)
Outputs:
  analysis/inputs/pokemon_meta.csv   one row per species (403)
  analysis/inputs/card_meta.csv      one row per card (914)

Definitions (documented, partly domain knowledge):
  * Biological type = PokéAPI types of the default form (primary = slot 1). NOT the TCG energy type.
  * TCG energy type = TCGdex card `types[0]` (Grass/Fire/Water/Lightning/Psychic/Fighting/Darkness/Metal/Dragon/Colorless).
  * chain_stage = depth of the species in its PokéAPI evolution chain (0 = first in chain, incl. babies).
  * fully_evolved = species has no further evolution in its chain; single_stage = chain has one species.
  * evo_class: 'single-stage' | 'unevolved' (depth 0, can evolve) | 'intermediate' | 'fully evolved'.
  * starter = the nine consecutive Pokédex numbers of each generation's starter trio and evolutions
    (Gen I 1–9, II 152–160, III 252–260, IV 387–395, V 495–503, VI 650–658, VII 722–730,
    VIII 810–818, IX 906–914). Domain knowledge, standard across the main-series games.
  * mega_capable = PokéAPI species has a variety whose name contains '-mega' (Mega forms as listed in
    PokéAPI at collection time; Mega forms introduced after that would be missed).
  * superstar_core = Charizard (6), Pikachu (25) and the nine Eeveelutions (user-specified list).
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "_cache"                       # written by pipeline/collect.py
HERE = ROOT / "analysis" / "inputs"
CHAINS = HERE / "_cache_evolution_chain"

STARTER_BLOCKS = [(1, 9), (152, 160), (252, 260), (387, 395), (495, 503), (650, 658), (722, 730), (810, 818), (906, 914)]
EEVEE = {133, 134, 135, 136, 196, 197, 470, 471, 700}
SUPERSTAR_CORE = {6, 25} | EEVEE
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9}


def chain_index():
    """species name -> (chain_id, depth, has_children, chain_size)"""
    idx = {}
    for f in CHAINS.glob("*.json"):
        ch = json.load(open(f))
        cid = ch["id"]
        nodes = []

        def walk(node, depth):
            nodes.append((node["species"]["name"], depth, bool(node["evolves_to"])))
            for n in node["evolves_to"]:
                walk(n, depth + 1)
        walk(ch["chain"], 0)
        for name, depth, kids in nodes:
            idx[name] = (cid, depth, kids, len(nodes), nodes[0][0])
    return idx


def main():
    cidx = chain_index()
    rows = []
    for f in CACHE.glob("pokeapi.co_api_v2_pokemon-species_*.json"):
        s = json.load(open(f))
        dex = int(s["id"])
        p = json.load(open(CACHE / f"pokeapi.co_api_v2_pokemon_{dex}.json"))
        types = [t["type"]["name"] for t in sorted(p["types"], key=lambda t: t["slot"])]
        stats = {st["stat"]["name"]: st["base_stat"] for st in p["stats"]}
        cid, depth, kids, size, base_name = cidx[s["name"]]
        gen = ROMAN[s["generation"]["name"].split("-")[1]]
        evo = ("single-stage" if size == 1 else "unevolved" if depth == 0
               else "fully evolved" if not kids else "intermediate")
        rows.append({
            "dex_id": dex, "species": s["name"], "generation_num": gen,
            "type_primary": types[0], "type_secondary": types[1] if len(types) > 1 else None,
            "dual_type": len(types) > 1,
            "height_m": p["height"] / 10, "weight_kg": p["weight"] / 10,
            "base_stat_total": sum(stats.values()), "base_experience": p.get("base_experience"),
            "is_legendary": s["is_legendary"], "is_mythical": s["is_mythical"], "is_baby": s["is_baby"],
            "capture_rate": s["capture_rate"], "base_happiness": s["base_happiness"],
            "color": (s.get("color") or {}).get("name"), "shape": (s.get("shape") or {}).get("name"),
            "habitat": (s.get("habitat") or {}).get("name"),
            "egg_groups": "|".join(e["name"] for e in s["egg_groups"]),
            "evolves_from": (s.get("evolves_from_species") or {}).get("name"),
            "family_id": cid, "family_base": base_name, "chain_stage": depth, "chain_size": size,
            "fully_evolved": not kids, "evo_class": evo,
            "starter": any(a <= dex <= b for a, b in STARTER_BLOCKS),
            "mega_capable": any("-mega" in v["pokemon"]["name"] for v in s["varieties"]),
            "eeveelution": dex in EEVEE, "superstar_core": dex in SUPERSTAR_CORE,
        })
    pm = pd.DataFrame(rows).sort_values("dex_id")
    pm.to_csv(HERE / "pokemon_meta.csv", index=False)

    crow = []
    for f in CACHE.glob("api.tcgdex.net_v2_en_cards_*.json"):
        c = json.load(open(f))
        if "id" not in c:
            continue
        name = c["name"]
        suffix = ("Mega ex" if name.startswith("Mega ") and name.endswith(" ex") else
                  "VMAX" if name.endswith(" VMAX") else "VSTAR" if name.endswith(" VSTAR") else
                  "V" if name.endswith(" V") else "ex" if name.endswith(" ex") else "")
        crow.append({"card_id": c["id"], "energy_type": (c.get("types") or [None])[0],
                     "card_stage": c.get("stage"), "card_suffix": suffix or "none",
                     "n_attacks": len(c.get("attacks") or []), "retreat": c.get("retreat"),
                     "has_ability": bool(c.get("abilities")), "trainer_type": c.get("trainerType"),
                     "dex_ids": "|".join(str(d) for d in (c.get("dexId") or []))})
    cm = pd.DataFrame(crow).sort_values("card_id")
    cm.to_csv(HERE / "card_meta.csv", index=False)
    print(f"pokemon_meta: {len(pm)} species, {pm.family_id.nunique()} families; card_meta: {len(cm)} cards")
    print(pm[["starter", "mega_capable", "is_baby", "dual_type", "fully_evolved"]].sum().to_dict())
    print(pm.evo_class.value_counts().to_dict())
    print(cm.card_suffix.value_counts().to_dict())


if __name__ == "__main__":
    main()
