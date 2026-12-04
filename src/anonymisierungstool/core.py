"""Core logic: read a CSV, give every row a stable ID, drop sensitive columns."""

from __future__ import annotations

import csv
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence


class AnonymizationError(Exception):
    """Raised for user-facing errors. Messages never contain cell values."""


@dataclass
class Result:
    output_path: Path
    original_path: Path
    backup_path: Optional[Path]
    removed_columns: List[str]
    row_count: int
    new_ids: int


def detect_dialect(sample: str, delimiter: Optional[str]) -> type[csv.Dialect] | csv.Dialect:
    """Use the given delimiter, or sniff one of , ; TAB | from the sample."""
    if delimiter:
        class _Dialect(csv.excel):
            pass

        _Dialect.delimiter = "\t" if delimiter in ("\\t", "tab", "TAB") else delimiter
        return _Dialect
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        return csv.excel


def read_csv(path: Path, encoding: str, delimiter: Optional[str]):
    with path.open("r", encoding=encoding, newline="") as f:
        sample = f.read(64 * 1024)
        f.seek(0)
        dialect = detect_dialect(sample, delimiter)
        reader = csv.reader(f, dialect)
        try:
            header = next(reader)
        except StopIteration:
            raise AnonymizationError(f"{path} is empty (no header row).")
        rows = [row for row in reader if row]
    return header, rows, dialect


def resolve_columns(header: Sequence[str], requested: Iterable[str], ignore_case: bool) -> List[int]:
    """Map requested column names to indices; fail if any is missing."""
    normalized = [h.strip() for h in header]
    indices: List[int] = []
    missing: List[str] = []
    for name in requested:
        target = name.strip()
        if ignore_case:
            matches = [i for i, h in enumerate(normalized) if h.casefold() == target.casefold()]
        else:
            matches = [i for i, h in enumerate(normalized) if h == target]
        if not matches:
            missing.append(name)
        for i in matches:
            if i not in indices:
                indices.append(i)
    if missing:
        available = ", ".join(repr(h) for h in normalized)
        raise AnonymizationError(
            "Column(s) not found: " + ", ".join(repr(m) for m in missing)
            + f". Available columns: {available}"
        )
    return indices


def write_csv_atomic(path: Path, header, rows, dialect, encoding: str) -> None:
    """Write to a temp file in the same folder, then swap it in.

    A crash midway never leaves a half-written file behind.
    """
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as f:
            writer = csv.writer(f, dialect)
            writer.writerow(header)
            writer.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def anonymize(
    input_path: Path,
    columns: Sequence[str],
    output_path: Optional[Path] = None,
    id_column: str = "anon_id",
    backup: bool = True,
    update_original: bool = True,
    force: bool = False,
    encoding: str = "utf-8-sig",
    delimiter: Optional[str] = None,
    ignore_case: bool = False,
) -> Result:
    input_path = Path(input_path)
    if not input_path.is_file():
        raise AnonymizationError(f"Input file not found: {input_path}")
    if not columns:
        raise AnonymizationError("Give at least one column to remove.")

    if output_path is None:
        output_path = input_path.with_name(f"{input_path.stem}_anonymized{input_path.suffix or '.csv'}")
    output_path = Path(output_path)
    if output_path.resolve() == input_path.resolve():
        raise AnonymizationError("The output file must be different from the input file.")
    if output_path.exists() and not force:
        raise AnonymizationError(f"{output_path} already exists. Use --force to overwrite it.")

    header, rows, dialect = read_csv(input_path, encoding, delimiter)
    width = len(header)

    if id_column in columns:
        raise AnonymizationError(f"The ID column {id_column!r} cannot also be removed.")

    # Reuse an existing ID column so re-running keeps the same IDs.
    stripped = [h.strip() for h in header]
    new_ids = 0
    if id_column in stripped:
        id_idx = stripped.index(id_column)
        seen = set()
        for row in rows:
            row.extend([""] * (width - len(row)))
            if not row[id_idx]:
                row[id_idx] = uuid.uuid4().hex
                new_ids += 1
            if row[id_idx] in seen:
                raise AnonymizationError(
                    f"The ID column {id_column!r} contains duplicate IDs; rows cannot be linked reliably."
                )
            seen.add(row[id_idx])
        keyed_header = list(header)
        keyed_rows = rows
    else:
        keyed_header = [id_column] + list(header)
        keyed_rows = []
        for row in rows:
            row = row + [""] * (width - len(row))
            keyed_rows.append([uuid.uuid4().hex] + row)
            new_ids += 1
        id_idx = 0

    drop = resolve_columns(keyed_header, columns, ignore_case)
    if id_idx in drop:
        raise AnonymizationError(f"The ID column {id_column!r} cannot also be removed.")
    keep = [i for i in range(len(keyed_header)) if i not in drop]
    removed = [keyed_header[i].strip() for i in drop]

    anon_header = [keyed_header[i] for i in keep]
    anon_rows = [[row[i] if i < len(row) else "" for i in keep] for row in keyed_rows]

    # 1. Anonymized file first: if this fails, the original is untouched.
    write_csv_atomic(output_path, anon_header, anon_rows, dialect, encoding)

    # 2. Then the original, with its ID column (only if something changed).
    backup_path = None
    if update_original and new_ids:
        if backup:
            backup_path = input_path.with_name(f"{input_path.name}.bak")
            if backup_path.exists() and not force:
                raise AnonymizationError(
                    f"Backup {backup_path} already exists. Move it away or use --force."
                )
            shutil.copy2(input_path, backup_path)
        write_csv_atomic(input_path, keyed_header, keyed_rows, dialect, encoding)

    return Result(
        output_path=output_path,
        original_path=input_path,
        backup_path=backup_path,
        removed_columns=removed,
        row_count=len(keyed_rows),
        new_ids=new_ids,
    )


