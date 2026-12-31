# Copyright 2026  Dom Sekotill <dom.sekotill@kodo.org.uk>

"""
Compatibility wrappers for trio

These classes wrap streams which implement the read and write bytes stream protocols from
`anyio.abc`, allowing them to be used where trio style streams are expected.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from typing import override

if TYPE_CHECKING:
	import anyio.abc
	import trio.abc


class TrioReceiveStream(trio.abc.ReceiveStream if TYPE_CHECKING else object):
	"""
	An trio compatible stream reader which wraps an `anyio.ByteReceiveStream`
	"""

	def __init__(self, stream: anyio.abc.ByteReceiveStream) -> None:
		self.stream = stream
		self.aclose = stream.aclose

	@override
	async def receive_some(self, max_bytes: int | None = None) -> bytes:
		return (
			await self.stream.receive()
			if max_bytes is None
			else await self.stream.receive(max_bytes)
		)


class TrioSendStream(trio.abc.SendStream if TYPE_CHECKING else object):
	"""
	An trio compatible stream writer which wraps an `anyio.ByteSendStream`
	"""

	def __init__(self, stream: anyio.abc.ByteSendStream) -> None:
		self.stream = stream
		self.aclose = stream.aclose

	@override
	async def send_all(self, data: bytes | bytearray | memoryview) -> None:
		# anyio is not up-to-date with PEP 688
		# https://peps.python.org/pep-0688/#no-special-meaning-for-bytes
		await self.stream.send(data)  # type: ignore[reportArgumentType]

	@override
	async def wait_send_all_might_not_block(self) -> None:
		return
