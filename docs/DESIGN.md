# Pass Open? design notes

Principles: restraint, hierarchy before colour, whitespace as structure, one accent colour, calm. The answer is the product; everything else recedes.

## Colour
| Token | Hex | Use |
|---|---|---|
| canvas | `#ffffff` | cards, page |
| parchment | `#f5f5f7` | page background, secondary panels |
| hairline | `#e5e5e7` | borders, dividers |
| ink | `#1d1d1f` | headings, primary text |
| body | `#424245` | body text |
| muted | `#6e6e73` | metadata, sources, timestamps |
| accent | `#0066cc` | the only interactive colour: primary button, links, focus |
| go | `#15803d` / `#f0fdf4` | "Go", open road |
| caution | `#b45309` / `#fffbeb` | "Go, but turn back by", 4×4 rules, rules starting later |
| stop | `#b91c1c` / `#fef2f2` | "Don't go", closed road, tripwire |

Status colours are only for status. Every status also has a text label and an icon.

## Type
Inter (system font fallback). Hero 48–56px/600, tight tracking. Page and section 20/17px/600. Body 15px/400, line height 1.5. Labels 13px/500. Metadata 12–13px. Times and scores are big numerals (28–32px/600, tabular).

## Space and shape
4px grid. Card padding 20–24px. Radii: 10px controls, 16px cards, full only for chips and badges. Hairline borders; shadows only on cards floating over the hero photo.

## Icons
lucide (ISC licence), 1.75px stroke, 18–20px. No emoji as UI icons.

## Motion
150ms colour and opacity transitions. A single soft pulse only for a time-critical trip alert. Nothing decorative.

## Responsive
Mobile first. Below 768px: one column, the check card overlaps the hero, the story steps scroll horizontally, and touch targets are 44px. From 1100px: three columns (traveller, road, updates and scouts).

Adapted from the design principles of the AI Answer Evaluator project (design/GLOBAL.md), and from Apple's and BMW M's restraint and precision. No layouts were copied.
