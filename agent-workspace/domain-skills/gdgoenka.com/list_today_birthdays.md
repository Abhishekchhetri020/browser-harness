---
host: "*.gdgoenka.com"
intent: list_today_birthdays
steps_skipped: 8
last_verified: 2026-05-09
read_only: true
---

# List today's student birthdays

The Teacher Dashboard at `/TeacherDashboardApp/TeacherHome` carries an **Upcoming Student Birthdays** widget rendered as a `panel-flat` panel containing a single `<table>`. The first column is `Sr. No.`, then admission number, student name, class-section (e.g. `I-A`), and DOB in `dd-mm-yyyy`. "Today" is just the rows where `dob[:5] == today.strftime("%d-%m")`.

## Steps

1. `new_tab("https://gdgdarbhanga.gdgoenka.com/TeacherDashboardApp/TeacherHome")` and `wait_for_load(timeout=20)`.
2. **Wait ~3 seconds** after load. The widget data is fetched after DOMContentLoaded and the panel renders empty until the AJAX completes.
3. **Dismiss the Daily Alert modal if it auto-loaded.** It floats above the dashboard on first visit and steals the AX-tree's first focusable region. The widget DOM is still present underneath, so JS-based scraping doesn't strictly need to dismiss it — but a `screenshot()` for debugging will be unhelpful until you do.
4. **Anchor on the H5.** The widget title is `<h5 class="panel-title">Upcoming Student Birthdays</h5>` with whitespace-tolerant inner text — match with `/Upcoming\s+Student\s+Birthdays/i`. Don't rely on positional indexing of `panel-title` elements; other widgets share the class.
5. **Walk to the `panel-flat` ancestor**, then query its first `<table>`. The table sits in a sibling `panel-body` div, but a generic ancestor walk avoids depending on the exact wrapper depth (it has changed at least once).
6. **Read rows from `tbody tr`**, not `table tr` — the header `<thead>` row would otherwise become the first entry.
7. **Filter to today** by comparing the first 5 chars of DOB (`dd-mm`) with `date.today().strftime("%d-%m")`. The ERP stores DOB in dd-mm-yyyy.
8. The widget shows up to ~7 days ahead, so non-today rows are still useful — return them as `upcoming`.

## Why not OCR the widget

The accessibility tree won't surface the widget's table cells consistently — the panel-title text appears, but row text is collapsed under generic `AXGroup` nodes. JS DOM extraction is faster, more reliable, and survives the Daily Alert modal being open.

## Why not use the API

EduNext exposes endpoints for student rosters but not a stable public birthday list endpoint. The widget is the only first-class surface, and reading it from the rendered DOM is one round trip.

See `find_today_birthdays.py` for the codified version.
