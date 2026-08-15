"""
CLAUDE.md § Testing: every test that would otherwise place a real call must
mock the Plivo client. These tests inject a fake object shaped like
plivo.RestClient — no real plivo package behaviour or network is exercised.
"""

import pytest

from app.telephony import PlivoTelephonyClient, PlivoError
from app.phone import InvalidPhoneNumberError


class FakeCallsAPI:
    def __init__(self, response=None, exc=None):
        self._response = response
        self._exc = exc
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        if self._exc:
            raise self._exc
        return self._response


class FakeResponse:
    def __init__(self, request_uuid):
        self.request_uuid = request_uuid


class FakePlivoClient:
    def __init__(self, response=None, exc=None):
        self.calls = FakeCallsAPI(response, exc)


def test_place_call_sends_correct_payload():
    fake = FakePlivoClient(response=FakeResponse("uuid-123"))
    telephony = PlivoTelephonyClient(client=fake, from_number="+911234567890")

    call_uuid = telephony.place_call("9000000001", "https://example.com/ivr/answer")

    assert call_uuid == "uuid-123"
    assert fake.calls.last_kwargs["to_"] == "+919000000001"
    assert fake.calls.last_kwargs["from_"] == "+911234567890"
    assert fake.calls.last_kwargs["answer_url"] == "https://example.com/ivr/answer"


def test_invalid_number_never_reaches_plivo():
    fake = FakePlivoClient()
    telephony = PlivoTelephonyClient(client=fake, from_number="+911234567890")

    with pytest.raises(InvalidPhoneNumberError):
        telephony.place_call("12345", "https://example.com/ivr/answer")

    assert fake.calls.last_kwargs is None  # create() was never invoked


def test_plivo_failure_raises_typed_error_not_a_leaked_exception():
    fake = FakePlivoClient(exc=TimeoutError("upstream timeout"))
    telephony = PlivoTelephonyClient(client=fake, from_number="+911234567890")

    with pytest.raises(PlivoError):
        telephony.place_call("9000000001", "https://example.com/ivr/answer")


def test_missing_call_uuid_in_response_raises():
    class EmptyResponse:
        pass

    fake = FakePlivoClient(response=EmptyResponse())
    telephony = PlivoTelephonyClient(client=fake, from_number="+911234567890")

    with pytest.raises(PlivoError):
        telephony.place_call("9000000001", "https://example.com/ivr/answer")
