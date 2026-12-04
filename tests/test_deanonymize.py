import csv
from pathlib import Path

from anonymisierungstool.cli import main, main_deanonymize


def read(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def make(tmp_path):
    src = tmp_path / "meeting.csv"
    src.write_text(
        "Name,Email,Statement\nAnna,anna@x.org,\"Hi, all\"\nBen,ben@x.org,Agreed\n",
        encoding="utf-8",
    )
    assert main([str(src), "-c", "Name", "Email"]) == 0
    return src, tmp_path / "meeting_anonymized.csv"


def test_roundtrip_restores_original(tmp_path):
    src, anon = make(tmp_path)
    assert main_deanonymize([str(anon), str(src)]) == 0
    out = read(tmp_path / "meeting_deanonymized.csv")
    assert out == read(src)


def test_keeps_edits_and_new_columns_from_anonymized(tmp_path):
    src, anon = make(tmp_path)
    rows = read(anon)
    rows[0].append("Code")
    rows[1].append("greeting")
    rows[2].append("agreement")
    rows = [rows[0], rows[2], rows[1]]  # reorder, and edit a statement
    rows[1][1] = "Agreed (edited)"
    with anon.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)

    assert main_deanonymize([str(anon), str(src), "-o", str(tmp_path / "out.csv")]) == 0
    out = read(tmp_path / "out.csv")
    assert out[0] == ["anon_id", "Name", "Email", "Statement", "Code"]
    assert out[1][1:] == ["Ben", "ben@x.org", "Agreed (edited)", "agreement"]
    assert out[2][1:] == ["Anna", "anna@x.org", "Hi, all", "greeting"]


def test_missing_ids_stop_unless_skipped(tmp_path, capsys):
    src, anon = make(tmp_path)
    rows = read(anon)
    rows[1][0] = "unknown"
    with anon.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)

    assert main_deanonymize([str(anon), str(src)]) == 1
    assert not (tmp_path / "meeting_deanonymized.csv").exists()
    assert main_deanonymize([str(anon), str(src), "--skip-missing"]) == 0
    assert len(read(tmp_path / "meeting_deanonymized.csv")) == 2


def test_original_without_ids_is_rejected(tmp_path):
    src, anon = make(tmp_path)
    backup = tmp_path / "meeting.csv.bak"
    assert main_deanonymize([str(anon), str(backup)]) == 1


def test_refuses_to_overwrite(tmp_path):
    src, anon = make(tmp_path)
    assert main_deanonymize([str(anon), str(src)]) == 0
    assert main_deanonymize([str(anon), str(src)]) == 1
    assert main_deanonymize([str(anon), str(src), "--force"]) == 0
