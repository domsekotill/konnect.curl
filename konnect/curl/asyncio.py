# Copyright 2026  Dom Sekotill <dom.sekotill@kodo.org.uk>

"""
Compatibility wrappers for asyncio

These classes wrap streams which implement the read and write bytes stream protocols from
`anyio.abc`, allowing them to be used where asyncio style streams are expected.

Note that due to a need to work within the limitations of asyncio none of this is optimal.
It is highly recommended that if it is within the power of the user to choose, they should
use anyio streams directly; and generally they should use anyio or trio libraries and the
trio event framework.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from typing import Final
from typing import NoReturn
from typing import Protocol
from typing import SupportsIndex
from typing import override

from anyio import EndOfStream

if TYPE_CHECKING:
	import ssl
	from collections.abc import Awaitable
	from collections.abc import Buffer
	from collections.abc import Callable
	from collections.abc import Iterable
	from collections.abc import Sized
	from typing import type_check_only

	import anyio.abc

	@type_check_only
	class SizedBuffer(Buffer, Sized, Protocol): ...  # noqa: D101


from asyncio import IncompleteReadError
from asyncio import LimitOverrunError

type Bytes = Iterable[SupportsIndex]

MAX_SIZE_DEFAULT: Final = 65536


def _readonly() -> NoReturn:  # pragma: no-cover
	msg = "only the read side of streams is implemented by AsyncioStreamReader"
	raise NotImplementedError(msg)


def _check_non_empty[**P](
	func: Callable[P, Awaitable[bytes]],
) -> Callable[P, Awaitable[bytes]]:
	if not __debug__:
		return func

	async def wrap(*args: P.args, **kwargs: P.kwargs) -> bytes:
		resp = await func(*args, **kwargs)
		assert len(resp) > 0, f"empty bytes response from {func}"
		return resp

	return wrap


class AsyncioStreamReader(asyncio.StreamReader):
	"""
	An asyncio compatible stream reader which wraps an `anyio.ByteReceiveStream`
	"""

	_buffer: bytearray

	def __init__(
		self, stream: anyio.abc.ByteReceiveStream, limit: int = MAX_SIZE_DEFAULT
	) -> None:
		super().__init__()
		self.stream = stream
		self.limit = limit
		self.closed = False

	@_check_non_empty
	async def _receive(self, max_bytes: int = MAX_SIZE_DEFAULT, /) -> bytes:
		"""
		Read and return up to `max_bytes` bytes from the stream
		"""
		if self._buffer:
			data = bytes(self._buffer[:max_bytes])
			del self._buffer[:max_bytes]
			return data
		try:
			return await self.stream.receive(max_bytes)
		except EndOfStream:
			self.closed = True
			raise

	@override
	async def readuntil(
		self, separator: SizedBuffer | tuple[SizedBuffer, ...] = b"\n"
	) -> bytes:
		"""
		Read and return up-to and including the first instance of `separator` in the stream

		If an EOF occurs before encountering the separator `IncompleteReadError` is raised.
		If the separator is not encountered within the configured buffer size limit for the
		stream, `LimitOverrunError` is raised and the buffer left intact.
		"""
		if not isinstance(separator, tuple):
			separator = (separator,)
		chunks = list[bytes]()
		length = 0
		split = -1
		while split < 0:
			try:
				data = await self._receive()
			except EndOfStream:
				raise IncompleteReadError(b"".join(chunks), None)
			for sep in separator:
				if (split := data.find(sep)) >= 0:
					split += len(sep)
					assert len(data) >= split
					self._buffer[:] = data[split:]
					data = data[:split]
					break
			if (length := length + len(data)) > self.limit:
				msg = "separator not found within configured search limit"
				raise LimitOverrunError(msg, length)
			chunks.append(data)
		return b"".join(chunks)

	@override
	async def read(self, n: int = -1) -> bytes:
		"""
		Read and return up to `n` bytes from the stream

		Be cautious about calling this with a non-positive `n` as the entire stream
		will be stored in memory.

		Implements `asyncio.StreamReader.read()`
		"""
		# shortcut `read(0)` as apparently some libraries use it to check return type
		if n == 0:
			return b""
		if n > 0:
			try:
				return await self._receive(n)
			except EndOfStream:
				return b""
		# Collect ALL THE DATA and return it
		self.closed = True
		parts = [chunk async for chunk in self.stream]
		if self._buffer:
			parts.insert(0, bytes(self._buffer))
			del self._buffer[:]
		return b"".join(parts)

	@override
	async def readline(self) -> bytes:
		r"""
		Read and return one '\n' terminated line from the stream

		Unlike `readuntil()` an incomplete line will be returned if an EOF occurs, and
		`ValueError` is raised instead of `LimitOverrunError`.  In the event of
		a `LimitOverrunError` the buffer is also cleared.

		This implementation differs very slightly from Asyncio's, as the behaviour described
		there is a hot mess.  It is *highly* recommended you use `readuntil` instead.

		Implements `asyncio.StreamReader.readline()`
		"""
		try:
			return await self.readuntil(b"\n")
		except IncompleteReadError as exc:
			return exc.partial
		except LimitOverrunError as exc:
			del self._buffer[:]
			raise ValueError(exc.args[0])

	@override
	async def readexactly(self, n: int) -> bytes:
		"""
		Read and return exactly `n` bytes from the stream

		Implements `asyncio.StreamReader.readexactly()`
		"""
		chunks = list[bytes]()
		try:
			while n > 0:
				chunks.append(chunk := await self._receive(n))
				n -= len(chunk)
			assert n == 0, "ReadStream.receive() returned too many bytes"
		except EndOfStream:
			raise IncompleteReadError(b"".join(chunks), n)
		return b"".join(chunks)

	@override
	def at_eof(self) -> bool:
		"""
		Return `True` if the buffer is empty and an end-of-file has been indicated
		"""
		return self.closed and not self._buffer

	@override
	def feed_data(self, data: Bytes) -> None:
		_readonly()  # pragma: no-cover

	@override
	def feed_eof(self) -> None:
		_readonly()  # pragma: no-cover

	@override
	def exception(self) -> Exception | None:
		_readonly()  # pragma: no-cover

	@override
	def set_exception(self, exc: object) -> None:
		_readonly()  # pragma: no-cover

	@override
	def set_transport(self, transport: object) -> None:
		_readonly()  # pragma: no-cover


class AsyncioStreamWriter(asyncio.StreamWriter):
	"""
	An asyncio compatible stream writer which wraps an `anyio.ByteSendStream`

	Note that methods and properties from `asyncio.StreamWriter` not directly related to
	writing to a stream are not implemented and will raise an exception.
	"""

	# I need to vent, asyncio is so poorly designed:
	#
	# - Why are the write methods not async, instead relying on the user calling drain?
	# - Why does drain not completely drain the buffers, even though buffers passed to the
	#   write methods may not be modified until they are drained? How is a user supposed to
	#   ensure they can modify a buffer?
	# - Why are multiple buffers stored (or worse, copied) at all? It can only lead to poor
	#   memory performance.
	# - All the tightly coupled transport + protocol + stream reader/writer nonsense is
	#   hugely overcomplicated and was the thing that drove me completely away from asyncio
	#   in the first place.
	#
	# Every part of the parent class is replaced here as none of it is helpful.

	def __init__(self, stream: anyio.abc.AnyByteSendStream) -> None:
		# Don't call super().__init__(), it does nothing helpful for us
		self._stream = stream
		self._closed = False
		self._buffer = list[memoryview]()

	def __repr__(self) -> str:
		return object.__repr__(self)

	def __del__(self, warnings: object = None) -> None: ...

	@property
	@override  # pragma: no-cover
	def transport(self) -> NoReturn:
		msg = "there is no underlying asyncio transport for AsyncioStreamWriter"
		raise NotImplementedError(msg)

	@override
	def write(self, data: Buffer) -> None:
		self._buffer.append(memoryview(data))

	@override
	def writelines(self, data: Iterable[Buffer]) -> None:
		self._buffer.extend(memoryview(d) for d in data)

	@override
	def close(self) -> None:
		"""
		Schedule the stream to be closed the next time `drain()` is called
		"""
		self._closed = True

	@override
	def is_closing(self) -> bool:
		"""
		Return whether the stream is to be closed the next time `drain()` is called.
		"""
		return self._closed

	@override  # pragma: no-cover
	def can_write_eof(self) -> bool:
		"""
		Indicate that `write_eof()` can be called

		Note that `write_eof()` is no different to calling `close()`.
		"""
		return True

	@override
	def write_eof(self) -> None:
		"""
		Schedule the stream to be closed, equivalent to calling `close()`
		"""
		self._closed = True

	@override  # pragma: no-cover
	def get_extra_info(self, name: str, default: object = None) -> object:
		return default

	@override
	async def drain(self) -> None:
		for data in self._buffer:
			await self._stream.send(data)  # type: ignore[reportArgumentType]
		del self._buffer[:]
		if self._closed:
			await self._stream.aclose()

	@override
	async def wait_closed(self) -> None:
		if not self._closed:
			msg = "the stream is not closing"
			raise RuntimeError(msg)
		await self.drain()

	@override  # pragma: no-cover
	async def start_tls(
		self,
		sslcontext: ssl.SSLContext,
		*,
		server_hostname: str | None = None,
		ssl_handshake_timeout: float | int | None = None,
		ssl_shutdown_timeout: float | int | None = None,
	) -> None:
		msg = "HTTP body streams cannot be upgraded to TLS"
		raise NotImplementedError(msg)
