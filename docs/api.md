---
title: Python API
description: Run asyncio coroutines on macOS CFRunLoop alongside Carbon events and main-queue work
module: cfloop
---

`cfloop` runs a standard `asyncio.SelectorEventLoop` whose selector waits inside a Carbon event pump on macOS. While `asyncio` is idle, Carbon events, CFRunLoop timers, and main-queue callbacks dispatch on the same thread.

The example below uses `asyncio` from the standard library:

```python
import asyncio
```

## Running asyncio on CFRunLoop

Use `run` as a drop-in replacement for `asyncio.run` on the main thread, or pass `new_event_loop` as `loop_factory` to `asyncio.run` or `asyncio.Runner`.

```python
async def main():
    await asyncio.sleep(1)

run(main())
asyncio.run(main(), loop_factory=new_event_loop)
```

{{< doc run >}}

{{< doc new_event_loop >}}

## Carbon and run-loop primitives

These functions expose the underlying PyO3 Carbon and CFRunLoop bindings for callers integrating custom event loops or native callbacks.

{{< doc pump >}}

{{< doc post_wake >}}

{{< doc call_later >}}

{{< doc run_app >}}

{{< doc quit_app >}}
