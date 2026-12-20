# Frontend Design System & Styling (`frontend/`)

## Overview

The **Sydrel** web dashboard (`frontend/`) uses **Tailwind CSS** (`tailwindcss@^3.4.4`) with a unified light theme configured in [frontend/tailwind.config.js](frontend/tailwind.config.js) and [frontend/src/index.css](frontend/src/index.css).

> **Removed Legacy Architecture:** The pre-refactor JavaScript `ThemeContext.js` dark/light toggle and legacy CRA Ant Design pages (`Alerts.js`, `Metrics.js`, `Dashboard.js`, `Prediction.js`) were removed during the `0.2.0` Vite + TypeScript migration. Dark mode is not currently implemented.

---

## Color Palette (`frontend/tailwind.config.js`)

| Token | Hex Value | Usage |
|---|---|---|
| `bg` | `#ffffff` | Primary card / input surfaces |
| `surface` | `#f8f9fa` | Page canvas background and subtle wells |
| `card` | `#ffffff` | Card containers |
| `border` | `#e2e8f0` | Dividers, table lines, card borders |
| `accent` | `#2563eb` | Primary buttons and interactive highlights |
| `success` | `#16a34a` | Healthy / passing reliability states (`>= 80`) |
| `warn` | `#d97706` | Degraded / warning states (`50–79.9`) |
| `danger` | `#dc2626` | Critical / failing / blocked states (`< 50`) |
| `text` | `#0f172a` | Primary headings and body copy |
| `subtext` | `#475569` | Secondary labels and metadata |
| `muted` | `#64748b` | Subtle hints |

Fonts configured in Tailwind:
- `font-sans`: `'Inter', 'system-ui', 'sans-serif'`
- `font-mono`: `'JetBrains Mono', 'Fira Code', 'monospace'`

---

## Shared Utility Classes (`frontend/src/index.css`)

- `.card` — White card with border and subtle shadow (`bg-card border border-border rounded-xl shadow-card`)
- `.btn-primary` / `.btn-danger` — Standard action and destructive buttons with disabled states
- `.badge-blue`, `.badge-success`, `.badge-danger`, `.badge-warn`, `.badge-gray` — Status pills across dashboard, models, diagnosis, and API keys

---

## Brand Assets

- Repository README logo: [sydrel-logo2.png](sydrel-logo2.png)
- Dashboard navbar & login logo: [frontend/src/assets/sydrel-logo.png](frontend/src/assets/sydrel-logo.png)
