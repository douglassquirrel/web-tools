"""output: a command's exit code when its output is closed, and JSON for a limited terminal."""

import contextlib
import io
import json
import sys

import pytest

from webtools import output


@contextlib.contextmanager
def own_streams(monkeypatch, folder):
    """Real files as the standard output and error, for a test to redirect.

    Entered in the test itself: pytest puts its own back between a fixture and its test.
    """
    with (
        monkeypatch.context() as patch,
        (folder / "out").open("w") as out,
        (folder / "err").open("w") as err,
    ):
        patch.setattr(sys, "stdout", out)
        patch.setattr(sys, "stderr", err)
        yield patch


def closed():
    raise BrokenPipeError


def stopped():
    raise KeyboardInterrupt


def test_a_commands_own_exit_code_is_given(monkeypatch, tmp_path):
    with own_streams(monkeypatch, tmp_path):
        code = output.run(lambda: 7)
    assert code == 7


def test_a_closed_output_is_141_and_nothing_more_is_written(monkeypatch, tmp_path):
    with own_streams(monkeypatch, tmp_path):
        code = output.run(closed)
        print("left over", flush=True)
        print("a complaint", file=sys.stderr, flush=True)
    assert code == 141
    assert (tmp_path / "out").read_text() == (tmp_path / "err").read_text() == ""


def test_a_closed_output_with_no_standard_error_is_141_too(monkeypatch, tmp_path):
    with own_streams(monkeypatch, tmp_path) as patch:
        patch.setattr(sys, "stderr", None)
        code = output.run(closed)
    assert code == 141


def test_ctrl_c_at_any_other_moment_is_130(monkeypatch, tmp_path):
    with own_streams(monkeypatch, tmp_path):
        code = output.run(stopped)
    assert code == 130


def test_a_command_with_no_output_at_all_still_runs(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", None)
        code = output.run(lambda: 0)
    assert code == 0


@pytest.mark.parametrize(
    ("encoding", "written"), [("ascii", '{"a": "\\u00e9"}\n'), ("utf-8", '{"a": "é"}\n')]
)
def test_json_is_escaped_only_where_it_cannot_be_shown(monkeypatch, encoding, written):
    stream = io.TextIOWrapper(io.BytesIO(), encoding=encoding, write_through=True)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        output.print_json({"a": "é"})
    assert stream.buffer.getvalue().decode(encoding) == written
    assert json.loads(written) == {"a": "é"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_output_that_cannot_be_written_is_said_plainly(monkeypatch, tmp_path):
    def full():
        raise OSError(28, "No space left on device")

    with own_streams(monkeypatch, tmp_path) as patch:
        patch.setattr(sys, "argv", ["/somewhere/page-text"])
        code = output.run(full)
    assert code == 74
    message = "page-text: the output could not be written: No space left on device.\n"
    assert (tmp_path / "err").read_text() == message


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_messages_do_not_go_to_the_output_when_standard_error_is_closed(monkeypatch, tmp_path):
    with own_streams(monkeypatch, tmp_path) as patch:
        patch.setattr(sys, "stderr", None)
        output.run(lambda: print("a message", file=sys.stderr))
    assert (tmp_path / "out").read_text() == ""
