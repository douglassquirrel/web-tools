"""A new file written whole, or not at all, and never over another."""

import contextlib
import os

from webtools.whole import NotPut, held_back, put_if_free


def write_new(path, data):
    """Write a new file: it has its name only once it is whole, however the command is stopped.

    FileExistsError if the name is taken, another OSError if it cannot be written; then nothing
    is left. A kill, or the machine going down, can leave a hidden .web-tools-part-... beside it.
    """
    # A name of its own, not one made from path's, which may be as long as the disk allows.
    ready = os.path.join(os.path.dirname(path), f".web-tools-part-{os.urandom(8).hex()}")
    with held_back():
        try:
            with open(ready, "xb") as handle:
                handle.write(data)
            put_if_free(ready, path)
        except NotPut as problem:
            if not problem.done:  # done: it is there, and only the disk's last word is wanting
                raise
        finally:
            with contextlib.suppress(OSError):
                os.remove(ready)
