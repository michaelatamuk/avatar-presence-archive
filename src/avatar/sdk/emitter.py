"""Small sync/async emitters. They only build protocol messages and POST them to Avatar."""

from __future__ import annotations

import contextlib
from typing import Any

import httpx

from avatar.domain.errors import AvatarError
from avatar.domain.limits import CLIENT_PATTERN, RUN_ID_PATTERN
from avatar.domain.states import CHIP_KINDS, CHIP_STATUSES, MOODS, REACTIONS, STATES
from avatar.protocol.codec import make_message

_UNSET: Any = object()


class PresenceClientError(Exception):
    """Ingest rejected a message or the local server was unreachable."""

    def __init__(self, message: str, *, code: str = "client_error", status_code: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def make_chip(
    chip_id: str,
    kind: str,
    label: str,
    status: str,
    detail: str | None = None,
) -> dict[str, Any]:
    chip: dict[str, Any] = {"id": chip_id, "kind": kind, "label": label, "status": status}
    if detail is not None:
        chip["detail"] = detail
    return chip


def make_speech(text: str, *, mode: str = "replace", lang: str | None = None) -> dict[str, Any]:
    speech: dict[str, Any] = {"text": text, "mode": mode}
    if lang is not None:
        speech["lang"] = lang
    return speech


def make_source(adapter: str, event: str | None = None) -> dict[str, Any]:
    source: dict[str, Any] = {"adapter": adapter}
    if event is not None:
        source["event"] = event
    return source


class _Builder:
    """Sequence/state-tracking message builder shared by sync and async emitters."""

    def __init__(self, run_id: str, client: str = "sdk") -> None:
        if not RUN_ID_PATTERN.match(run_id) or ".." in run_id:
            raise ValueError("Invalid run id.")
        if not CLIENT_PATTERN.match(client):
            raise ValueError("Invalid client name.")
        self.run_id = run_id
        self.client = client
        self.seq = 0
        self.closed = False
        self.state = "idle"

    def send(
        self,
        state: str,
        *,
        mood: Any = _UNSET,
        reaction: Any = _UNSET,
        speech: Any = _UNSET,
        detail: Any = _UNSET,
        chips: Any = _UNSET,
        chips_remove: Any = _UNSET,
        run_title: Any = _UNSET,
        source: Any = _UNSET,
    ) -> dict[str, Any]:
        if self.closed:
            raise ValueError("The run is already closed by this emitter.")
        if state not in STATES:
            raise ValueError(f"Unknown state: {state}")
        if mood is not _UNSET and any(item not in MOODS for item in mood):
            raise ValueError("Unknown mood.")
        if reaction is not _UNSET and reaction.get("name") not in REACTIONS:
            raise ValueError("Unknown reaction.")
        fields: dict[str, Any] = {"state": state}
        for name, value in (
            ("mood", mood),
            ("reaction", reaction),
            ("speech", speech),
            ("detail", detail),
            ("chips", chips),
            ("chips_remove", chips_remove),
            ("run_title", run_title),
            ("source", source),
        ):
            if value is not _UNSET:
                fields[name] = value
        message = make_message("presence", self.run_id, seq=self.seq, **fields)
        self.seq += 1
        self.state = state
        return message

    def bye(self, reason: str | None = None) -> dict[str, Any]:
        if self.closed:
            raise ValueError("The run is already closed by this emitter.")
        fields: dict[str, Any] = {}
        if reason is not None:
            fields["reason"] = reason
        message = make_message("bye", self.run_id, seq=self.seq, **fields)
        self.seq += 1
        self.closed = True
        return message


def _response_error(response: Any) -> PresenceClientError:
    status = int(response.status_code)
    code = "http_error"
    message = f"Avatar returned HTTP {status}."
    with contextlib.suppress(Exception):
        body = response.json()
        err = body.get("error", {}) if isinstance(body, dict) else {}
        code = str(err.get("code") or code)
        message = str(err.get("message") or message)
    return PresenceClientError(message, code=code, status_code=status)


def _client_error(exc: Exception) -> PresenceClientError:
    if isinstance(exc, httpx.HTTPError):
        return PresenceClientError("Avatar is not reachable.", code="unreachable")
    if isinstance(exc, AvatarError):
        return PresenceClientError(exc.message, code=exc.code, status_code=exc.status_code)
    return PresenceClientError("Avatar is not reachable.", code="unreachable")


class PresenceEmitter:
    """Blocking SDK emitter. Safe for scripts, CLIs, and tests."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8790",
        run_id: str = "local-script",
        *,
        client: str = "sdk",
        timeout: float = 10.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._builder = _Builder(run_id, client)
        self.base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(base_url=self.base_url, timeout=timeout)

    @property
    def run_id(self) -> str:
        return self._builder.run_id

    @property
    def seq(self) -> int:
        return self._builder.seq

    @property
    def state(self) -> str:
        return self._builder.state

    @property
    def closed(self) -> bool:
        return self._builder.closed

    def _post(self, message: dict[str, Any]) -> dict[str, Any]:
        path = f"/api/runs/{message['run_id']}/messages"
        headers = {"X-Avatar-Client": self._builder.client}
        for attempt in range(2):
            try:
                response = self._http.post(path, json=message, headers=headers)
                if response.status_code >= 400:
                    raise _response_error(response)
                data = response.json()
                return data if isinstance(data, dict) else {"ok": True}
            except PresenceClientError:
                raise
            except httpx.TransportError as exc:
                if attempt == 1:
                    raise _client_error(exc) from exc
            except (httpx.HTTPError, ValueError) as exc:
                raise _client_error(exc) from exc
        raise PresenceClientError("Avatar is not reachable.", code="unreachable")  # pragma: no cover

    def send(self, state: str, **kwargs: Any) -> dict[str, Any]:
        return self._post(self._builder.send(state, **kwargs))

    set_state = send

    def react(self, name: str, **kwargs: Any) -> dict[str, Any]:
        return self._post(self._builder.send(self._builder.state, reaction={"name": name}, **kwargs))

    def speak(
        self, text: str, *, mode: str = "replace", lang: str | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        return self._post(
            self._builder.send(self._builder.state, speech=make_speech(text, mode=mode, lang=lang), **kwargs)
        )

    def chip(
        self,
        chip_id: str,
        kind: str,
        label: str,
        status: str,
        detail: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if kind not in CHIP_KINDS or status not in CHIP_STATUSES:
            raise ValueError("Unknown chip kind or status.")
        chip = make_chip(chip_id, kind, label, status, detail)
        return self._post(self._builder.send(self._builder.state, chips=[chip], **kwargs))

    def remove_chips(self, chip_ids: list[str], **kwargs: Any) -> dict[str, Any]:
        return self._post(self._builder.send(self._builder.state, chips_remove=list(chip_ids), **kwargs))

    def bye(self, reason: str | None = None) -> dict[str, Any]:
        return self._post(self._builder.bye(reason))

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> PresenceEmitter:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class AsyncPresenceEmitter:
    """Async SDK emitter used by the openJiuwen adapter and JiuwenSwarm bridge."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8790",
        run_id: str = "local-script",
        *,
        client: str = "sdk",
        timeout: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._builder = _Builder(run_id, client)
        self.base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    @property
    def run_id(self) -> str:
        return self._builder.run_id

    @property
    def seq(self) -> int:
        return self._builder.seq

    @property
    def state(self) -> str:
        return self._builder.state

    @property
    def closed(self) -> bool:
        return self._builder.closed

    async def _post(self, message: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/api/runs/{message['run_id']}/messages"
        headers = {"X-Avatar-Client": self._builder.client}
        for attempt in range(2):
            try:
                response = await self._http.post(url, json=message, headers=headers)
                if response.status_code >= 400:
                    raise _response_error(response)
                data = response.json()
                return data if isinstance(data, dict) else {"ok": True}
            except PresenceClientError:
                raise
            except httpx.TransportError as exc:
                if attempt == 1:
                    raise _client_error(exc) from exc
            except (httpx.HTTPError, ValueError) as exc:
                raise _client_error(exc) from exc
        raise PresenceClientError("Avatar is not reachable.", code="unreachable")  # pragma: no cover

    async def send(self, state: str, **kwargs: Any) -> dict[str, Any]:
        return await self._post(self._builder.send(state, **kwargs))

    async def react(self, name: str, **kwargs: Any) -> dict[str, Any]:
        return await self._post(self._builder.send(self._builder.state, reaction={"name": name}, **kwargs))

    async def speak(
        self,
        text: str,
        *,
        mode: str = "replace",
        lang: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return await self._post(
            self._builder.send(self._builder.state, speech=make_speech(text, mode=mode, lang=lang), **kwargs)
        )

    async def chip(
        self,
        chip_id: str,
        kind: str,
        label: str,
        status: str,
        detail: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if kind not in CHIP_KINDS or status not in CHIP_STATUSES:
            raise ValueError("Unknown chip kind or status.")
        return await self._post(
            self._builder.send(
                self._builder.state, chips=[make_chip(chip_id, kind, label, status, detail)], **kwargs
            )
        )

    async def remove_chips(self, chip_ids: list[str], **kwargs: Any) -> dict[str, Any]:
        return await self._post(
            self._builder.send(self._builder.state, chips_remove=list(chip_ids), **kwargs)
        )

    async def bye(self, reason: str | None = None) -> dict[str, Any]:
        return await self._post(self._builder.bye(reason))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def __aenter__(self) -> AsyncPresenceEmitter:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()
