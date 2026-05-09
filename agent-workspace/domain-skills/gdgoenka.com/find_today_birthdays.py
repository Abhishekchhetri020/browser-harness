"""---
host: "*.gdgoenka.com"
intent: find_today_birthdays
steps_skipped: 6
last_verified: 2026-05-09
read_only: true
---

Returns today's student birthdays as a list of {admission_no, name, class_section, dob}
by scraping the Teacher Dashboard widget. Filters to today's date.
"""
import json
import time
from datetime import date

DASHBOARD_URL = "https://gdgdarbhanga.gdgoenka.com/TeacherDashboardApp/TeacherHome"


def find_today_birthdays(*, new_tab_fn, wait_for_load_fn, js_fn):
    new_tab_fn(DASHBOARD_URL)
    wait_for_load_fn(timeout=20)
    time.sleep(3)  # let widget render

    # Anchor on the H5.panel-title with whitespace-tolerant match, then walk to .panel-flat.
    raw = js_fn(r"""(() => {
      const titles = [...document.querySelectorAll('h5.panel-title')]
        .filter(h => /Upcoming\s+Student\s+Birthdays/i.test(h.textContent || ''));
      if (!titles.length) return JSON.stringify({error: 'no_panel'});
      let panel = titles[0].parentElement;
      while (panel && !(panel.classList && panel.classList.contains('panel-flat')))
        panel = panel.parentElement;
      const tbl = panel && panel.querySelector('table');
      if (!tbl) return JSON.stringify({error: 'no_table'});
      const rows = [...tbl.querySelectorAll('tbody tr')].map(tr =>
        [...tr.children].map(td => (td.innerText || '').trim()));
      return JSON.stringify({rows});
    })()""")

    data = json.loads(raw) if isinstance(raw, str) else raw
    if data.get("error"):
        return {"ok": False, "error": data["error"], "today_birthdays": []}

    today_dmy = date.today().strftime("%d-%m-%Y")  # ERP uses dd-mm-yyyy
    today_birthdays = []
    upcoming = []
    for r in data["rows"]:
        if len(r) < 5:
            continue
        sr_no, adm, name, cls_sec, dob = r[0], r[1], r[2], r[3], r[4]
        entry = {"admission_no": adm, "name": name, "class_section": cls_sec, "dob": dob}
        # DOB format: 09-05-2017 -> compare day/month to today
        try:
            dob_dm = dob[:5]    # "09-05"
            today_dm = today_dmy[:5]
            if dob_dm == today_dm:
                today_birthdays.append(entry)
            else:
                upcoming.append(entry)
        except Exception:
            upcoming.append(entry)

    return {"ok": True, "today_birthdays": today_birthdays, "upcoming": upcoming}
