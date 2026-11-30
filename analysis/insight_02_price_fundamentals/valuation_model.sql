-- Insight 02 Extended · What determines a Pokémon card's value?
-- Database: data/cardpulse.db (read-only). Current price v_card_metrics.usd (2026-11-29), Pokémon cards only.
-- Pokémon attributes are joined in analysis.py from round2/_shared/pokemon_meta.csv (cached PokéAPI) and
-- card_meta.csv (cached TCGdex).

-- name: cards
SELECT m.card_id, m.name, m.set_id, m.rarity, m.dex_id, m.usd, ln(m.usd) AS ln_price,
       m.set_id || '|' || m.rarity AS stratum
FROM v_card_metrics AS m
WHERE m.usd IS NOT NULL AND m.category = 'Pokemon';
