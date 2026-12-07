---
version: "DESIGN.md Pro"
name: Supply Chain Intelligence Copilot (Databricks Design Language)
analyzedBy: getdesign.md
license: "getdesign.md License (https://getdesign.md/license)"
# Derived from VoltAgent/awesome-design-md Databricks Analysis (third-party analysis, not affiliated with Databricks).
# Keep the analyzedBy and license lines when copying or sharing this file.
description: "Enterprise supply chain operations and AI decision-support design system adopting the Databricks design language: warm stone and crisp white analytical bands anchored by deep navy-teal navigation, DM Sans display and body copy paired with DM Mono metadata, square architectural geometry, and disciplined red primary actions."
---

# DESIGN.md: Supply Chain Intelligence Copilot

## 1. Design Read & Liveliness Dials

Reading this as: enterprise supply chain operations and AI decision-support web application for Nusantara Distribusi Pangan (ops managers, supply chain analysts, and viewers), in a Databricks-inspired data-platform editorial precision style (warm stone and white analytical bands anchored by deep navy-teal navigation, square geometry, DM Sans + DM Mono typography, and disciplined red primary actions), dial **ENERGY 2 / RHYTHM 2 / MOTION 1**.

- **ENERGY 2 (Balanced)**: Confident enterprise authority without decorative noise. Deep Navy (`#0b2026`) anchors navigation and AI Copilot surfaces against Warm Paper (`#f9f7f4`) and Canvas (`#ffffff`).
- **RHYTHM 2 (Consistent with purposeful breaks)**: Analytical data cards sit on uniform grids, separated by distinct horizontal surface bands (Topbar Canvas, Stone Filter Band, Warm Paper Workspace, Deep Navy Copilot Band / Tab Rail).
- **MOTION 1 (Hover states only)**: Clean color and border transitions on hover and focus. Zero endless pulse loops, zero floating animations, zero bounce or scroll-jacking.
- **Identity Motif**: Square architectural precision (`0px` corners on operational containers, buttons, inputs, tables), crisp 1px hairline dividers (`#dce0e2` light / `#143d4a` dark), `DM Mono` uppercase eyebrows (`#bd2b26` light / `#ff9e94` dark), and Deep Navy (`#0b2026`) structural anchoring.
- **One Deliberate Accent**: Databricks Red (`#eb1600`, hover `#c81300`) reserved strictly for the single highest-priority action per screen/section and the thin 3px active navigation bar indicator.

## 2. Verified WCAG AA Color Palette & Roles

All color pairings below are verified against WCAG AA (4.5:1 normal text, 3.0:1 large text and non-text UI boundaries).

### Surfaces
| Token | Hex | Role |
|---|---|---|
| `--color-canvas` | `#ffffff` | Primary cards, inputs, tables, topbar |
| `--color-surface-warm` | `#f9f7f4` | Workspace canvas background, table header row, stat cells |
| `--color-surface-stone` | `#eeede9` | Global filter band, neutral badge fill, static loading bars |
| `--color-surface-ice` | `#edf2f8` | Info callouts, SQL evidence badges, active filter chips |
| `--color-navy-deep` | `#0b2026` | Sidebar rail, mobile drawer, Overview Copilot band, Login brand panel, SQL code ledger |
| `--color-navy-card` | `#162a31` | Cards and hover surfaces inside `#0b2026` bands |
| `--color-navy-pill` | `#21353b` | Inactive tab pills inside dark tab strips |
| `--color-navy-panel` | `#143d4a` | Active sidebar navigation fill, dark borders and dividers |
| `--color-navy-teal` | `#1b5162` | Form labels, table column headers, primary chart series (8.75:1 on white) |

