
#!/usr/bin/env python3

"""Safely update only relevance_grade values in a TSV assessment file."""

import argparse
import sys
from pathlib import Path


# assessment_id: (expected_old_grade, new_grade)
# GRADE_CHANGES = {
#     "CB-Q02-003": ("1", "0"),
#     "CB-Q02-008": ("1", "0"),
#     "CB-Q02-009": ("1", "2"),
#     "CB-Q02-010": ("1", "0"),
#     "CB-Q02-013": ("2", "1"),
#     "CB-Q02-015": ("2", "1"),
#     "CB-Q02-016": ("1", "0"),
# }

# GRADE_CHANGES = {
#     "CB-Q03-001": ("2", "1"),
#     "CB-Q03-004": ("1", "2"),
#     "CB-Q03-005": ("2", "1"),
#     "CB-Q03-007": ("1", "2"),
#     "CB-Q03-009": ("1", "0"),
#     "CB-Q03-012": ("1", "2"),
#     "CB-Q03-013": ("2", "1"),
#     "CB-Q03-017": ("1", "0"),
#     "CB-Q03-018": ("1", "2"),
#     "CB-Q03-020": ("2", "1"),
# }

# GRADE_CHANGES = {
#     "CB-Q04-003": ("1", "2"),
#     "CB-Q04-004": ("1", "2"),
#     "CB-Q04-010": ("1", "2"),
#     "CB-Q04-019": ("2", "1"),
# }
# GRADE_CHANGES = {
#     "CB-Q05-006": ("1", "2"),
#     "CB-Q05-007": ("1", "2"),
#     "CB-Q05-009": ("1", "2"),
#     "CB-Q05-014": ("1", "2"),
# }
# GRADE_CHANGES = {
#     "CB-Q06-004": ("1", "2"),
#     "CB-Q06-006": ("2", "1"),
#     "CB-Q06-009": ("2", "1"),
# }
# GRADE_CHANGES = {
#     "CB-Q07-004": ("2", "1"),
#     "CB-Q07-006": ("1", "2"),
#     "CB-Q07-014": ("1", "2"),
#     "CB-Q07-015": ("2", "1"),
#     "CB-Q07-017": ("1", "0"),
#     "CB-Q07-018": ("1", "0"),
# }
# GRADE_CHANGES = {
#     "CB-Q08-011": ("2", "1"),
#     "CB-Q08-013": ("1", "2"),
#     "CB-Q08-017": ("2", "1"),
#     "CB-Q08-019": ("2", "1"),
# }
GRADE_CHANGES = {
    "CB-Q09-002": ("2", "1"),
    "CB-Q09-014": ("2", "1"),
}

EXPECTED_COLUMNS = 12


def update_grades(path: Path) -> None:
    original = path.read_bytes()
    text = original.decode("utf-8")
    lines = text.splitlines(keepends=True)

    if not lines:
        raise ValueError("The TSV file is empty.")

    # Detect whether the file contains a header.
    first_content = lines[0].rstrip("\r\n")
    first_fields = first_content.split("\t")

    has_header = first_fields[-1] == "relevance_grade"

    if has_header:
        if len(first_fields) != EXPECTED_COLUMNS:
            raise ValueError(
                f"Header has {len(first_fields)} columns; "
                f"expected {EXPECTED_COLUMNS}."
            )
        data_start = 1
    else:
        data_start = 0

    found = set()
    updated_lines = []

    # Preserve the header, if present.
    updated_lines.extend(lines[:data_start])

    # Validate and process every data row.
    for line_number, line in enumerate(lines[data_start:], start=data_start + 1):
        content = line.rstrip("\r\n")
        ending = line[len(content):]

        if not content:
            updated_lines.append(line)
            continue

        fields = content.split("\t")

        if len(fields) != EXPECTED_COLUMNS:
            raise ValueError(
                f"Line {line_number}: expected {EXPECTED_COLUMNS} columns, "
                f"found {len(fields)}. No changes written."
            )

        assessment_id = fields[0]
        old_grade = fields[-1]

        if old_grade not in {"0", "1", "2"}:
            raise ValueError(
                f"{assessment_id}: invalid relevance grade "
                f"{old_grade!r}. No changes written."
            )

        if assessment_id not in GRADE_CHANGES:
            updated_lines.append(line)
            continue

        if assessment_id in found:
            raise ValueError(
                f"Duplicate assessment ID: {assessment_id}. "
                "No changes written."
            )

        expected_old, new_grade = GRADE_CHANGES[assessment_id]

        if old_grade != expected_old:
            raise ValueError(
                f"{assessment_id}: expected grade {expected_old}, "
                f"but found {old_grade}. No changes written."
            )

        fields[-1] = new_grade
        updated_lines.append("\t".join(fields) + ending)
        found.add(assessment_id)

    missing = set(GRADE_CHANGES) - found

    if missing:
        raise ValueError(
            "Assessment IDs not found: " + ", ".join(sorted(missing))
        )

    # Check for an existing backup before writing anything.
    backup = path.with_suffix(path.suffix + ".bak")

    if backup.exists():
        raise FileExistsError(
            f"Backup already exists: {backup}. "
            "Move or rename it before proceeding."
        )

    updated_text = "".join(updated_lines)

    # Preserve the original file before replacing it.
    with backup.open("xb") as backup_file:
        backup_file.write(original)

    path.write_bytes(updated_text.encode("utf-8"))

    print(f"Updated {len(found)} relevance grades.")
    print(f"Updated file: {path}")
    print(f"Original backup: {backup}")

    for assessment_id, (_, new_grade) in GRADE_CHANGES.items():
        print(f"  {assessment_id}: {new_grade}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tsv_file", type=Path)
    args = parser.parse_args()

    try:
        update_grades(args.tsv_file)
    except (ValueError, OSError, UnicodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
