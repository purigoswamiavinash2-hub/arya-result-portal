"""
Arya Student Result Management System (CLI)
-------------------------------------------
Single source of truth synced with the Arya Student Portal web dashboard.
Uses Python standard library only (no pip install required).

Data files:
- students.json       : Primary JSON storage (used by CLI, server.py, and Web Portal)
- student_results.txt : Legacy Python dict-per-line export (auto-synced on save)
"""

from __future__ import annotations

import ast
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
JSON_FILE = BASE_DIR / "students.json"
TXT_FILE = BASE_DIR / "student_results.txt"

MAX_MARKS = 100
PASS_MARKS = 40
ROLL_PREFIX = "26E1ARTCS"
ENROLL_PREFIX = "26E/1AR/TCS/"


def get_demo_students() -> list[dict[str, Any]]:
    """Return default demo records with consistent grades and fixed roll numbers."""
    raw = [
        {"roll": "26E1ARTCS101", "enroll": "26E/1AR/TCS/501", "name": "Avinash Goswami", "eng": 92, "math": 98, "sci": 95},
        {"roll": "26E1ARTCS102", "enroll": "26E/1AR/TCS/502", "name": "Radha Sharma", "eng": 78, "math": 85, "sci": 88},
        {"roll": "26E1ARTCS103", "enroll": "26E/1AR/TCS/503", "name": "Kabir Singh", "eng": 62, "math": 74, "sci": 68},
        {"roll": "26E1ARTCS104", "enroll": "26E/1AR/TCS/504", "name": "Ishaan Verma", "eng": 45, "math": 50, "sci": 49},
        {"roll": "26E1ARTCS105", "enroll": "26E/1AR/TCS/505", "name": "Aarav Mehra", "eng": 30, "math": 35, "sci": 28},
    ]
    return [normalize_student(s) for s in raw]


def calculate_grade(per: float, eng: int, math: int, sci: int) -> str:
    """
    Unified grading rule (matches Web Portal):
    - Fail if ANY individual subject < 40 OR overall percentage < 40.
    - A+ (>=90), A (>=75), B (>=60), C (>=40).
    """
    if eng < PASS_MARKS or math < PASS_MARKS or sci < PASS_MARKS or per < PASS_MARKS:
        return "Fail"
    if per >= 90:
        return "A+"
    if per >= 75:
        return "A"
    if per >= 60:
        return "B"
    return "C"


def generate_next_ids(students: list[dict[str, Any]]) -> tuple[str, str]:
    """Generate the next unique Roll Number and Enrollment Number."""
    max_roll_num = 100
    max_enroll_num = 500
    for s in students:
        roll = str(s.get("roll", ""))
        enroll = str(s.get("enroll", ""))
        if roll.startswith(ROLL_PREFIX) and roll[len(ROLL_PREFIX):].isdigit():
            max_roll_num = max(max_roll_num, int(roll[len(ROLL_PREFIX):]))
        if enroll.startswith(ENROLL_PREFIX) and enroll[len(ENROLL_PREFIX):].isdigit():
            max_enroll_num = max(max_enroll_num, int(enroll[len(ENROLL_PREFIX):]))
    return f"{ROLL_PREFIX}{max_roll_num + 1:03d}", f"{ENROLL_PREFIX}{max_enroll_num + 1}"


def _parse_mark(value: Any, label: str) -> int:
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} marks must be a number.") from exc
    if not 0 <= num <= MAX_MARKS:
        raise ValueError(f"{label} marks must be between 0 and {MAX_MARKS}.")
    return num


def normalize_student(
    raw: dict[str, Any],
    fallback_roll: str = "",
    fallback_enroll: str = "",
) -> dict[str, Any]:
    """Validate fields and recompute total, percentage, grade, and status."""
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ValueError("Student name cannot be empty.")

    eng = _parse_mark(raw.get("eng"), "English")
    math = _parse_mark(raw.get("math"), "Mathematics")
    sci = _parse_mark(raw.get("sci"), "Science")

    total = eng + math + sci
    per = round(total / 3, 2)
    grade = calculate_grade(per, eng, math, sci)
    status = "Fail" if grade == "Fail" else "Pass"

    roll = str(raw.get("roll", "")).strip() or fallback_roll
    enroll = str(raw.get("enroll", "")).strip() or fallback_enroll

    return {
        "roll": roll,
        "enroll": enroll,
        "name": name,
        "eng": eng,
        "math": math,
        "sci": sci,
        "total": total,
        "per": per,
        "grade": grade,
        "status": status,
    }


def export_txt(students: list[dict[str, Any]], path: Path = TXT_FILE) -> None:
    """Export student records in Python dict-per-line format (safe with ast.literal_eval)."""
    with path.open("w", encoding="utf-8") as f:
        for s in students:
            f.write(repr(s) + "\n")


