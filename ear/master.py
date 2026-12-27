"""The card master's demand routes (docs/design.md, 「The card」).

No request to the master has a timeout: each ends at the answer, a refused or broken connection, or a
master gone, which the connection's keep-alive probes tell from one still answering.
"""

from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from .identity import Identity
from .said import with_detail

# The keep-alive probes on a connection to the master: quiet this many seconds before the first, this
# many seconds between them, and this many unanswered before the kernel calls the master gone. They
# tell a master whose machine fell silent from one still working, and never bound a live answer.
KEEP_IDLE_S = 30
KEEP_EVERY_S = 10
KEEP_MISSED = 3
# How long a demand stands at the master with no request of its call on it.
LEASE_MS = 30_000


class DemandError(Exception):
    """The card master refused the demand, with its reason."""


class Unreached(Exception):
    """The master was not reached, or answered as one that cannot serve now."""


def _error_text(answer: dict | None) -> str:
    """The sentence of a refusal's body, or its code where it carries no sentence."""
    if not isinstance(answer, dict):
        return ""
    for key in ("error", "code"):
        if isinstance(answer.get(key), str) and answer[key].strip():
            return answer[key].strip()
    return ""


def granted_node(demand: dict) -> str | None:
    """The node of the one card granted, where the demand is granted and its card not taken."""
    if demand.get("state") != "granted" or demand.get("taken"):
        return None
    cards = demand.get("cards")
    if not isinstance(cards, list) or not cards:
        return None
    name = cards[0].get("nodeName") if isinstance(cards[0], dict) else None
    return name.strip() if isinstance(name, str) and name.strip() else None


def held_open(demand: dict) -> bool:
    """Whether the master holds a read of the demand open: waiting on its service starting, no card taken.

    Any other demand short of its grant is answered at once, so the call pauses before it asks again.
    """
    reason = demand.get("reason")
    return (
        demand.get("state") == "waiting"
        and not demand.get("taken")
        and isinstance(reason, dict)
        and reason.get("code") == "starting"
    )


def waiting_reason(demand: dict) -> str:
    taken = demand.get("taken")
    if taken:
        return f"its card was taken by {taken}"
    reason = demand.get("reason")
    if isinstance(reason, dict) and reason.get("text"):
        return str(reason["text"])
    return f"the demand is {demand.get('state') or 'waiting'}"


def keep_probing(sock: socket.socket) -> None:
    """Turn the transport's keep-alive probes on for one connection to the master."""
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for name, value in (
        ("TCP_KEEPIDLE", KEEP_IDLE_S),
        ("TCP_KEEPINTVL", KEEP_EVERY_S),
        ("TCP_KEEPCNT", KEEP_MISSED),
    ):
        if hasattr(socket, name):
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)


class _ProbedConnection(http.client.HTTPConnection):
    """A connection with no timeout, its keep-alive probes on."""

    def connect(self) -> None:
        super().connect()
        keep_probing(self.sock)


class _ProbedSecureConnection(http.client.HTTPSConnection):
    """A secure connection with no timeout, its keep-alive probes on."""

    def connect(self) -> None:
        super().connect()
        keep_probing(self.sock)


class _ProbedHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_ProbedConnection, req)


class _ProbedSecureHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_ProbedSecureConnection, req, context=self._context)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_ProbedHandler, _ProbedSecureHandler, _NoRedirect)


class Master:
    """The card master's demand routes, at one address."""

    def __init__(self, address: str, identity: Identity):
        self.address = address.rstrip("/")
        self.identity = identity

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | None]:
        data = json.dumps(body).encode("utf-8") if body is not None else None

        def send(bearer: str | None) -> tuple[int, bytes]:
            headers = {"content-type": "application/json"} if data is not None else {}
            if bearer:
                headers["authorization"] = f"Bearer {bearer}"
            # The filler of a slot is sent the key, so no redirect of its is followed.
            request = urllib.request.Request(self.address + path, data=data, method=method, headers=headers)
            try:
                try:
                    with _OPENER.open(request) as answer:
                        return answer.status, answer.read()
                except urllib.error.HTTPError as why:
                    return why.code, why.read()
            except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as why:
                raise Unreached(f"the card master at {self.address} was not reached: {why}") from why

        status, read = send(self.identity.key)
        if status >= 500:
            raise Unreached(f"the card master at {self.address} answered {status}")
        if not read.strip():
            return status, None
        try:
            parsed = json.loads(read)
        except ValueError:
            parsed = None
        return status, parsed if isinstance(parsed, dict) else None

    def ask(self, service: str, work_key: str, ref: str) -> dict:
        status, answer = self._request(
            "POST",
            "/demands",
            {"serviceName": service, "count": 1, "workKey": work_key, "ref": ref, "leaseMs": LEASE_MS},
        )
        if status in (200, 201, 202) and isinstance(answer, dict) and answer.get("id"):
            return answer
        if status == 422:
            raise DemandError(
                with_detail(f"the card master places the service {service} on no node", _error_text(answer))
            )
        raise DemandError(
            with_detail(f"the card master refused the demand for {service} ({status})", _error_text(answer))
        )

    def read(self, demand_id: int, hold_ms: int) -> dict | None:
        """The demand as the master holds it, its answer held open while it waits; None where gone."""
        query = urllib.parse.urlencode({"waitMs": hold_ms})
        status, answer = self._request("GET", f"/demands/{demand_id}?{query}")
        if status == 404:
            return None
        if status == 200 and isinstance(answer, dict):
            return answer
        raise DemandError(
            with_detail(f"the card master answered the demand {demand_id} with {status}", _error_text(answer))
        )

    def keep(self, demand_id: int) -> None:
        """Keep the demand's lease; what the demand says is left to the call's own reads."""
        self._request("GET", f"/demands/{demand_id}")

    def find(self, work_key: str) -> dict | None:
        """The demand the master holds under a work key, where one stands."""
        status, answer = self._request("GET", "/demands")
        if status != 200 or not isinstance(answer, dict):
            raise Unreached(f"the card master at {self.address} listed no demands ({status})")
        items = answer.get("items")
        for one in items if isinstance(items, list) else []:
            if isinstance(one, dict) and one.get("workKey") == work_key and one.get("id"):
                return one
        return None

    def give_back(self, demand_id: int) -> None:
        status, answer = self._request("DELETE", f"/demands/{demand_id}")
        if status in (200, 204, 404):
            return
        raise Unreached(
            with_detail(f"the card master did not take the demand {demand_id} back ({status})", _error_text(answer))
        )