@dataclass
class MergeResult:
    output_path: Path
    row_count: int
    restored_columns: List[str]
    missing_ids: int


def deanonymize(
    anonymized_path: Path,
    original_path: Path,
    output_path: Optional[Path] = None,
    id_column: str = "anon_id",
    skip_missing: bool = False,
    force: bool = False,
    encoding: str = "utf-8-sig",
    delimiter: Optional[str] = None,
) -> MergeResult:
    """Join an anonymized file back to its original via the shared ID column.

    Columns follow the original's order. For columns present in both files the
    anonymized file's values win (so edits or coding done on the anonymized data
    are kept); columns added to the anonymized file afterwards are appended.
    Rows follow the anonymized file's order.
    """
    anonymized_path, original_path = Path(anonymized_path), Path(original_path)
    for p in (anonymized_path, original_path):
        if not p.is_file():
            raise AnonymizationError(f"File not found: {p}")

    if output_path is None:
        stem = anonymized_path.stem
        if stem.endswith("_anonymized"):
            stem = stem[: -len("_anonymized")]
        output_path = anonymized_path.with_name(f"{stem}_deanonymized{anonymized_path.suffix or '.csv'}")
    output_path = Path(output_path)
    if output_path.resolve() in (anonymized_path.resolve(), original_path.resolve()):
        raise AnonymizationError("The output file must be different from both input files.")
    if output_path.exists() and not force:
        raise AnonymizationError(f"{output_path} already exists. Use --force to overwrite it.")

    a_header, a_rows, dialect = read_csv(anonymized_path, encoding, delimiter)
    o_header, o_rows, _ = read_csv(original_path, encoding, delimiter)
    a_names = [h.strip() for h in a_header]
    o_names = [h.strip() for h in o_header]

    for names, p in ((a_names, anonymized_path), (o_names, original_path)):
        if id_column not in names:
            raise AnonymizationError(
                f"{p} has no {id_column!r} column. Was it created or updated by the anonymize command?"
            )
    a_id, o_id = a_names.index(id_column), o_names.index(id_column)

    originals = {}
    for row in o_rows:
        key = row[o_id] if o_id < len(row) else ""
        if key in originals:
            raise AnonymizationError(f"{original_path} contains duplicate IDs; cannot join reliably.")
        originals[key] = row

    out_header = list(o_header) + [a_header[i] for i, n in enumerate(a_names) if n not in o_names]
    restored = [n for n in o_names if n not in a_names]

    def cell(row, i):
        return row[i] if i < len(row) else ""

    out_rows, missing = [], 0
    for row in a_rows:
        orig = originals.get(cell(row, a_id))
        if orig is None:
            missing += 1
            continue
        merged = []
        for name in o_names:
            if name in a_names:
                merged.append(cell(row, a_names.index(name)))
            else:
                merged.append(cell(orig, o_names.index(name)))
        merged += [cell(row, i) for i, n in enumerate(a_names) if n not in o_names]
        out_rows.append(merged)

    if missing and not skip_missing:
        raise AnonymizationError(
            f"{missing} row(s) in {anonymized_path} have an ID that is not in {original_path}. "
            "Check that you picked the matching original, or use --skip-missing to leave those rows out."
        )

    write_csv_atomic(output_path, out_header, out_rows, dialect, encoding)
    return MergeResult(output_path, len(out_rows), restored, missing)
