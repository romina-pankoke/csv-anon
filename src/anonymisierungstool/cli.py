"""Command-line interface for the anonymization tool."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .core import AnonymizationError, anonymize, deanonymize


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="anonymize",
        description=(
            "Remove personal-data columns from a CSV file. Every row gets a unique ID, "
            "which is written both into the original file and into the anonymized copy, "
            "so the two can be joined again later."
        ),
    )
    p.add_argument("csv_file", type=Path, help="CSV file to anonymize.")
    p.add_argument(
        "-c", "--columns", nargs="+", action="extend", required=True, metavar="NAME",
        help="Column name(s) to remove. Repeat or list several: -c Name Email -c Phone",
    )
    p.add_argument("-o", "--output", type=Path,
                   help="Anonymized output file (default: <name>_anonymized.csv next to the input).")
    p.add_argument("--id-column", default="anon_id",
                   help="Name of the ID column added to both files (default: anon_id).")
    p.add_argument("--no-backup", action="store_true",
                   help="Do not keep a <file>.bak copy before adding IDs to the original.")
    p.add_argument("--keep-original", action="store_true",
                   help="Leave the original file untouched (IDs then exist only in the output, "
                        "so the files cannot be joined later).")
    p.add_argument("-f", "--force", action="store_true",
                   help="Overwrite an existing output or backup file.")
    p.add_argument("-d", "--delimiter",
                   help="Field separator, e.g. ',' or ';' or 'tab' (default: auto-detect).")
    p.add_argument("-e", "--encoding", default="utf-8-sig",
                   help="File encoding (default: utf-8-sig, which also reads Excel's UTF-8).")
    p.add_argument("-i", "--ignore-case", action="store_true",
                   help="Match column names case-insensitively.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = anonymize(
            input_path=args.csv_file,
            columns=args.columns,
            output_path=args.output,
            id_column=args.id_column,
            backup=not args.no_backup,
            update_original=not args.keep_original,
            force=args.force,
            encoding=args.encoding,
            delimiter=args.delimiter,
            ignore_case=args.ignore_case,
        )
    except AnonymizationError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: could not read {args.csv_file} as {args.encoding}. "
              "Try --encoding cp1252 or --encoding latin-1.", file=sys.stderr)
        return 1

    print(f"Removed columns: {', '.join(result.removed_columns)}")
    print(f"Rows: {result.row_count}")
    print(f"Anonymized file: {result.output_path}")
    if args.keep_original:
        print("Original file left unchanged (--keep-original).")
    elif result.new_ids:
        print(f"Added {result.new_ids} ID(s) in column '{args.id_column}' to {result.original_path}")
        if result.backup_path:
            print(f"Backup of the original: {result.backup_path}")
    else:
        print(f"Original already had IDs in '{args.id_column}'; it was not changed.")
    return 0


def build_deanonymize_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="deanonymize",
        description=(
            "Join an anonymized CSV back to its original using the shared ID column, "
            "restoring the removed columns."
        ),
    )
    p.add_argument("anonymized_file", type=Path, help="The *_anonymized.csv file.")
    p.add_argument("original_file", type=Path, help="The original CSV (with the ID column added by anonymize).")
    p.add_argument("-o", "--output", type=Path,
                   help="Output file (default: <name>_deanonymized.csv next to the anonymized file).")
    p.add_argument("--id-column", default="anon_id", help="Name of the ID column (default: anon_id).")
    p.add_argument("--skip-missing", action="store_true",
                   help="Leave out rows whose ID is not in the original instead of stopping.")
    p.add_argument("-f", "--force", action="store_true", help="Overwrite an existing output file.")
    p.add_argument("-d", "--delimiter", help="Field separator (default: auto-detect).")
    p.add_argument("-e", "--encoding", default="utf-8-sig", help="File encoding (default: utf-8-sig).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main_deanonymize(argv: Optional[List[str]] = None) -> int:
    args = build_deanonymize_parser().parse_args(argv)
    try:
        result = deanonymize(
            anonymized_path=args.anonymized_file,
            original_path=args.original_file,
            output_path=args.output,
            id_column=args.id_column,
            skip_missing=args.skip_missing,
            force=args.force,
            encoding=args.encoding,
            delimiter=args.delimiter,
        )
    except AnonymizationError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: could not read the files as {args.encoding}. Try --encoding cp1252.", file=sys.stderr)
        return 1

    print(f"Restored columns: {', '.join(result.restored_columns) or '(none)'}")
    print(f"Rows: {result.row_count}")
    if result.missing_ids:
        print(f"Skipped {result.missing_ids} row(s) with no match in the original.")
    print(f"De-anonymized file: {result.output_path}")
    print("Note: this file contains personal data again.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