### Ink & Borders
| Token | Hex | Contrast & Role |
|---|---|---|
| `--color-ink` | `#1b3139` | Primary text (13.59:1 on canvas, 12.71:1 on warm paper, 11.60:1 on stone) and dark secondary CTA fill |
| `--color-ink-muted` | `#5a6f77` | Secondary descriptions and metadata (5.28:1 on canvas, 4.94:1 on warm paper, 4.51:1 on stone) |
| `--color-ink-muted-strong` | `#4a5e66` | High-legibility muted text on stone surfaces (5.81:1 on stone) |
| `--color-ink-pale` | `#c4ccd6` | Secondary text on navy-deep (10.37:1) and navy-card (9.19:1) |
| `--color-ink-subtle` | `#90a5b1` | Tertiary labels on navy-deep (6.57:1) and navy-card (5.82:1) |
| `--color-hairline` | `#dce0e2` | Card borders, table gridlines, section hairlines |
| `--color-input-border` | `#73878e` | Input, select, and outline button borders (3.52:1 on warm paper, 3.76:1 on white, WCAG 1.4.11 compliant) |

### Brand, Accent & Links
| Token | Hex | Contrast & Role |
|---|---|---|
| `--color-primary` | `#eb1600` | Primary CTA fill ONLY with `#ffffff` text (4.52:1 PASS). Never used as body text on warm paper. |
| `--color-primary-hover` | `#c81300` | Primary CTA hover fill with `#ffffff` text (5.92:1 PASS) |
| `--color-coral` | `#ff5f46` | Display lead highlight on navy-deep (5.59:1 PASS) |
| `--color-coral-soft` | `#ff9e94` | DM Mono eyebrows on navy-deep (8.46:1) and navy-card (7.50:1) |
| `--color-eyebrow-red` | `#bd2b26` | DM Mono eyebrows on canvas (5.94:1) and warm paper (5.55:1) |
| `--color-link` | `#016bc1` | Hyperlinks and focus outline on light surfaces (5.42:1 on canvas, 5.07:1 on warm paper, 4.82:1 on ice) |
| `--color-link-on-dark` | `#8acaff` | Links and focus outline on dark surfaces (9.59:1 on navy-deep) |
| `--color-mint` | `#9ed6c4` | Accent highlight on dark (10.31:1) or badge border/fill paired with `#1b3139` ink (8.33:1) |

### Semantic Status States
| State | Text / Foreground | Surface / Fill | Border / Contrast |
|---|---|---|---|
| Success (`ok`) | `#006644` (badge), `#00875c` (on white, 4.55:1) | `#ebf7f3` (badge), `#00704b` (button + white, 6.14:1) | `#9ed6c4` (6.41:1 badge) |
| Warning (`warning`) | `#925600` (5.54:1) | `#fef7e8` | `#e5be67` |
| Critical (`critical`) | `#b42318` (badge 5.99:1, button + white 6.57:1) | `#fdf2f0` (badge), `#b42318` (button) | `#f2b8b2` |
| Info (`info`) | `#015aa3` (6.23:1) | `#edf2f8` | `#bdd4ea` |
| Neutral (`neutral`) | `#4a5e66` (5.81:1) | `#eeede9` | `#cfd6d9` |

## 3. Typography Rules

- **Sans**: `DM Sans` (weights `400`, `500`, `600`, `700`) via `next/font/google`.
- **Mono**: `DM Mono` (weights `400`, `500`) via `next/font/google` for uppercase eyebrows, form labels, table headers, KPI figures, tabular numbers, timestamps, IDs (`SKU`, `PO`, `SHP`), and pagination controls.
- **Weight Discipline**: Page titles (`h1`) and card headings (`h2`) use weight `500` (`DM Sans`), never heavy bold `700`. Size and monospace eyebrows carry hierarchy. Bold `700` is reserved for active tab labels only.

