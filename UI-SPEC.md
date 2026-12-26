# NutriVision AI — UI Design Contract (`UI-SPEC.md`)

**Scope:** Local-first food image analysis, interactive bounding-box thali selection, and deterministic nutrition review UI (`app/templates/index.html`, `app/static/css/style.css`, `app/static/js/app.js`).

---

## 1. Visual System & Tokens

| Token / Role | Value | Usage |
|---|---|---|
| Background | `#f6f8f7` | Page shell surface |
| Card surface | `#ffffff` | Main upload & review cards, macro tiles |
| Sub-card surface | `#f9fbfa` | Individual thali region cards |
| Primary accent | `#285d42` | Primary CTAs, active chips, box `#1`, focus accents |
| Accent tint | `#e5f1e9` / `#d8eee0` | Confirmed badges, totals background, chip hover |
| Ink / Muted | `#1f2924` / `#667169` | Body text and helper guidance |
| Estimate / Warning | `#fff5df` / `#71521a` | Status messages and unconfirmed estimate pills |
| Error / Unavailable | `#fdeaea` / `#8a3030` | Validation errors and missing nutrition cards |

- **Typography:** System UI stack (`system-ui, -apple-system, "Segoe UI", sans-serif`). Macro tile values `0.98rem` bold; display rounding `1` decimal place in UI while backend calculations preserve full precision.
- **Layout & Touch Targets:** Two-column responsive grid (`minmax(280px, 0.9fr)` / `minmax(320px, 1.1fr)`), single-column below `760px`, minimum `44px` interactive control height (`36px` compact toolbar/stepper buttons).

---

## 2. Interactive Flows & Components

1. **Image Capture & Manual Thali Boxing (`#analysis-form`):**
   - Drag-and-drop, file upload, and mobile camera capture (clearing `capture` on file change so gallery uploads remain accessible).
   - Pointer-event canvas overlay (`#box-canvas`) draws numbered color-coded bounding boxes (`#1..#20`), with `Undo box` and `Clear boxes` toolbar controls.
2. **Suggestion Selection & Autocomplete:**
   - Top-3 suggestions render both in `<select id="recognition-suggestions">` and as clickable quick-select pills (low-confidence suggestions below `35%` stay visible and are explicitly labeled `low confidence`).
   - Food-name inputs bind to `<datalist id="supported-foods-list">` populated from `NutritionRepository` so manual corrections autocomplete verified dishes.
3. **Interactive Portion Adjustment & Immediate Preview:**
   - Top suggestion pre-fills a verified INDB/USDA reference serving weight (`#portion-grams` / `#thali-grams-N`) with `-25 g` / `+25 g` stepper buttons and live preview refresh on edit or suggestion switch.
   - Five-tile macro grid (`Calories`, `Protein`, `Carbs`, `Fat`, `Fibre`) displays immediately with an amber `Estimated (...)` badge; locking in confirmation updates the card to a green `User confirmed` badge.
4. **Multi-Item Thali Sync:**
   - Hovering or focusing a `.thali-item-card` highlights its matching numbered box on `#box-canvas`.
   - Each card stays independently editable and confirmable; `#thali-totals` displays both immediate unconfirmed thali estimates and final user-confirmed totals.

---

## 3. Honesty & Safety Invariants

- Never hide low-confidence suggestions; always label `< 35%` predictions `low confidence`.
- Never present reference serving weights or macro previews as exact visual measurements or user-confirmed values.
- Always surface raw-vs-cooked method notes (and the raw-potato resistant-starch warning) and unknown hidden ingredients.
