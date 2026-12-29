# Accessibility Statement

## Our Commitment

OpenResearch AI is committed to making its web workspace and documentation usable for everyone, including people who rely on keyboards, screen readers, high-contrast modes, or zoomed viewports.

## Supported Environments

The web UI in `app/index.html` is designed to work across:
- Modern desktop and mobile browsers (Chrome, Edge, Firefox, Safari)
- Keyboard-only navigation (`Tab`, `Shift+Tab`, `Enter`, `Space`)
- Standard browser zoom (up to 200%) and responsive small-screen layouts

## Current Accessibility Features

- Semantic HTML landmarks and native controls (`<form>`, `<label>`, `<select>`, `<input>`, `<button>`, `<details>`, `<summary>`, `<table>`)
- Live status announcements using `role="status"` during streaming research and exports
- High-contrast text on light backgrounds without relying solely on color to convey stage names or links

## Known Limitations

- The live 4-stage pipeline indicator uses visual styling (`active` / `done` badges) alongside the `role="status"` text updates; screen-reader verbosity during rapid SSE transitions can be improved further.
- Exported files (CSV, BibTeX, JSON) open as downloads and assume a local viewer or editor.

## Reporting Accessibility Barriers

If you encounter an accessibility barrier in the UI or documentation, please [open an issue](https://github.com/Nareshkumar2583/OpenResearch-AI/issues/new/choose) and include:
1. The page or feature where you encountered the barrier
2. Your browser, OS, and assistive technology (if applicable)
3. What happened and what you expected
