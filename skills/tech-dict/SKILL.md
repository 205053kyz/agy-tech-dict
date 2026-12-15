---
name: tech-dict
description: Open the zero-quota AGY Tech Dictionary (专业词典) right-side auxiliary pane for looking up English/technical words (e.g., TCP, Harness, API) with Chinese translations, domain-specific engineering meanings, British/American authentic audio pronunciation, Antigravity-style selection floating pill, and draggable/resizable popup card.
---

# AGY Tech Dictionary (`agy-tech-dict`)

Use this skill when the user asks to open the Tech Dictionary right-side pane, look up a technical English term in the dictionary UI, or manage their vocabulary book / desktop selection popup.

## Guidelines

1. **Open in the right auxiliary pane**: Call `open_tech_dict` (from the `agy-tech-dict_tech-dict` MCP server) with an optional `word` parameter. It renders exclusively in the right auxiliary pane (`aux_pane`), matching Antigravity's native right-side panels.
2. **Zero-quota workflow**: Once enabled, highlighting any English word shows a floating `[ 📖 查词 Alt+Q ]` pill right above the selection (or press `Alt+Q`, which never conflicts with `Ctrl+C` copy), opening a draggable, resizable, scrollable translation + UK/US audio card with **zero LLM token consumption**.
