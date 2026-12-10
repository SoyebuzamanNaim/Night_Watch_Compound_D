from dataclasses import dataclass
from typing import Any

JSON = dict[str, Any]
ValidatedEvent = JSON
SessionState = JSON
CompiledRule = JSON


class APIError(Exception):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code
        super().__init__(code)


class CompilationFailure(Exception):
    pass


@dataclass(frozen=True)
class ResponseRecord:
    status: int
    body: JSON


@dataclass(frozen=True)
class Transition:
    state: SessionState
    status: int
    body: JSON
