"""Count the tokens used by chat model calls, without the callers having to pass them around."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from langchain_core.callbacks import get_usage_metadata_callback
from pydantic import BaseModel


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0  # includes the model's own thinking tokens


@contextmanager
def measure_usage() -> Iterator[Callable[[], TokenUsage | None]]:
    """Yield a function returning the tokens used so far in this block, or None if unreported.

    Counts every chat call that got a response, even if its output was then rejected.
    Embedding calls are not counted: the provider does not report them.
    """
    with get_usage_metadata_callback() as callback:

        def used() -> TokenUsage | None:
            by_model = callback.usage_metadata.values()
            if not by_model:
                return None
            return TokenUsage(
                input_tokens=sum(item["input_tokens"] for item in by_model),
                output_tokens=sum(item["output_tokens"] for item in by_model),
            )

        yield used
