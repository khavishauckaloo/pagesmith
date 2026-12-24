"""One Pagesmith at a time may change things, so the window and the command line never overwrite each other."""
import fcntl
from pathlib import Path


class InUse(RuntimeError):
    pass


def lock(folder: Path):
    """Returns an open file holding the lock. Close it, or let the program end, to release it."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    handle = open(Path(folder) / "lock", "a", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise InUse("Pagesmith is already running (its window, or a command in another terminal). "
                    "Close it first.") from None
    return handle
