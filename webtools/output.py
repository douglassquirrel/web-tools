"""What the commands share about output: closed early, not showable, or stopped with Ctrl-C."""

import contextlib
import json
import os
import re
import signal
import sys

EXIT_STOPPED = 130
EXIT_NOT_WRITTEN = 74  # as other programs have it, for a fault in reading or writing
EXIT_CLOSED = 141  # what a shell reports for a program stopped by a closed pipe
# Control characters (ESC begins a command to it), what else ends a line, and what turns the direction
# of the writing.
ACTS_ON_A_TERMINAL = re.compile("[\0-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]")


def run(main):
    """A command's exit code; its output may go to a pipe closed early, or to a limited terminal."""
    if sys.stdout is not None:  # None when it was closed before the command began
        sys.stdout.reconfigure(errors="replace")
    if sys.stderr is None:  # print would send its messages to the output instead
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115 -- open for as long as the command runs
    try:
        code = main()
        if sys.stdout is not None:
            sys.stdout.flush()
        return code
    except KeyboardInterrupt:  # at a moment the command has nothing to say of
        return EXIT_STOPPED
    except BrokenPipeError:
        _write_nowhere(sys.stdout, sys.stderr)
        return EXIT_CLOSED
    except OSError as problem:  # a full disk, say, or a folder gone: what no command foresaw
        _write_nowhere(sys.stdout)
        name = os.path.basename(sys.argv[0])
        where = f" ({problem.filename})" if problem.filename else ""
        why = problem.strerror or problem
        print(f"{name}: could not read or write{where}: {why}.", file=sys.stderr)
        return EXIT_NOT_WRITTEN


def _write_nowhere(*streams):
    """Python writes out what is left as it ends, and would complain of the same fault again."""
    nowhere = os.open(os.devnull, os.O_WRONLY)
    for stream in filter(None, streams):
        os.dup2(nowhere, stream.fileno())


def showable(text):
    """Text for one line of output, with U+FFFD for what could do something to a terminal."""
    return ACTS_ON_A_TERMINAL.sub("\ufffd", text)


def print_json(data):
    """One JSON object, as written, or all in ASCII where the terminal cannot show it."""
    text = json.dumps(data, ensure_ascii=False)
    try:
        text.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(data)
    # What JSON leaves as it is of them; the value stays the same.
    print(ACTS_ON_A_TERMINAL.sub(lambda found: f"\\u{ord(found.group()):04x}", text))


@contextlib.contextmanager
def held_ctrl_c(done=""):
    """Ctrl-C while inside takes effect at the end, so that what is being written is whole.

    done: what to say then, of what was written. If it could not be written, that is said instead.
    """
    held = []
    before = signal.signal(signal.SIGINT, lambda *_: held.append(True))
    try:
        yield
    except Exception as problem:
        if held:
            raise KeyboardInterrupt(f"; {str(problem).rstrip('.')}") from None
        raise
    finally:
        signal.signal(signal.SIGINT, before)
    if held:
        raise KeyboardInterrupt(done)
