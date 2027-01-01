"""The loop contract, exercised through the public two-function API: a stock asyncio SelectorEventLoop whose selector pumps Carbon during every idle wait. Each test pins one inherited behavior that the custom selector must not break: timers, cross-thread wakeups, subprocesses, and CF-timer interop (callbacks that fire *inside* the pump)."""
import asyncio, sys, threading, time

import pytest

if sys.platform != 'darwin': pytest.skip('CFRunLoop is macOS-only', allow_module_level=True)

import cfloop


def test_sleep_is_prompt():
    "asyncio timers work: sleep returns close to on time, not at a pump-timeout boundary"
    async def main():
        t0 = time.monotonic()
        await asyncio.sleep(0.1)
        return time.monotonic() - t0
    dt = cfloop.run(main())
    assert 0.09 < dt < 1


def _thread_timer(delay, cb):
    threading.Timer(delay, asyncio.get_running_loop().call_soon_threadsafe, (cb,)).start()


@pytest.mark.parametrize('schedule', [_thread_timer, cfloop.call_later])
def test_wake(schedule):
    "Both a foreign thread via the self-pipe and a CF timer inside the pump must wake the selector promptly."
    async def main():
        ev = asyncio.Event()
        schedule(0.05, ev.set)
        t0 = time.monotonic()
        await asyncio.wait_for(ev.wait(), 5)
        return time.monotonic() - t0
    assert cfloop.run(main()) < 1


def test_subprocess():
    "asyncio subprocess machinery (child watcher, pipe transports) is inherited intact"
    async def main():
        p = await asyncio.create_subprocess_exec('echo', 'hi', stdout=asyncio.subprocess.PIPE)
        out, _ = await p.communicate()
        return out
    assert cfloop.run(main()) == b'hi\n'


def test_loop_factory_form():
    "new_event_loop composes with asyncio.Runner, the modern policy-free integration point"
    with asyncio.Runner(loop_factory=cfloop.new_event_loop) as r: assert r.run(asyncio.sleep(0.01, result=42)) == 42


def test_wake_storm():
    "Cross-thread wakes racing Carbon traffic: the load shape that wedged the one-shot CFFileDescriptor watch"
    async def main():
        loop, n = asyncio.get_running_loop(), [0]
        def inc(): n[0] += 1
        def hammer():
            for i in range(2000):
                loop.call_soon_threadsafe(inc)
                if i % 20 == 0: time.sleep(0.001)
        threads = [threading.Thread(target=hammer, daemon=True) for _ in range(3)]
        for t in threads: t.start()
        for _ in range(50): cfloop.call_later(0.001, lambda: None)  # Carbon-side traffic inside the pump
        while any(t.is_alive() for t in threads): await asyncio.sleep(0.05)
        await asyncio.sleep(0.2)
        alive = []
        loop.call_soon_threadsafe(alive.append, 1)
        await asyncio.sleep(0.2)
        return n[0], alive
    n, alive = cfloop.run(main())
    assert n == 6000 and alive == [1], (n, alive)


def test_pump_and_fdwatch_edge_cases():
    "Non-positive/NaN timeouts poll instead of hanging; FdWatch validates fds and cleans up idempotently on close or GC."
    import gc
    for bad in (-1.0, float('nan')):
        t0 = time.monotonic()
        cfloop.pump(bad)
        assert time.monotonic() - t0 < 0.5
    loop = cfloop.new_event_loop()
    sel = loop._selector
    t0 = time.monotonic()
    sel.select(-1.0)
    assert time.monotonic() - t0 < 0.5
    loop.close()
    sel.close()
    sel.close()
    with pytest.raises(OSError): cfloop._core.FdWatch(-1)
    sel = cfloop._CarbonSelector()
    del sel
    gc.collect()