def import_txt(path: Path = TXT_FILE) -> tuple[list[dict[str, Any]], int]:
    """Safely parse legacy student_results.txt using ast.literal_eval (never eval)."""
    imported: list[dict[str, Any]] = []
    errors = 0
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            trimmed = line.strip()
            if not trimmed:
                continue
            try:
                data = ast.literal_eval(trimmed)
                if not isinstance(data, dict):
                    errors += 1
                    continue
                next_roll, next_enroll = generate_next_ids(imported)
                imported.append(normalize_student(data, next_roll, next_enroll))
            except (SyntaxError, ValueError, TypeError):
                errors += 1
    return imported, errors


def save_students(students: list[dict[str, Any]], sync_txt: bool = True) -> None:
    """Save students atomically to students.json (and optionally mirror student_results.txt)."""
    cleaned: list[dict[str, Any]] = []
    seen_rolls: set[str] = set()
    for item in students:
        next_roll, next_enroll = generate_next_ids(cleaned)
        rec = normalize_student(item, next_roll, next_enroll)
        if not rec["roll"] or rec["roll"] in seen_rolls:
            rec["roll"], rec["enroll"] = next_roll, next_enroll
        seen_rolls.add(rec["roll"])
        cleaned.append(rec)

    tmp_file = JSON_FILE.with_suffix(".json.tmp")
    with tmp_file.open("w", encoding="utf-8") as f:
        json.dump(cleaned, f, indent=2, ensure_ascii=False)
    tmp_file.replace(JSON_FILE)

    if sync_txt:
        export_txt(cleaned, TXT_FILE)


def load_students(create_demo_if_missing: bool = False) -> list[dict[str, Any]]:
    """Load students from students.json, with fallback to student_results.txt."""
    if JSON_FILE.exists():
        try:
            with JSON_FILE.open("r", encoding="utf-8") as f:
                raw_list = json.load(f)
            if isinstance(raw_list, list):
                students: list[dict[str, Any]] = []
                for item in raw_list:
                    if isinstance(item, dict):
                        next_roll, next_enroll = generate_next_ids(students)
                        try:
                            students.append(normalize_student(item, next_roll, next_enroll))
                        except ValueError:
                            continue
                return students
        except (json.JSONDecodeError, OSError):
            print(f"[!] Warning: Could not read {JSON_FILE.name}.")

    if TXT_FILE.exists():
        imported, _ = import_txt(TXT_FILE)
        if imported:
            save_students(imported, sync_txt=False)
            return imported

    if create_demo_if_missing:
        demo = get_demo_students()
        save_students(demo, sync_txt=True)
        return demo

    return []


# ---------------------------------------------------------------------------
# CLI Helpers & Display
# ---------------------------------------------------------------------------

def prompt_mark(label: str, default: int | None = None) -> int:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"  {label} (0-100){suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        try:
            return _parse_mark(raw, label)
        except ValueError as err:
            print(f"  [!] {err}")


def print_table(students: list[dict[str, Any]]) -> None:
    if not students:
        print("\n  No student records found.")
        return

    header = (
        f"{'Roll No':<14} {'Name':<22} {'Eng':>4} {'Math':>5} {'Sci':>4} "
        f"{'Total':>6} {'Pct':>7} {'Grade':>6} {'Status':>7}"
    )
    print("\n" + "=" * len(header))
    print(header)
    print("-" * len(header))
    for s in students:
        print(
            f"{s['roll']:<14} {s['name'][:21]:<22} {s['eng']:>4} {s['math']:>5} {s['sci']:>4} "
            f"{s['total']:>6} {s['per']:>6.2f}% {s['grade']:>6} {s['status']:>7}"
        )
    print("=" * len(header))

    count = len(students)
    avg = sum(s["per"] for s in students) / count
    passed = sum(1 for s in students if s["status"] == "Pass")
    topper = max(students, key=lambda s: s["per"])
    print(
        f"  Total: {count} | Class Avg: {avg:.2f}% | "
        f"Pass Rate: {(passed / count) * 100:.1f}% | "
        f"Topper: {topper['name']} ({topper['per']:.2f}%)"
    )


