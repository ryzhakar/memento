# Change Log

## 2026-04-09 — The city map changes
KIND:          computed
FROM → TO:     a small map of one city → a larger map of the whole country
WHY:           the small map lacked the roads the couriers drive
INVALIDATES:   every distance the small map gave

## 2026-05-07 → 2026-05-09 — Routes stop being stored
KIND:          runnable
FROM → TO:     a table that outgrew its disk at 12M rows → a lookup that streams
WHY:           the table was one of three faults; the lookup holds only the open routes
INVALIDATES:   nothing
EVIDENCE:      merge abc1234
SUPERSEDED-BY: 2026-06-26 — street-level planning replaced the lookup

## 2026-06-26 — The unit of a plan changes from the trip to the street
KIND:          computed
FROM → TO:     a trip-level plan → a street-level plan drawn per day
WHY:           one street sat in both morning and evening through different trips
               and inflated the measured distance
INVALIDATES:   every result produced before the fix,
               by explicit verdict
EVIDENCE:      merge def5678
