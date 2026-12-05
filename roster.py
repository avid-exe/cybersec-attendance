"""Read-only matching of the previous session's student roster."""

import re


class RosterConflict(ValueError):
    pass


def find_student(rows, matric):
    if len(rows) < 2:
        raise ValueError("Roster headers missing")
    headers = [value.strip().casefold() for value in rows[1]]
    aliases = {
        "full_name": ("full name",),
        "matric_no": ("matric no", "matric number"),
        "department": ("department",),
    }
    columns = {}
    for field, names in aliases.items():
        matches = [i for i, label in enumerate(headers) if label in names]
        if len(matches) != 1:
            raise ValueError("Roster columns missing or ambiguous")
        columns[field] = matches[0]
    found = None
    for row in rows[2:]:
        index = columns["matric_no"]
        if len(row) <= index or row[index].strip() != matric:
            continue
        if len(row) <= max(columns.values()):
            raise RosterConflict("Incomplete student record")
        student = {key: " ".join(row[i].split()) for key, i in columns.items()}
        if (not re.fullmatch(r"[0-9]{4}/[0-9]{4}", student["matric_no"])
                or any(not value or len(value) > 120 or value.startswith(("=", "+", "-", "@"))
                       for value in student.values())):
            raise RosterConflict("Invalid student record")
        if found and any(found[key].casefold() != student[key].casefold() for key in student):
            raise RosterConflict("Conflicting student records")
        found = found or student
    return found
