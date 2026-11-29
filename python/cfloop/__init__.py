"""Run `asyncio` coroutines on macOS `CFRunLoop` alongside Carbon events and main-queue work.

`cfloop` runs a stock `asyncio.SelectorEventLoop` whose selector pumps Carbon events during every idle wait on macOS. While `asyncio` is idle, Carbon events, `CFRunLoop` timers, and main-queue callbacks dispatch on the same thread. `run` raises `RuntimeError` if called off the main thread.

```python
import asyncio

async def main():
    await asyncio.sleep(1)

run(main())
asyncio.run(main(), loop_factory=new_event_loop)
```
"""
# - title: Python API

import asyncio, selectors, threading

from . import _core
from ._core import __version__

__all__ = ["__version__", "run", "new_event_loop", "pump", "post_wake", "call_later", "run_app", "quit_app"]


"""## Running asyncio on CFRunLoop

Use `run` as a drop-in replacement for `asyncio.run` on the main thread, or pass `new_event_loop` as `loop_factory` to `asyncio.run` or `asyncio.Runner`.
"""


def run(
    coro,            # Coroutine to execute on the main thread
    debug: bool = None, # Passed to `asyncio.Runner` (`True` enables slow-callback warnings)
):
    "Run `coro` like `asyncio.run` while pumping Carbon events and main-queue work on the main thread."
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('cfloop.run must own the main thread: Carbon events and main-queue work only dispatch there')
    with asyncio.Runner(loop_factory=new_event_loop, debug=debug) as r: return r.run(coro)


def new_event_loop() -> asyncio.SelectorEventLoop: # SelectorEventLoop backed by a Carbon-pumping selector
    "Create an `asyncio.SelectorEventLoop` on a Carbon-pumping selector for use as a `loop_factory`."
    return asyncio.SelectorEventLoop(_CarbonSelector())


"""## Carbon and run-loop primitives

Low-level PyO3 bindings for callers integrating custom event loops or native macOS callbacks directly.
"""

from ._core import pump, post_wake, call_later, run_app, quit_app


class _CarbonSelector(selectors.KqueueSelector):
    "A `KqueueSelector` whose blocking wait is the Carbon pump; an `FdWatch` on the kqueue fd wakes the pump when any registered fd is ready."
    def __init__(self):
        super().__init__()
        self._watch = _core.FdWatch(self._selector.fileno())

    def select(self, timeout=None):
        ready = super().select(0)
        if ready or timeout == 0: _core.pump(0.0)  # never starve Carbon under fd load
        else:
            _core.pump(-1.0 if timeout is None else timeout)  # kEventDurationForever is -1
            ready = super().select(0)
        return ready

    def close(self):
        self._watch.invalidate()
        super().close()
