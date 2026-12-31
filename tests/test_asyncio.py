# Copyright 2026 Dominik Sekotill <dom.sekotill@kodo.org.uk>

"""
Tests for the asyncio compatibility streams
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import anyio.streams.buffered
import pytest

from konnect.curl.asyncio import AsyncioStreamReader
from konnect.curl.asyncio import AsyncioStreamWriter

if TYPE_CHECKING:
	from collections.abc import AsyncGenerator
	from collections.abc import Iterable

	import anyio.streams.memory


SAMPLE = [
	b"This parrot is no more. It has ceased to be. It's expired and gone to meet its \n",
	b"maker. This is a late parrot. It's stiff. Bereft of life, it rests in peace. \n",
	b"It's rung down the curtain and joined the choir, invisible. This is an ex-parrot.\n",
]


async def sender(
	stream: anyio.streams.memory.MemoryObjectSendStream[bytes], data: Iterable[bytes]
) -> None:
	async with stream:
		for part in data:
			await stream.send(part)


async def receiver(
	stream: anyio.streams.memory.MemoryObjectReceiveStream[bytes], output: list[bytes]
) -> None:
	async for part in stream:
		output.append(part)


@asynccontextmanager
async def sample_read_stream(data: Iterable[bytes]) -> AsyncGenerator[AsyncioStreamReader]:
	snd, rcv = anyio.create_memory_object_stream[bytes](1024)
	stream = anyio.streams.buffered.BufferedByteReceiveStream(rcv)

	async with anyio.create_task_group() as tasks:
		tasks.start_soon(sender, snd, data)
		await anyio.wait_all_tasks_blocked()
		yield AsyncioStreamReader(stream)


@asynccontextmanager
async def sample_write_stream() -> AsyncGenerator[tuple[AsyncioStreamWriter, list[bytes]]]:
	snd, rcv = anyio.create_memory_object_stream[bytes](1024)
	output = list[bytes]()

	async with anyio.create_task_group() as tasks, snd:
		tasks.start_soon(receiver, rcv, output)
		await anyio.wait_all_tasks_blocked()
		yield AsyncioStreamWriter(snd), output


async def test_readuntil(subtests: pytest.Subtests) -> None:
	with subtests.test("default separator"):
		async with sample_read_stream(SAMPLE) as stream:
			line = await stream.readuntil()

			assert line == SAMPLE[0]

	with subtests.test("single separator"):
		async with sample_read_stream(SAMPLE) as stream:
			line = await stream.readuntil(b"\n")

			assert line == SAMPLE[0]

	with subtests.test("multiple separators"):
		async with sample_read_stream(SAMPLE) as stream:
			line = await stream.readuntil((b"\r", b"\n", b"\x00"))

			assert line == SAMPLE[0]

	with subtests.test("mid-line separator"):
		async with sample_read_stream(SAMPLE) as stream:
			sen1 = await stream.readuntil(b".")
			____ = await stream.read(1)
			sen2 = await stream.readuntil(b".")
			rest = await stream.read()

			assert sen1 == b"This parrot is no more."
			assert sen2 == b"It has ceased to be."
			assert len(rest) == 196

	with subtests.test("missing separator"):
		async with sample_read_stream([b"Unterminated string"]) as stream:
			with pytest.raises(asyncio.IncompleteReadError):
				_ = await stream.readuntil()


async def test_read(subtests: pytest.Subtests) -> None:
	with subtests.test("default n"):
		async with sample_read_stream(SAMPLE) as stream:
			data = await stream.read()

			assert data == b"".join(SAMPLE)

	with subtests.test("n == 0"):
		async with sample_read_stream(SAMPLE) as stream:
			data = await stream.read(0)

			assert data == b""

	with subtests.test("n > 0"):
		async with sample_read_stream(SAMPLE) as stream:
			data1 = await stream.read(23)
			_____ = await stream.read(1)
			data2 = await stream.read(20)

			assert data1 == b"This parrot is no more."
			assert data2 == b"It has ceased to be."

	with subtests.test("n > 0; empty stream"):
		async with sample_read_stream([]) as stream:
			data = await stream.read(10)

			assert data == b""


async def test_readline(subtests: pytest.Subtests) -> None:
	with subtests.test("complete line"):
		async with sample_read_stream(SAMPLE) as stream:
			data = await stream.readline()

			assert data == SAMPLE[0]

	with subtests.test("incomplete line"):
		async with sample_read_stream([b"Unterminated string"]) as stream:
			data = await stream.readline()

			assert data == b"Unterminated string"

	with subtests.test("oversize line"):
		async with sample_read_stream([b"\x00" * 2**17]) as stream:
			with pytest.raises(ValueError):
				_ = await stream.readline()


async def test_readexactly(subtests: pytest.Subtests) -> None:
	with subtests.test("long stream"):
		async with sample_read_stream(SAMPLE) as stream:
			sen1 = await stream.readexactly(24)
			sen2 = await stream.readexactly(21)

			assert sen1 == b"This parrot is no more. "
			assert sen2 == b"It has ceased to be. "

	with subtests.test("short stream"):
		async with sample_read_stream(SAMPLE) as stream:
			with pytest.raises(asyncio.IncompleteReadError):
				_ = await stream.readexactly(250)


async def test_at_eof(subtests: pytest.Subtests) -> None:
	with subtests.test("negative"):
		async with sample_read_stream(SAMPLE) as stream:
			_ = await stream.readexactly(30)

			assert not stream.at_eof()

	with subtests.test("positive"):
		async with sample_read_stream(SAMPLE) as stream:
			_ = await stream.read()

			assert stream.at_eof()


async def test_write(subtests: pytest.Subtests) -> None:
	async with sample_write_stream() as (stream, output):
		with subtests.test("undrained"):
			stream.write(b"Blessed are the cheesemakers!")

			assert output == []

		with subtests.test("drained"):
			await stream.drain()
			await anyio.wait_all_tasks_blocked()

			assert output == [b"Blessed are the cheesemakers!"]


async def test_writelines() -> None:
	async with sample_write_stream() as (stream, output):
		stream.writelines(SAMPLE)
		await stream.drain()
		await anyio.wait_all_tasks_blocked()

		assert output == SAMPLE


async def test_close(subtests: pytest.Subtests) -> None:
	async with sample_write_stream() as (stream, _output):
		with subtests.test("open"):
			assert not stream.is_closing()

		with subtests.test("close"):
			stream.close()

			assert stream.is_closing()


async def test_write_eof(subtests: pytest.Subtests) -> None:
	async with sample_write_stream() as (stream, _output):
		with subtests.test("open"):
			assert not stream.is_closing()

		with subtests.test("close"):
			stream.write_eof()

			assert stream.is_closing()


async def test_wait_closed(subtests: pytest.Subtests) -> None:
	async with sample_write_stream() as (stream, _output), anyio.create_task_group() as tasks:
		with subtests.test("open"), anyio.fail_after(1.0), pytest.raises(RuntimeError):
			await stream.wait_closed()

		with subtests.test("closed"):
			stream.close()
			tasks.start_soon(stream.drain)

			with anyio.fail_after(1.0):
				await stream.wait_closed()