def find_student_index(students: list[dict[str, Any]], query: str) -> int | None:
    q = query.strip().lower()
    if not q:
        return None
    for idx, s in enumerate(students):
        if s["roll"].lower() == q:
            return idx
    matches = [idx for idx, s in enumerate(students) if q in s["name"].lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        print("\n  Multiple students matched:")
        for idx in matches:
            s = students[idx]
            print(f"    - {s['roll']} | {s['name']} ({s['per']:.2f}%)")
        roll_pick = input("  Enter exact Roll No from above: ").strip().lower()
        for idx in matches:
            if students[idx]["roll"].lower() == roll_pick:
                return idx
    return None


def print_marksheet(student: dict[str, Any]) -> None:
    date_str = datetime.now().strftime("%d-%b-%Y")
    subjects = [
        ("ENG-101", "English Language & Communication", student["eng"]),
        ("MTH-102", "Engineering Mathematics-I", student["math"]),
        ("SCI-103", "Applied Sciences & Mechanics", student["sci"]),
    ]
    print("\n" + "#" * 72)
    print("ARYA COLLEGE OF ENGINEERING, JAIPUR".center(72))
    print("SP-40, RIICO Industrial Area, Kukas, Jaipur (Affiliated to RTU)".center(72))
    print("STATEMENT OF GRADES & MARKS (Annual Examination - 2026)".center(72))
    print("-" * 72)
    print(f"  Student Name  : {student['name'].upper():<28} Roll No   : {student['roll']}")
    print(f"  Course/Branch : B.Tech. (CSE)               Enroll No : {student['enroll']}")
    print(f"  Institution   : Arya College of Engg.       Date      : {date_str}")
    print("-" * 72)
    print(f"  {'Code':<9} {'Subject':<35} {'Max':>4} {'Min':>4} {'Obt':>4} {'Grade':>6}")
    print("-" * 72)
    for code, title, marks in subjects:
        sub_grade = calculate_grade(float(marks), marks, marks, marks)
        print(f"  {code:<9} {title:<35} {100:>4} {40:>4} {marks:>4} {sub_grade:>6}")
    print("-" * 72)
    print(
        f"  Total: {student['total']} / 300   |   Percentage: {student['per']:.2f}%   |   "
        f"Overall Grade: {student['grade']}   |   Result: {student['status'].upper()}"
    )
    print("#" * 72)


# ---------------------------------------------------------------------------
# Menu Actions
# ---------------------------------------------------------------------------

def action_add(students: list[dict[str, Any]]) -> None:
    print("\n--- Add New Student ---")
    name = input("  Student Name: ").strip()
    if not name:
        print("  [!] Name cannot be empty.")
        return

    default_roll, default_enroll = generate_next_ids(students)
    roll = input(f"  Roll Number [{default_roll}]: ").strip() or default_roll
    if any(s["roll"].lower() == roll.lower() for s in students):
        print(f"  [!] Roll number '{roll}' already exists.")
        return

    eng = prompt_mark("English")
    math = prompt_mark("Mathematics")
    sci = prompt_mark("Science")

    record = normalize_student(
        {"roll": roll, "enroll": default_enroll, "name": name, "eng": eng, "math": math, "sci": sci}
    )
    students.append(record)
    save_students(students)
    print(
        f"  [+] Added {record['name']} ({record['roll']}) | "
        f"Total: {record['total']} | {record['per']:.2f}% | Grade: {record['grade']} ({record['status']})"
    )


def action_search(students: list[dict[str, Any]]) -> None:
    query = input("\nSearch by Name or Roll No: ").strip().lower()
    if not query:
        print("  [!] Enter a name or roll number.")
        return
    matches = [s for s in students if query in s["name"].lower() or query in s["roll"].lower()]
    print_table(matches)


def action_update(students: list[dict[str, Any]]) -> None:
    if not students:
        print("\n  No students to update.")
        return
    query = input("\nEnter Roll No or Name of student to update: ")
    idx = find_student_index(students, query)
    if idx is None:
        print("  [!] Student not found.")
        return

    old = students[idx]
    print(f"\n--- Updating {old['name']} ({old['roll']}) [Press Enter to keep current value] ---")
    new_name = input(f"  Name [{old['name']}]: ").strip() or old["name"]
    eng = prompt_mark("English", old["eng"])
    math = prompt_mark("Mathematics", old["math"])
    sci = prompt_mark("Science", old["sci"])

    students[idx] = normalize_student(
        {"roll": old["roll"], "enroll": old["enroll"], "name": new_name, "eng": eng, "math": math, "sci": sci}
    )
    save_students(students)
    print(f"  [+] Updated {students[idx]['name']} -> {students[idx]['per']:.2f}% ({students[idx]['grade']})")


def action_delete(students: list[dict[str, Any]]) -> None:
    if not students:
        print("\n  No students to delete.")
        return
    query = input("\nEnter Roll No or Name of student to delete: ")
    idx = find_student_index(students, query)
    if idx is None:
        print("  [!] Student not found.")
        return

    target = students[idx]
    confirm = input(f"  Delete {target['name']} ({target['roll']})? (y/N): ").strip().lower()
    if confirm == "y":
        students.pop(idx)
        save_students(students)
        print("  [+] Record deleted.")
    else:
        print("  Cancelled.")


def action_sort(students: list[dict[str, Any]]) -> None:
    if not students:
        print("\n  No records to sort.")
        return
    print("\nSort by:  1) Name (A-Z)  2) Percentage (High-Low)  3) Percentage (Low-High)  4) Roll No")
    choice = input("  Choose (1-4): ").strip()
    if choice == "1":
        view = sorted(students, key=lambda s: s["name"].lower())
    elif choice == "2":
        view = sorted(students, key=lambda s: s["per"], reverse=True)
    elif choice == "3":
        view = sorted(students, key=lambda s: s["per"])
    elif choice == "4":
        view = sorted(students, key=lambda s: s["roll"])
    else:
        print("  [!] Invalid sort choice.")
        return
    print_table(view)


def action_marksheet(students: list[dict[str, Any]]) -> None:
    if not students:
        print("\n  No students available.")
        return
    query = input("\nEnter Roll No or Name for marksheet: ")
    idx = find_student_index(students, query)
    if idx is None:
        print("  [!] Student not found.")
        return
    print_marksheet(students[idx])


def action_import_export(students: list[dict[str, Any]]) -> None:
    print("\n--- Sync / Import / Export ---")
    print("  1) Export student_results.txt (legacy Python dict format)")
    print("  2) Import from student_results.txt (merge by Roll No / Name)")
    print("  3) Load Demo Data (replaces current records)")
    choice = input("  Choose (1-3): ").strip()

    if choice == "1":
        export_txt(students, TXT_FILE)
        print(f"  [+] Exported {len(students)} records to {TXT_FILE.name}")
    elif choice == "2":
        try:
            imported, errors = import_txt(TXT_FILE)
        except FileNotFoundError as err:
            print(f"  [!] {err}")
            return
        if not imported:
            print("  [!] No valid records found.")
            return
        for imp in imported:
            match_idx = next(
                (i for i, s in enumerate(students) if s["name"].lower() == imp["name"].lower()),
                None,
            )
            if match_idx is not None:
                imp["roll"] = students[match_idx]["roll"]
                imp["enroll"] = students[match_idx]["enroll"]
                students[match_idx] = imp
            else:
                imp["roll"], imp["enroll"] = generate_next_ids(students)
                students.append(imp)
        save_students(students)
        print(f"  [+] Imported {len(imported)} records (skipped {errors} invalid lines).")
    elif choice == "3":
        confirm = input("  Replace current records with demo data? (y/N): ").strip().lower()
        if confirm == "y":
            students[:] = get_demo_students()
            save_students(students)
            print("  [+] Demo data loaded.")
    else:
        print("  [!] Invalid option.")


def main() -> None:
    students = load_students(create_demo_if_missing=True)
    while True:
        print("\n" + "=" * 46)
        print("   ARYA STUDENT RESULT MANAGEMENT (CLI)")
        print("=" * 46)
        print("  1. Add Student")
        print("  2. View All Students & Summary")
        print("  3. Search Student")
        print("  4. Update Student")
        print("  5. Delete Student")
        print("  6. Sort / Leaderboard")
        print("  7. Print Student Marksheet")
        print("  8. Import / Export TXT / Load Demo")
        print("  9. Launch Live Web Server (Student + Admin Portals)")
        print(" 10. Reset Admin Portal Password")
        print("  0. Exit")
        print("-" * 46)

        choice = input("Select option (0-10): ").strip()
        if choice == "1":
            action_add(students)
        elif choice == "2":
            print_table(students)
        elif choice == "3":
            action_search(students)
        elif choice == "4":
            action_update(students)
        elif choice == "5":
            action_delete(students)
        elif choice == "6":
            action_sort(students)
        elif choice == "7":
            action_marksheet(students)
        elif choice == "8":
            action_import_export(students)
        elif choice == "9":
            try:
                import server
                server.run_server()
            except KeyboardInterrupt:
                print("\n  Server stopped. Returning to CLI menu...")
            students = load_students()
        elif choice == "10":
            import server
            import getpass
            user = input("  New Admin Username [admin]: ").strip() or "admin"
            pw = getpass.getpass("  New Admin Password (min 6 chars): ")
            try:
                server.set_admin_credentials(user, pw)
                print(f"  [+] Admin login updated for username '{user}'.")
            except ValueError as err:
                print(f"  [!] {err}")
        elif choice == "0":
            print("\nGoodbye!")
            break
        else:
            print("  [!] Invalid option. Please enter 0-10.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting...")
        sys.exit(0)
