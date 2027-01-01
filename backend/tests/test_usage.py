import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.ai.usage import TokenUsage, measure_usage


@pytest.fixture
def model() -> GenericFakeChatModel:
    reply = AIMessage(
        "hi",
        usage_metadata={"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
        response_metadata={"model_name": "fake"},
    )
    return GenericFakeChatModel(messages=iter([reply] * 2))


def test_adds_up_calls(model: GenericFakeChatModel) -> None:
    with measure_usage() as used:
        model.invoke("one")
        model.invoke("two")
    assert used() == TokenUsage(input_tokens=6, output_tokens=4)


def test_keeps_usage_when_the_block_raises(model: GenericFakeChatModel) -> None:
    with pytest.raises(RuntimeError), measure_usage() as used:
        model.invoke("one")
        raise RuntimeError
    assert used() == TokenUsage(input_tokens=3, output_tokens=2)


def test_no_usage_is_none() -> None:
    with measure_usage() as used:
        pass
    assert used() is None
