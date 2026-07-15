"""Contract test for `app.application.use_case.UseCase`."""

from dataclasses import dataclass

from app.application.use_case import UseCase


@dataclass(frozen=True, slots=True)
class _Request:
    value: int


@dataclass(frozen=True, slots=True)
class _Response:
    doubled: int


class _DoubleUseCase(UseCase[_Request, _Response]):
    async def execute(self, request: _Request) -> _Response:
        return _Response(doubled=request.value * 2)


async def test_use_case_contract_executes_and_returns_response() -> None:
    use_case = _DoubleUseCase()

    response = await use_case.execute(_Request(value=21))

    assert response.doubled == 42
