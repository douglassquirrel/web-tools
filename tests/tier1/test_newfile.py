"""A new file: what an unsure disk answers."""

import pytest

from webtools import newfile


def unsure(monkeypatch, done):
    def put_if_free(ready, path):
        raise newfile.NotPut("p is put, but ", OSError(5, "Input/output error"), [], done=done)

    monkeypatch.setattr(newfile, "put_if_free", put_if_free)


def test_a_file_that_is_there_though_the_disk_did_not_confirm_it_is_no_failure(
    tmp_path, monkeypatch
):
    unsure(monkeypatch, done=True)
    newfile.write_new(str(tmp_path / "p"), b"words")
    assert list(tmp_path.iterdir()) == []  # the stand-in put nothing, and no part is left


def test_a_file_that_could_not_be_put_is_a_failure(tmp_path, monkeypatch):
    unsure(monkeypatch, done=False)
    with pytest.raises(OSError, match="Input/output error"):
        newfile.write_new(str(tmp_path / "p"), b"words")
