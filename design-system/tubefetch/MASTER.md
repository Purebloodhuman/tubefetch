# Design System Master File — TubeFetch (Option 01: Obsidian Tape Deck)

> **LOGIC:** Global Source of Truth for TubeFetch UI implementation.
> **Theme Selected:** Option 01 — Obsidian Tape Deck (Tactile Hardware Studio · Dark)
> **Design Dials:** Variance 3/10 (Centered / Minimal) | Motion 3/10 (Subtle) | Density 6/10 (Standard)

---

## Color Palette

| Role | Hex | CSS Variable | Usage |
|------|-----|--------------|-------|
| Canvas Background | `#0D0E10` | `--color-bg` | Outer matte carbon dot-grid surface |
| Chassis Surface | `#16181C` | `--color-chassis` | Main hardware deck faceplate |
| Recessed Bay | `#0E1013` | `--color-recess` | Inset OLED preview, inputs, control bay, progress tray |
| Button / Switch | `#23262D` | `--color-switch` | Tactile hardware pill/button default |
| Button Hover | `#2B2F38` | `--color-switch-hover` | Tactile switch hover state |
| Active Switch | `#F2F3F5` | `--color-switch-active` | Selected tab / option surface |
| On Active Switch | `#111214` | `--color-on-switch-active` | Text/icon on active white switch |
| Accent / Primary CTA | `#FF5500` | `--color-accent` | Anodized safety-orange primary trigger & highlights |
| On Accent | `#0D0E10` | `--color-on-accent` | Dark ink on safety-orange CTA (~6.2:1 contrast) |
| Accent Edge / Shadow | `#993300` | `--color-accent-shadow` | Tactile 3D bottom lip on primary button |
| Foreground Primary | `#F2F3F5` | `--color-fg` | High-contrast primary labels & headings |
| Foreground Muted | `#8E95A2` | `--color-fg-muted` | Secondary metadata, hints, telemetry labels (≥4.8:1 on `#0E1013`/`#16181C`) |
| Border Subtle | `#252830` | `--color-border` | Panel dividers and recessed bay edges |
| Border Raised | `#343842` | `--color-border-raised` | Switch & control outlines |
| Status Ready / OK | `#22C55E` | `--color-success` | Active LED indicators & completed progress segments |
| Status Merging | `#F59E0B` | `--color-warning` | FFmpeg post-processing LED & segments |
| Destructive / Error | `#EF4444` | `--color-error` | Abort action, error banners, validation errors |
| Focus Ring | `#FF7733` | `--color-ring` | High-visibility keyboard focus outline |

---

## Typography

- **UI Sans:** `'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif`
- **Telemetry Monospace:** `'JetBrains Mono', 'Cascadia Code', 'Consolas', monospace`
- **Tabular Numerals:** `font-variant-numeric: tabular-nums` on all percentages, speeds, ETAs, durations, resolutions, and file sizes.

---

## Spacing & Geometry

- **Rhythm:** 4/8px scale (`4px`, `8px`, `12px`, `16px`, `20px`, `24px`, `32px`)
- **Radii:** Chassis `16px`, Recessed bay `10px`, Switches `8px`, Primary CTA `10px`, LED segments `2px`
- **Motion:** Tactile press (`translateY(1px–2px)`), `150–200ms ease` color/border transitions; zero layout-shifting scale transforms; full `@media (prefers-reduced-motion: reduce)` compliance.

---

## Component & Accessibility Checklist

- [ ] Vector SVG icons only (no emojis); `aria-hidden="true"` on decorative icons beside text
- [ ] Explicit `aria-label` on icon-only controls (Paste, Clear, Dismiss)
- [ ] `cursor: pointer` on all clickable elements
- [ ] ≥4.5:1 text contrast across all surfaces (chassis, recessed bay, active switch, orange CTA)
- [ ] Keyboard-accessible `role="tablist"` / `role="tab"` / `aria-selected` mode switch bank
- [ ] Skeleton loading card with `aria-busy="true"` while fetching video info
- [ ] Inline field validation via `aria-describedby` + top-level `role="alert"` error panel
- [ ] Segmented LED progress bar with `role="progressbar"` (`aria-valuenow`, `aria-valuemin`, `aria-valuemax`) and `aria-live="polite"` status text
- [ ] Responsive cleanly across `375px`, `768px`, `1024px`, and `1440px` with zero horizontal scroll
