-- Insight 09 · Launch hype cycles of modern sets, aligned by months since release
-- Database: data/cardpulse.db (read-only). TCGplayer market price, primary printing. Dates: the monthly grid
-- (8th of each month) before the analysis date :as_of, plus :as_of itself (the presentation used 2026-11-29).
-- Daily prices in between and anything after :as_of are left out.
-- Only sets with prices from (near) launch are compared: Prismatic Evolutions (released 2025-01-17, first price
-- 2025-02-08 = month 0.7) and Mega Evolution (2025-09-26, first price 2025-10-08 = month 0.4). 151 (2023-09-22)
-- is shown from month 4.6 (first archive date 2024-02-08) as a partial reference. Base Set / Evolving Skies are
-- excluded: their launches predate the data.

-- name: modern_prices
SELECT h.card_id, c.name, c.set_id, c.rarity, c.dex_id, s.release_date, h.price_date, h.price,
       ROUND((julianday(h.price_date) - julianday(s.release_date)) / 30.44, 2) AS months_since_release
FROM v_card_history AS h
JOIN cards AS c USING (card_id)
JOIN sets  AS s USING (set_id)
WHERE c.set_id IN ('sv03.5', 'sv08.5', 'me01')
  AND ((substr(h.price_date, 9, 2) = '08' AND h.price_date < :as_of) OR h.price_date = :as_of)
ORDER BY c.set_id, h.card_id, h.price_date;
