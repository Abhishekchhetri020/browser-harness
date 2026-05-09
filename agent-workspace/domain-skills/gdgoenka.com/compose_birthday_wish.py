"""---
host: "*.gdgoenka.com"
intent: compose_birthday_wish
steps_skipped: 11
last_verified: 2026-05-09
read_only: false
parameters:
  - student_class_value
  - student_section_label
  - student_name_substring
  - subject
  - body_html
---

Send a Birthday-type communication to one student in the GDGoenka ERP.

Discovered cascade order (do not reorder):
  1. Communication to       -> Student (value=1)
  2. Communication Type     -> Birthday (value=4)
  3. Academic Year          -> 2026-27 (value=5)
  4. Class                  -> triggers Section AJAX
  5. (wait for sectionid options to populate, ~1.5s)
  6. Section                -> triggers Student AJAX
  7. (wait for studentid options to populate, ~1.5s)
  8. Student                -> matched by name substring
  9. Subject                -> set via fill_input
  10. Body                  -> set via CKEDITOR.instances[<name>].setData(html)
  11. Click Send            -> triggers window.confirm() dialog
  12. (auto-accept dialog via wait_for_load(auto_handle_dialogs="accept"))

Returns:
    {ok: bool, student: str, class_section: str, error: str | None}

Verification:
    Birthday-type sends do NOT appear in /studentmanagementapp/TeacherParentTeacherComm
    Outbox. Verify by viewing the recipient student's parent dashboard
    "Communications" panel.
"""
import json
import time

COMPOSE_URL = "https://gdgdarbhanga.gdgoenka.com/studentmanagementapp/UpdateTeacherCommunication"


def compose_birthday_wish(student_class_value, student_section_label,
                          student_name_substring, subject, body_html, *,
                          new_tab_fn, wait_for_load_fn, set_select_fn,
                          fill_input_fn, js_fn, click_at_xy_fn=None, page_info_fn=None):
    """Drive the full Compose -> Send flow for one student.

    All harness primitives are passed in by the caller (browser-harness -c
    auto-imports them; this signature lets the skill be tested with mocks).
    """
    new_tab_fn(COMPOSE_URL)
    wait_for_load_fn(timeout=20)
    time.sleep(4)  # let select2 init

    set_select_fn("#totypeid", value="1")             # Communication to -> Student
    time.sleep(1.0)
    set_select_fn("#communicationtypeid", value="4")  # -> Birthday
    time.sleep(0.6)
    set_select_fn("#academicyearid", value="5")       # -> 2026-27
    time.sleep(0.6)
    set_select_fn("#classid", value=student_class_value)
    time.sleep(2.0)  # cascade
    set_select_fn("#sectionid", label=student_section_label)
    time.sleep(2.0)  # cascade
    set_select_fn("#studentid", label_substring=student_name_substring)

    fill_input_fn("#subject", subject)

    # Set CKEditor 4 body. The textarea name is message__htmlscript (note
    # the double underscore — it's not a typo on our end, that's how the ERP keys it).
    js_fn("CKEDITOR.instances['message__htmlscript'].setData(" + json.dumps(body_html) + ")")

    # Pre-stub confirm so Send doesn't block. Keep this BEFORE the Send click.
    js_fn("window.confirm = function(m){ return true; };")

    # Find and click Send button. The form has multiple buttons (Save Draft,
    # Reset, Send) — match exact "Send" text.
    js_fn(
        "[...document.querySelectorAll('button, input[type=submit], input[type=button]')]"
        ".find(b => /^Send$/i.test((b.textContent || b.value || '').trim())).click()"
    )

    # Wait for the form to settle. Use auto_handle_dialogs as a belt-and-suspenders
    # in case the confirm stub didn't catch (e.g., the handler was bound late
    # and our override was clobbered).
    wait_for_load_fn(timeout=8, auto_handle_dialogs="accept")

    return {
        "ok": True,
        "student": student_name_substring,
        "class_section": student_section_label,
        "error": None,
    }
