"""What the commands share about output: closed early, not showable, or stopped with Ctrl-C."""

import contextlib
import json
import os
import signal
import sys

EXIT_STOPPED = 130
EXIT_CLOSED = 141  # what a shell reports for a program stopped by a closed pipe


def run(main):
    """A command's exit code; its output may go to a pipe closed early, or to a limited terminal."""
    if sys.stdout is not None:  # None when it was closed before the command began
        sys.stdout.reconfigure(errors="replace")
    try:
        code = main()
        if sys.stdout is not None:
            sys.stdout.flush()
        return code
    except KeyboardInterrupt:  # at a moment the command has nothing to say of
        return EXIT_STOPPED
    except BrokenPipeError:
        # Python writes out what is left as it ends, and would complain of the closed pipe again.
        nowhere = os.open(os.devnull, os.O_WRONLY)
        for stream in filter(None, (sys.stdout, sys.stderr)):
            os.dup2(nowhere, stream.fileno())
        return EXIT_CLOSED


def print_json(data):
    """One JSON object, as written, or all in ASCII where the terminal cannot show it."""
    text = json.dumps(data, ensure_ascii=False)
    try:
        text.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(data)
    print(text)


@contextlib.contextmanager
def held_ctrl_c():
    """Ctrl-C while inside takes effect at the end, so that what is being written is whole."""
    held = []
    before = signal.signal(signal.SIGINT, lambda *_: held.append(True))
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)
    if held:
        raise KeyboardInterrupt
