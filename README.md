# Anonymisierungstool

Removes personal-data columns from a CSV file. Each row gets a unique ID that is
written into **both** the original file and the anonymized copy, so the two can be
joined back together later (de-anonymization).

hallo

No third-party dependencies; Python 3.9 or newer.

## Install

```bash
cd anonymisierungstool
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Without installing you can also run `python -m anonymisierungstool` from the `src` folder.

## Usage

```bash
anonymize meeting.csv -c Name Email
anonymize meeting.csv -c Name -c "E-Mail" -o meeting_clean.csv
```

What happens:

1. `meeting_anonymized.csv` is written: an `anon_id` column plus every column **except** the removed ones.
2. A backup `meeting.csv.bak` is kept (an exact copy of the original as it was).
3. `meeting.csv` is rewritten with the `anon_id` column added as the first column.

If something goes wrong (for example a column name doesn't exist), nothing is
written and the original stays untouched. Files are written via a temp file and
swapped in, so a crash never leaves a half-written file.

Running the tool again on a file that already has `anon_id` reuses those IDs, so
you can create several anonymized versions that all link to the same original.

### Options

| Option | Meaning |
|---|---|
| `-c, --columns NAME ...` | Columns to remove (required; repeatable) |
| `-o, --output FILE` | Output path (default `<name>_anonymized.csv`) |
| `--id-column NAME` | Name of the ID column (default `anon_id`) |
| `--no-backup` | Don't keep `<file>.bak` |
| `--keep-original` | Don't modify the original (IDs then can't be joined back) |
| `-f, --force` | Overwrite an existing output/backup |
| `-d, --delimiter` | `,` `;` `tab` … (default: auto-detect) |
| `-e, --encoding` | Default `utf-8-sig`; try `cp1252` for older Excel exports |
| `-i, --ignore-case` | Match column names case-insensitively |

## Joining back together (de-anonymize)

```bash
deanonymize meeting_anonymized.csv meeting.csv
```

This writes `meeting_deanonymized.csv`: the removed columns are put back, using
`anon_id` to match each row to its original.

* Columns are in the original order. Rows are in the anonymized file's order.
* If you edited the anonymized file (changed values, added columns such as codes
  or notes), those edits are kept, and new columns are added at the end.
* If a row's ID is not in the original, the command stops. Use `--skip-missing`
  to leave such rows out. The original must be the file that has `anon_id`
  (not the `.bak` backup).
* Options: `-o FILE`, `--id-column`, `-f/--force`, `-d/--delimiter`, `-e/--encoding`.

The result contains personal data again, so store it accordingly.

## Privacy notes

* IDs are random (UUID4), not derived from the data, so they reveal nothing about the person.
* Error messages only show column names, never cell contents.
* The original file and its `.bak` still contain all personal data. Keep them apart
  from the anonymized file and delete the backup once you no longer need it.
* This tool removes whole columns only. Names mentioned **inside** free-text
  columns (e.g. a transcript line "Anna said…") are not detected.

## Tests

```bash
pytest
```
