"""The local model's call runs on runtime.CHAT_POOL, never on a request thread's own time alone.

A local turn can take tens of seconds (LOCAL_MODEL_TIMEOUT_SECONDS, 45 by default). The chat route is a sync FastAPI
route, so the turn already runs in a worker thread and the event loop stays free; on top of that, the local call
itself goes through runtime.CHAT_POOL (bounded admission: 2 workers, a short queue), so a burst of local turns can
never pile up unbounded model calls on the machine. A full queue or an expired deadline is a ProviderError
("timeout") like any other: the next layer, finally the template, answers with a 200.

From a request thread, the pool's async `run` is reached through the anyio portal of that thread. Outside a request
(a script, a direct call in a test) there is no portal: the call then runs inline with the same timeout.
"""

from __future__ import annotations

import anyio.from_thread
from anyio import NoEventLoopError

from typing import Optional

from assistant import runtime
from assistant.providers.base import Completion, ProviderError

# The HTTP call gets the turn's timeout; the pool waits a little longer, so the SDK's own timeout (a clean
# "timeout" reason) fires first and the pool deadline is only the net behind it.
POOL_GRACE_SECONDS = 0.5


class PooledProvider:
    local = True  # pipeline._generate: this layer gets the local budget, not the cloud one

    def __init__(self, inner) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        kw = {"schema": schema} if schema is not None else {}

        async def _run():
            result, _wait_ms = await runtime.CHAT_POOL.run(self.inner.complete, system, user, timeout,
                                                           timeout_s=timeout + POOL_GRACE_SECONDS, **kw)
            return result

        try:
            return anyio.from_thread.run(_run)
        except NoEventLoopError:
            return self.inner.complete(system, user, timeout, **kw)  # no request thread: inline, same timeout
        except TimeoutError as e:  # pool queue full, or the deadline passed while the model was still working
            raise ProviderError("timeout", str(e)[:200]) from None
