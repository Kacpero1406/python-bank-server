from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, BinaryIO

MAX_MESSAGE = 4096


class ProtocolError(Exception):
    pass


@dataclass
class Request:
    action: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Response:
    success: bool
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


def send(stream: BinaryIO, message: Request | Response) -> None:
    stream.write(json.dumps(asdict(message), ensure_ascii=False).encode("utf-8") + b"\n")
    stream.flush()


def receive(stream: BinaryIO, kind: type[Request | Response]):
    line = stream.readline(MAX_MESSAGE + 1)
    if not line:
        return None
    if len(line) > MAX_MESSAGE or not line.endswith(b"\n"):
        raise ProtocolError("Wiadomość jest za długa albo niepełna")
    try:
        message = kind(**json.loads(line))
    except (ValueError, TypeError, RecursionError):
        raise ProtocolError("Nieprawidłowy format wiadomości") from None
    if not isinstance(message.data, dict):
        raise ProtocolError("Nieprawidłowy format wiadomości")
    return message
