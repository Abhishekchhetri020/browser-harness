# GDGoenka — School ERP (EduNext)

`https://gdgdarbhanga.gdgoenka.com` — CBSE school management portal for **G.D. Goenka Public School, Darbhanga**, served by the EduNext platform. The same skills should generalize across other `*.gdgoenka.com` deployments since the underlying ERP is shared. Anchor URLs:

- Application Dashboard: `/applicationgrid`
- Teacher Dashboard (carries the **Upcoming Student Birthdays** widget): `/TeacherDashboardApp/TeacherHome`
- Compose communication: `/studentmanagementapp/UpdateTeacherCommunication`
- Outbox (Parent-Teacher Communication — see warning below): `/studentmanagementapp/TeacherParentTeacherComm`

## Cascade order rule (do not reorder)

The Compose form has six dropdowns whose values *must* be set in this order, with a settle-wait between each step that fires an AJAX cascade:

```
Communication to (Student=1) → Type (Birthday=4) → Academic Year → Class
   → wait ~1.5s for /sectionid options to populate
   → Section
   → wait ~1.5s for /studentid options to populate
   → Student
```

Setting **Student Type before Class** silently breaks the cascade — the Section list never repopulates. Setting **Section before Class settles** picks the wrong year's section.

## select2 widget rule

All dropdowns on the Compose page render via **select2** (not `<select>` directly, not bootstrap-select). Setting `el.value = "..."` and dispatching `input`/`change` events looks correct in JS probes (the underlying `<select>` does update) but the visible widget keeps showing the placeholder, **and the server-side validator rejects the submission**. Always go through `set_select(selector, value=...|label=...|label_substring=...)` from the harness, which knows the select2 dance.

## Native `confirm` dialog rule

The Send button triggers `window.confirm("Do you want to send Communication ?")`. Browser-harness blocks on it unless either:

1. `wait_for_load(auto_handle_dialogs="accept")` is in flight when the dialog appears, or
2. `window.confirm` is pre-stubbed to return true.

The skill in `compose_birthday_wish.py` uses **both** as belt-and-suspenders.

## Outbox is the wrong place rule

`/studentmanagementapp/TeacherParentTeacherComm` is the **Parent-Teacher** communication outbox. Birthday-type sends do **not** appear there — they're filed under a different communication channel. Verify a Birthday-type send by viewing the recipient student's parent-dashboard "Communications" panel, not from the sender Outbox. Don't waste a session searching the Outbox for the message you just sent.

## Teacher vs Principal role-context rule

A single account may be elevated mid-session — the same login can land on the **Teacher Dashboard** at first and on the **Principal Dashboard** after an admin nudge. The two roles unlock different dropdown cascades (Principal sees all classes, Teacher sees only assigned). Read `page_info()['session_signals']['header_text']` to detect which dashboard you're on before assuming a class list will be available.

## Worked example: list today's student birthdays (read-only)

```python
from find_today_birthdays import find_today_birthdays

result = find_today_birthdays(
    new_tab_fn=new_tab,
    wait_for_load_fn=wait_for_load,
    js_fn=js,
)
# {"ok": True, "today_birthdays": [{"admission_no": "...", "name": "...", "class_section": "...", "dob": "..."}], "upcoming": [...]}
```

The "Upcoming Student Birthdays" widget on the Teacher Dashboard is hidden behind an auto-loading **Daily Alert** modal on first visit. The AX-tree text won't show the widget panel-title until the H5 is found via DOM walk — `find_today_birthdays.py` does the walk for you.

## Inventory

| File | Read-only | Intent |
|---|---|---|
| `README.md` | — | This overview. |
| `list_today_birthdays.md` | yes | Prose recipe for inspecting today's birthday widget. |
| `find_today_birthdays.py` | yes | Codified scrape returning structured `{today_birthdays, upcoming}`. |
| `compose_birthday_wish.py` | **no — sends** | Codified Compose → Send flow for one Birthday-type message. |
