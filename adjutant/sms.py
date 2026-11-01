"""Pluggable SMS sending.

``SMSSender`` is the send-side SPI, the sibling of ``MemoryBackend``: implement
one ``send`` and any provider plugs in without touching the core.

Ships with three senders:

* ``ConsoleSender`` (the default) never contacts a network and never costs
  money; it prints what *would* go out and returns ``dry-run``. A config
  mistake therefore reads as a safe no-op, not a surprise bill.
* ``AfricasTalkingSender`` — Africa's Talking, direct routes to MTN, Telecel
  and AirtelTigo in Ghana.
* ``TwilioSender`` — Twilio, for everything else.

Zero runtime dependencies: all HTTP goes through ``urllib.request`` from the
standard library.

Quickstart::

    from adjutant.sms import sender_from_env, normalize_e164

    sender = sender_from_env()            # console until a key is configured
    result = sender.send("+233203797996", "it's dahlin's assistant, dinner at 6?")
    print(result.status)                  # sent | dry-run | failed

    # or straight from the shell (dry-run when no key is set):
    #   python -m adjutant.sms +233203797996 "it's dahlin's assistant, dinner at 6?"

Real providers activate only when their key is in the environment:

* Africa's Talking: ``ADJUTANT_SMS_PROVIDER=africastalking``,
  ``AFRICASTALKING_USERNAME``, ``AFRICASTALKING_API_KEY``,
  optional ``AFRICASTALKING_SENDER_ID``.
* Twilio: ``ADJUTANT_SMS_PROVIDER=twilio``, ``TWILIO_ACCOUNT_SID``,
  ``TWILIO_AUTH_TOKEN``, ``TWILIO_FROM_NUMBER``.

``ADJUTANT_SMS_PROVIDER`` picks between them when both keys exist.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

__all__ = [
    "SMSResult",
    "SMSSender",
    "ConsoleSender",
    "AfricasTalkingSender",
    "TwilioSender",
    "sender_from_env",
    "normalize_e164",
]

# National prefixes stripped when converting a local number to E.164.
_COUNTRY_CODES = {"GH": "233", "NG": "234", "KE": "254", "US": "1"}


def normalize_e164(raw: str, country: str = "GH") -> str:
    """Return ``raw`` as ``+<country code><national number>``.

    Accepts the shapes people actually type: ``020 379 7996``,
    ``+233 20 379 7996``, ``+233-20-379-7996``, ``233203797996``. A local
    number starting with the national trunk ``0`` gets the ``0`` dropped and
    the country code prepended.
    """
    digits = "".join(ch for ch in raw if ch.isdigit())
    if raw.strip().startswith("+") or digits.startswith("00"):
        core = digits[2:] if digits.startswith("00") else digits
        return "+" + core
    code = _COUNTRY_CODES.get(country.upper())
    if code is None:
        raise ValueError(f"unknown default country: {country!r}")
    if digits.startswith(code):
        return "+" + digits
    if digits.startswith("0"):
        return "+" + code + digits[1:]
    return "+" + code + digits


@dataclass(frozen=True)
class SMSResult:
    """The outcome of one send attempt."""

    to: str
    text: str
    provider: str
    message_id: Optional[str] = None
    status: str = "failed"  # sent | dry-run | failed
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status in ("sent", "dry-run")


class SMSSender(ABC):
    """The SPI. One method: send ``text`` to ``to``, return an :class:`SMSResult`."""

    name: str = "base"

    @abstractmethod
    def send(self, to: str, text: str) -> SMSResult: ...


class ConsoleSender(SMSSender):
    """Dry-run sender: prints the message, contacts nothing, costs nothing."""

    name = "console"

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdout

    def send(self, to: str, text: str) -> SMSResult:
        number = normalize_e164(to)
        print(f"SMS (dry-run, not sent) -> {number}: {text}", file=self._stream)
        return SMSResult(to=number, text=text, provider=self.name, status="dry-run")


def _post(url: str, headers: dict, data: bytes, timeout: float) -> tuple[bytes, int]:
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), response.getcode()


class AfricasTalkingSender(SMSSender):
    """Africa's Talking messaging API (``api.africastalking.com/version1/messaging``)."""

    name = "africastalking"
    url = "https://api.africastalking.com/version1/messaging"

    def __init__(self, username: str, api_key: str, sender_id: str = "") -> None:
        self.username = username
        self.api_key = api_key
        self.sender_id = sender_id
        self.timeout = 15.0

    def send(self, to: str, text: str) -> SMSResult:
        number = normalize_e164(to)
        payload = {"username": self.username, "to": number, "message": text}
        if self.sender_id:
            payload["from"] = self.sender_id
        body = urllib.parse.urlencode(payload).encode()
        headers = {
            "apiKey": self.api_key,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        try:
            raw, _ = _post(self.url, headers, body, self.timeout)
            recipients = json.loads(raw).get("SMSMessageData", {}).get("Recipients", [])
            if not recipients:
                return SMSResult(to=number, text=text, provider=self.name,
                                 status="failed", detail="no recipients in response")
            first = recipients[0]
            status = "sent" if str(first.get("status", "")).lower() == "success" else "failed"
            return SMSResult(to=number, text=text, provider=self.name,
                             message_id=first.get("messageId") or None,
                             status=status, detail=str(first.get("status", "")))
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
            return SMSResult(to=number, text=text, provider=self.name,
                             status="failed", detail=str(exc))


class TwilioSender(SMSSender):
    """Twilio Programmable Messaging (``/2010-04-01/Accounts/{sid}/Messages.json``)."""

    name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number
        self.timeout = 15.0

    def send(self, to: str, text: str) -> SMSResult:
        number = normalize_e164(to)
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        body = urllib.parse.urlencode({"To": number, "From": self.from_number, "Body": text}).encode()
        token = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode()).decode()
        headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        try:
            raw, _ = _post(url, headers, body, self.timeout)
            data = json.loads(raw)
            return SMSResult(to=number, text=text, provider=self.name,
                             message_id=data.get("sid"), status="sent",
                             detail=str(data.get("status", "")))
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
            return SMSResult(to=number, text=text, provider=self.name,
                             status="failed", detail=str(exc))


def sender_from_env(env=None) -> SMSSender:
    """Build the sender the environment asks for; ``ConsoleSender`` by default."""
    env = os.environ if env is None else env
    chosen = env.get("ADJUTANT_SMS_PROVIDER", "")
    if chosen == "console":
        return ConsoleSender()
    if (chosen in ("", "africastalking")
            and env.get("AFRICASTALKING_API_KEY") and env.get("AFRICASTALKING_USERNAME")):
        return AfricasTalkingSender(
            username=env["AFRICASTALKING_USERNAME"],
            api_key=env["AFRICASTALKING_API_KEY"],
            sender_id=env.get("AFRICASTALKING_SENDER_ID", ""),
        )
    if (chosen in ("", "twilio")
            and env.get("TWILIO_ACCOUNT_SID") and env.get("TWILIO_AUTH_TOKEN")
            and env.get("TWILIO_FROM_NUMBER")):
        return TwilioSender(
            account_sid=env["TWILIO_ACCOUNT_SID"],
            auth_token=env["TWILIO_AUTH_TOKEN"],
            from_number=env["TWILIO_FROM_NUMBER"],
        )
    return ConsoleSender()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print("usage: python -m adjutant.sms <to> <message>", file=sys.stderr)
        return 2
    result = sender_from_env().send(argv[0], argv[1])
    print(f"{result.provider}: {result.status}"
          + (f" ({result.message_id})" if result.message_id else "")
          + (f" — {result.detail}" if result.detail else ""))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
