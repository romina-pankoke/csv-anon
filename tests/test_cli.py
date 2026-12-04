import csv
from pathlib import Path

import pytest

from anonymisierungstool.cli import main


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def read(path: Path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f, delimiter=delimiter))


@pytest.fixture
def sample(tmp_path):
    return write(
        tmp_path / "meeting.csv",
        "Name,Email,Statement,Date\n"
        "Anna Müller,anna@example.org,\"Hello, everyone\",2026-01-02\n"
        "Ben Koch,ben@example.org,Agreed,2026-01-03\n",
    )


def test_removes_columns_and_links_ids(sample):
    assert main([str(sample), "-c", "Name", "Email"]) == 0
    out = read(sample.with_name("meeting_anonymized.csv"))
    orig = read(sample)

    assert out[0] == ["anon_id", "Statement", "Date"]
    assert orig[0] == ["anon_id", "Name", "Email", "Statement", "Date"]
    # same IDs, same order, unique
    assert [r[0] for r in out[1:]] == [r[0] for r in orig[1:]]
    assert len({r[0] for r in out[1:]}) == 2
    # no removed value leaks into the anonymized file
    text = sample.with_name("meeting_anonymized.csv").read_text(encoding="utf-8")
    for secret in ("Anna", "Müller", "anna@example.org", "Ben Koch", "ben@example.org"):
        assert secret not in text
    # quoted comma survives
    assert out[1][1] == "Hello, everyone"


def test_backup_is_exact_copy(sample):
    before = sample.read_bytes()
    main([str(sample), "-c", "Name"])
    assert sample.with_name("meeting.csv.bak").read_bytes() == before


def test_no_backup_and_keep_original(sample):
    before = sample.read_bytes()
    main([str(sample), "-c", "Name", "--keep-original"])
    assert sample.read_bytes() == before
    assert not sample.with_name("meeting.csv.bak").exists()


def test_missing_column_changes_nothing(sample, capsys):
    before = sample.read_bytes()
    assert main([str(sample), "-c", "Phone"]) == 1
    err = capsys.readouterr().err
    assert "Phone" in err and "Available columns" in err
    assert "anna@example.org" not in err
    assert sample.read_bytes() == before
    assert not sample.with_name("meeting_anonymized.csv").exists()


def test_refuses_to_overwrite_output(sample):
    main([str(sample), "-c", "Name"])
    assert main([str(sample), "-c", "Name"]) == 1
    assert main([str(sample), "-c", "Name", "--force"]) == 0


def test_rerun_reuses_existing_ids(sample):
    main([str(sample), "-c", "Name"])
    ids_first = [r[0] for r in read(sample)[1:]]
    main([str(sample), "-c", "Email", "-o", str(sample.with_name("second.csv"))])
    assert [r[0] for r in read(sample)[1:]] == ids_first
    assert [r[0] for r in read(sample.with_name("second.csv"))[1:]] == ids_first


def test_semicolon_and_ignore_case(tmp_path):
    f = write(tmp_path / "de.csv", "Name;E-Mail;Aussage\nAnna;a@x.de;Ja\n")
    assert main([str(f), "-c", "name", "e-mail", "-i"]) == 0
    out = read(tmp_path / "de_anonymized.csv", delimiter=";")
    assert out[0] == ["anon_id", "Aussage"]
    assert out[1][1] == "Ja"


def test_cannot_remove_id_column(sample):
    assert main([str(sample), "-c", "anon_id"]) == 1


def test_joining_back_restores_original(sample):
    main([str(sample), "-c", "Name", "Email"])
    orig = read(sample)
    anon = read(sample.with_name("meeting_anonymized.csv"))
    by_id = {r[0]: r for r in orig[1:]}
    for row in anon[1:]:
        full = by_id[row[0]]
        assert full[3:] == row[1:]
