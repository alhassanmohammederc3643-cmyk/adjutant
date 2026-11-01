import io
import json
import urllib.request

import pytest

from adjutant.sms import (
    ConsoleSender,
    SMSResult,
    AfricasTalkingSender,
    normalize_e164,
    sender_from_env,
)


def test_normalize_local_ghana_number():
    assert normalize_e164("020 379 7996") == "+233203797996"
    assert normalize_e164("020-379-7996") == "+233203797996"
    assert normalize_e164("0505828532") == "+233505828532"


def test_normalize_already_e164():
    assert normalize_e164("+233203797996") == "+233203797996"
    assert normalize_e164("233203797996") == "+233203797996"
    assert normalize_e164("+14155551234") == "+14155551234"


def test_normalize_nine_digit_national():
    assert normalize_e164("203797996") == "+233203797996"


def test_normalize_other_country():
    assert normalize_e164("0803 123 4567", country="NG") == "+2348031234567"


def test_console_sender_dry_run():
    stream = io.StringIO()
    result = ConsoleSender(stream=stream).send("020 379 7996", "hi")
    assert result.status == "dry-run"
    assert result.ok
    assert result.to == "+233203797996"
    assert "dry-run" in stream.getvalue() and "hi" in stream.getvalue()


def test_result_is_immutable():
    result = SMSResult(to="+233203797996", text="x", provider="console")
    with pytest.raises(Exception):
        result.status = "sent"


def test_factory_prefers_console_without_keys():
    assert sender_from_env({}).name == "console"


def test_factory_builds_africastalking():
    sender = sender_from_env({
        "ADJUTANT_SMS_PROVIDER": "africastalking",
        "AFRICASTALKING_USERNAME": "user",
        "AFRICASTALKING_API_KEY": "key",
    })
    assert sender.name == "africastalking"
    assert sender.username == "user"


def test_factory_builds_twilio():
    sender = sender_from_env({
        "TWILIO_ACCOUNT_SID": "AC123",
        "TWILIO_AUTH_TOKEN": "tok",
        "TWILIO_FROM_NUMBER": "+15551230000",
    })
    assert sender.name == "twilio"


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _patch_urlopen(monkeypatch, payload: bytes):
    def fake_urlopen(request, timeout):
        assert request.get_full_url().startswith("https://")
        return _FakeResponse(payload)
    monkeypatch.setattr("adjutant.sms.urllib.request.urlopen", fake_urlopen)


def test_africastalking_success(monkeypatch):
    payload = json.dumps({"SMSMessageData": {"Recipients": [
        {"messageId": "ATPid_123", "status": "Success"}]}}).encode()
    _patch_urlopen(monkeypatch, payload)
    captured = {}

    def fake_post(url, headers, data, timeout):
        captured.update(url=url, headers=headers, data=data)
        return payload, 200

    monkeypatch.setattr("adjutant.sms._post", fake_post)
    sender = AfricasTalkingSender("user", "key", sender_id="DAD")
    result = sender.send("0203797996", "test message")
    assert result.status == "sent"
    assert result.message_id == "ATPid_123"
    assert captured["headers"]["apiKey"] == "key"
    assert "to=%2B233203797996" in captured["data"].decode()


def test_africastalking_network_failure(monkeypatch):
    def boom(url, headers, data, timeout):
        raise OSError("network down")
    monkeypatch.setattr("adjutant.sms._post", boom)
    result = AfricasTalkingSender("user", "key").send("+233203797996", "x")
    assert result.status == "failed"
    assert "network down" in result.detail


def test_cli_dry_run(capsys):
    from adjutant.sms import main
    assert main(["0203797996", "hello"]) == 0
    assert "dry-run" in capsys.readouterr().out


def test_cli_usage_error(capsys):
    from adjutant.sms import main
    assert main([]) == 2
