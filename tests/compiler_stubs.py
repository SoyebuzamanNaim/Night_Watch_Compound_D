"""Isolated test compilers. Never imported by app/ or selected by production settings."""
from copy import deepcopy

from app.models import CompilationFailure


class StubCompiler:
    def __init__(self, artifact=None, fail=False, delay=0):
        self.artifact = artifact
        self.fail = fail
        self.delay = delay
        self.calls = 0

    async def compile_ruleset(self, raw, deadline):
        import asyncio
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise CompilationFailure('Injected compiler failure')
        return deepcopy(self.artifact if self.artifact is not None else raw)

    async def close(self):
        pass
