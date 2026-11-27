# Ledger visual system

Approved Hallmark full redesign, app-screen scope: **A statement you can act on**.

Ledger is a quiet, precise editorial finance workspace. The user's own transactions, classified cash flow and unresolved review states carry the design. No stock imagery, invented trends, or financial claims.

- Keep the Georgia Ledger wordmark and forest-green identity. Use the existing local sans fallback for controls, text and tabular lining figures. No external font requests.
- Define all colors and font families in `frontend/src/tokens.css`. Derive light and dark surfaces independently; keep field boundaries and focus rings at 3:1 and normal text at 4.5:1 or better.
- Use one capped app container, a quiet desktop rail, and the existing focus-contained mobile navigation. Preserve destinations and in-memory navigation.
- Lead Overview with its successfully applied date range and net cash flow. Show income and expense alongside, and unresolved credits separately. Preserve all financial definitions and integer-cent values.
- Use flat, ruled transaction lists with right-aligned signed amounts, type, visible review labels, category, account and edit actions. Mobile controls use two columns where legible; every filter remains available.
- Reuse the existing API client, money formatter, query hooks and dialog focus hook. Styling and markup must not reinterpret financial values or change requests.
- Use sentence-case labels, restrained surfaces, visible keyboard focus, at least 44px control targets, reduced-motion support, and recoverable existing loading/empty/error states.
- Extend the same tokens and action hierarchy to Analytics, insight reviews, Settings and dialogs. Never hide important record data merely to fit a viewport.

Full-page and workflow verification uses fictional records in a disposable database in an isolated checkout. Captures, fixture files, downloads, and `.hallmark` runtime artifacts are not committed. Keep financial behavior changes outside this redesign.
