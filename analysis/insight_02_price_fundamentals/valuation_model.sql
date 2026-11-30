-- Insight 02 Extended · What determines a Pokémon card's value?
-- Database: data/cardpulse.db (read-only). Price = TCGplayer market price of each card's main printing, latest
-- on or before the analysis date :as_of (the presentation used 2026-11-29). Pokémon cards only.
-- Pokémon attributes are joined in valuation_model.py from inputs/pokemon_meta.csv (cached PokéAPI) and
-- card_meta.csv (cached TCGdex).

-- name: cards
WITH asof AS (
    -- v_card_metrics.usd is the latest price in the whole database; cut it off at the analysis date.
    SELECT m.card_id, m.name, m.set_id, m.rarity, m.dex_id, m.category,
           (SELECT h.price FROM v_card_history AS h
            WHERE h.card_id = m.card_id AND h.price_date <= :as_of
            ORDER BY h.price_date DESC LIMIT 1) AS usd
    FROM v_card_metrics AS m
)
SELECT m.card_id, m.name, m.set_id, m.rarity, m.dex_id, m.usd, ln(m.usd) AS ln_price,
       m.set_id || '|' || m.rarity AS stratum
FROM asof AS m
WHERE m.usd IS NOT NULL AND m.category = 'Pokemon'
ORDER BY m.card_id;   -- fixed row order: the cross-validation folds depend on it
