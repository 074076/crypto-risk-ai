"""Continuous, locally supervised tasks with independent durable source schedules."""

import argparse
import asyncio
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from zipfile import BadZipFile

from cryptorisk.settings import Settings

from .sources import Collectors, SourceFailure
from .store import SOURCES, Store

LOG = logging.getLogger(__name__)


class Worker:
    def __init__(self, store, collector, *, clock=lambda: datetime.now(UTC)):
        self.store = store
        self.collector = collector
        self.clock = clock

    async def poll(self, source):
        started = self.clock()
        lease = self.store.reserve(source, started)
        if lease is None:
            return 0
        start = perf_counter()
        try:
            async with asyncio.timeout(100):
                batch = await self.collector(source)
            if not batch:
                raise SourceFailure("Publisher returned no eligible observations")
            return self.store.commit(
                lease, batch, self.clock(), perf_counter() - start, started=started
            )
        except SourceFailure as exc:
            status, cooldown = exc.status, exc.cooldown
        except TimeoutError:
            status, cooldown = "Collection cycle timed out", 0
        except (ValueError, BadZipFile, TypeError, OverflowError, RecursionError, KeyError):
            status, cooldown = "Response failed schema, clock or storage budget checks", 0
        self.store.fail(lease, self.clock(), status, perf_counter() - start, cooldown)
        return 0

    async def once(self):
        async with asyncio.TaskGroup() as tasks:
            results = {source: tasks.create_task(self.poll(source)) for source in SOURCES}
        return {source: task.result() for source, task in results.items()}

    async def serve(self, stop):
        stopping = asyncio.Event()

        async def pause(seconds):
            try:
                await asyncio.wait_for(stopping.wait(), seconds)
            except TimeoutError:
                pass

        async def schedule(source):
            while not stopping.is_set():
                try:
                    await self.poll(source)
                except (OSError, sqlite3.Error):
                    LOG.exception("Local collector failure for %s", source)
                await pause(15)

        async def heartbeat():
            while not stopping.is_set():
                try:
                    self.store.heartbeat(self.clock())
                except (OSError, sqlite3.Error):
                    LOG.exception("Local heartbeat could not be persisted")
                await pause(10)

        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(heartbeat())
            for source in SOURCES:
                tasks.create_task(schedule(source))
            while not stop.is_set():
                await asyncio.sleep(0.25)
            stopping.set()


class LocalRuntime:
    def __init__(self, directory):
        self.store = Store(directory)
        self.stop = Event()
        self.thread = Thread(target=self._serve, name="cryptorisk-local-collection", daemon=True)
        self.thread.start()

    def _serve(self):
        asyncio.run(Worker(self.store, Collectors(self.store.path.parent)).serve(self.stop))

    def close(self):
        self.stop.set()
        self.thread.join(timeout=105)


def main():
    """Developer verification and optional standalone worker for an authorized local installation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Settings.from_env().data_dir)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    worker = Worker(Store(args.directory), Collectors(args.directory))
    try:
        if args.once:
            print(asyncio.run(worker.once()))
        else:
            asyncio.run(worker.serve(Event()))
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
