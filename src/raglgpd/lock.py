"""One evaluation at a time."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager

from raglgpd.config import CACHE_DIR


@contextmanager
def exclusive() -> Iterator[None]:
    """Fail at once when another evaluation is running.

    Two runs would append the same answers twice and overwrite each other's caches. The system
    releases the lock when the process ends, so a crash never leaves it behind.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with (CACHE_DIR / "evaluation.lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("another evaluation is running") from error
        yield