| Role | Family | Size | Weight | Tracking |
|---|---|---|---|---|
| Page Title (`h1`) | DM Sans | `clamp(1.5rem, 2.4vw, 2rem)` | `500` | `-0.01em` |
| Card Title (`h2`) | DM Sans | `16px` (`1rem`) | `500` | `0` |
| Body | DM Sans | `14px` | `400` | `0` |
| Eyebrow | DM Mono | `11px` | `400` / `500` | `0.06em` (uppercase) |
| KPI Figure | DM Mono | `clamp(1.3rem, 1.8vw, 1.6rem)` | `400` | `0` (`tabular-nums`) |
| Form & Table Header | DM Mono | `11px` | `500` | `0.04em` (uppercase) |
| Status Badge | DM Mono | `11px` | `500` | `0.02em` |

## 4. Shape Scale & Elevation

### Border Radius Scale
- `0px` (`rounded-none`): Buttons, inputs, selects, textareas, cards, tables, modals, sidebar links, chart bars.
- `11px` (`rounded-[11px]`): Semantic status badges and active filter chips.
- `20px` (`rounded-[20px]`): Pill tabs inside dark `tab-pill` bars (Procurement, Admin).

### Depth & Elevation
- **Level 0 (Flat)**: Standard cards, tables, inputs, and surface bands separated by 1px hairlines (`#dce0e2`).
- **Level 1 (`0 4px 15px rgba(27, 49, 57, 0.10)`)**: Lifted focal surfaces (hover state on drilldown KPI cards, elevated Copilot prompt composer, Approvals detail card, Recommendation draft form, InfoTip popover).
- **Level 2 (`0 9px 18px rgba(27, 49, 57, 0.08), 0 4px 8px rgba(27, 49, 57, 0.05)`)**: Login form card overlapping the split warm-paper stage.

## 5. Responsive Breakpoints & Touch Targets

- **3-State Layout Reflow**:
  - Mobile (`< 640px`): Single-column cards/KPIs (1 col), 2-column filter grid, compact sticky topbar with labeled `Menu` trigger (`44px`), non-sticky filter band so viewport content stays unblocked, zero horizontal overflow.
  - Tablet / Small Laptop (`640px` to `1279px`): 2-3 column KPI grid, 3-column filter grid, side-by-side detail layouts above `1024px`.
  - Desktop (`>= 1280px`): Persistent `256px` Deep Navy left rail (`xl:w-64`), 6-column KPI grid, inline global filter bar, `1440px` max-width analytical stage.
- **Tap Targets**: Primary buttons, inputs, select fields, mobile drawer close button, and nav items maintain `40px-44px` minimum height and clear spacing.

## 6. Design Justification Log (antislop R-31)

- **Why this color palette?** Deep Navy (`#0b2026`), Warm Paper (`#f9f7f4`), Canvas (`#ffffff`), and disciplined Databricks Red (`#eb1600`) separate structural chrome from analytical tables while guaranteeing WCAG AA contrast on every light and dark surface.
- **Why this layout?** A persistent dark navigation rail paired with a non-sticky Stone filter band keeps operational filters immediately reachable across all pages without consuming vertical viewport height on mobile phones.
- **Why this typography?** `DM Sans` weight 500 provides calm editorial legibility for Indonesian operational copy, while `DM Mono` with `tabular-nums` makes KPI counts, percentages, SQL evidence, and order IDs scan cleanly like engineering telemetry.
- **Why this spacing & rhythm?** Compact 16-20px internal card padding keeps dense tables and KPIs scannable, while 24-32px gaps and band shifts (`Canvas` -> `Stone` -> `Warm Paper` -> `Deep Navy`) separate decision sections without heavy borders.
- **Why square cards & pill tabs?** Square `0px` corners unify analytical tables, inputs, and CTAs with financial-report restraint, while `20px` pill tabs on dark strips signal view-switching controls distinctly from action buttons.
- **Why these icons?** Minimal Lucide functional icons (`MessageSquareText` replacing generic `Bot` for Copilot, directional arrows for drilldowns, semantic state icons paired with text labels) clarify affordances without decorative clutter.
