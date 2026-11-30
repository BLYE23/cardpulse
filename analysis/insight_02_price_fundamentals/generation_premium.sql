-- Insight 02 · Nostalgia, not battle power: which Pokémon attributes carry a price premium?
-- Database: data/cardpulse.db (read-only). Price = current TCGplayer market price (v_card_metrics.usd,
-- as of 2026-11-29). Pokémon attributes from PokéAPI (pokemon table), joined on National Pokédex number.

-- name: cards
-- One row per priced Pokémon card with its species attributes and its within-(set x rarity)
-- log-price residual: ln(price) minus the mean ln(price) of all cards with the same set and rarity.
-- The residual removes "what kind of card is it" so the remaining premium is about the Pokémon.
WITH priced AS (
    SELECT m.card_id, m.name AS card_name, m.set_id, m.rarity, m.usd,
           p.dex_id, p.name AS pokemon, p.generation, p.base_stat_total, p.attack, p.capture_rate,
           p.is_legendary, p.is_mythical,
           ln(m.usd) AS ln_price
    FROM v_card_metrics AS m
    JOIN pokemon AS p ON p.dex_id = m.dex_id
    WHERE m.usd IS NOT NULL
),
grp AS (
    SELECT set_id, rarity, AVG(ln_price) AS mean_ln, COUNT(*) AS n_in_stratum
    FROM priced GROUP BY set_id, rarity
)
SELECT p.*, g.n_in_stratum,
       p.ln_price - g.mean_ln AS ln_premium,
       CASE WHEN p.generation IN ('I', 'II') THEN 'Gen I–II (1996–2000)'
            WHEN p.generation IN ('III', 'IV', 'V') THEN 'Gen III–V (2002–2011)'
            ELSE 'Gen VI–IX (2013–2023)' END AS era,
       CASE WHEN p.dex_id IN (133,134,135,136,196,197,470,471,700) THEN 1 ELSE 0 END AS is_eeveelution
FROM priced AS p
JOIN grp AS g USING (set_id, rarity)
WHERE g.n_in_stratum >= 5;

-- name: strata_counts
-- How many cards of each era sit in each set (Base Set and 151 contain only Gen I Pokémon,
-- so the era comparison is only informative inside the three modern multi-generation sets).
SELECT m.set_id,
       SUM(p.generation IN ('I','II'))        AS gen_1_2,
       SUM(p.generation IN ('III','IV','V'))  AS gen_3_5,
       SUM(p.generation NOT IN ('I','II','III','IV','V')) AS gen_6_9
FROM v_card_metrics AS m JOIN pokemon AS p ON p.dex_id = m.dex_id
GROUP BY m.set_id;
