"""Foto di chi suona: il primo fotogramma subito nella cartella delle opzioni, poi quello
migliore dopo SNAPSHOT_DELAY sullo stesso file (0 = solo il primo)."""
from __future__ import annotations

import asyncio
import os
import tempfile

from custom_components.vimar_intercom import frame_grabber  # noqa: E402
from custom_components.vimar_intercom import hub as hub_mod

R = hub_mod.R
NAME = "squillo_20260927_101500.jpg"
PRIMA, DOPO = b"\xff\xd8PRIMA\xff\xd9", b"\xff\xd8DOPO\xff\xd9"


def _run(monkeypatch, first, better=DOPO, delay=0):
    folder = os.path.join(tempfile.mkdtemp(), "citofono")
    monkeypatch.setattr(R, "SNAPSHOT_DIR", folder)
    monkeypatch.setattr(R, "SNAPSHOT_DELAY", delay)
    asked = []

    async def _wait(timeout=6, after=0):
        asked.append(after)
        return better if after else first

    monkeypatch.setattr(frame_grabber, "wait_frame", _wait)
    hub = hub_mod.VimarIntercomHub()
    asyncio.run(hub._save_ring_photo(NAME))
    return folder, hub, asked


def test_salva_subito_la_prima_foto_e_ultimo_squillo(monkeypatch):
    folder, hub, asked = _run(monkeypatch, PRIMA)
    assert sorted(os.listdir(folder)) == [NAME, "ultimo_squillo.jpg"]
    assert open(os.path.join(folder, NAME), "rb").read() == PRIMA
    assert asked == [0], "con delay 0 non si aspetta una foto migliore"
    media = hub.ring_media()
    assert hub.stats["last_photo"] == NAME and media["foto"] == os.path.join(folder, NAME)
    assert media["foto_url"] == f"/api/vimar_intercom/rings/{NAME}?v={hub.stats['last_photo_v']}"
    assert media["clip"] is None and media["clip_url"] is None


def test_dopo_il_delay_la_foto_migliore_sostituisce_la_prima(monkeypatch):
    folder, hub, asked = _run(monkeypatch, PRIMA, delay=0.2)
    assert asked == [0, 1], "la seconda foto è un fotogramma dopo il primo (scuro)"
    for n in (NAME, "ultimo_squillo.jpg"):
        assert open(os.path.join(folder, n), "rb").read() == DOPO
    assert hub.stats["last_photo_v"] and hub.ring_media()["foto_url"].endswith(f"?v={hub.stats['last_photo_v']}")


def test_stessa_foto_dopo_il_delay_non_riscrive(monkeypatch):
    """Squillo finito prima del secondo IDR: wait_frame ridà la prima, niente riscrittura."""
    folder, hub, _ = _run(monkeypatch, PRIMA, better=PRIMA, delay=0.1)
    assert open(os.path.join(folder, NAME), "rb").read() == PRIMA


def test_senza_anteprima_non_salva(monkeypatch):
    folder, hub, _ = _run(monkeypatch, None)
    assert not os.path.exists(folder) and hub.stats["last_photo"] is None


def test_delayed_photo_does_not_overwrite_after_ring_ends_for_outgoing_view(monkeypatch):
    """If a ring ends and an outgoing view starts during SNAPSHOT_DELAY, the
    ring's delayed refinement must not overwrite ultimo_squillo.jpg with a
    frame from the unrelated outgoing view."""
    folder = os.path.join(tempfile.mkdtemp(), "citofono")
    monkeypatch.setattr(R, "SNAPSHOT_DIR", folder)
    monkeypatch.setattr(R, "SNAPSHOT_DELAY", 0.08)

    async def _wait(timeout=6, after=0):
        return DOPO if after else PRIMA

    monkeypatch.setattr(frame_grabber, "wait_frame", _wait)
    hub = hub_mod.VimarIntercomHub()

    async def run():
        hub._ring_gen = 1
        hub._photo_gen = 1
        task = asyncio.create_task(hub._save_ring_photo(NAME))
        await asyncio.sleep(0.02)
        # Ring ends and an outgoing view opens while SNAPSHOT_DELAY is sleeping.
        await hub._handle_broadcast("ring_ended", "Squillo scaduto")
        await task

    asyncio.run(run())
    for n in (NAME, "ultimo_squillo.jpg"):
        assert open(os.path.join(folder, n), "rb").read() == PRIMA


def test_stale_ring_clip_done_does_not_overwrite_newer_ring(monkeypatch):
    """A slow AAC remux callback from ring 1 must not clobber last_clip after
    ring 2 has started."""
    hub = hub_mod.VimarIntercomHub()
    hub._ring_gen = 2
    hub._clip_done("/tmp/x/squillo_2.mp4", gen=2)
    assert hub.stats["last_clip"] == "squillo_2.mp4"
    # Ring 1's clip finishes late: ignored.
    hub._clip_done("/tmp/x/squillo_1.mp4", gen=1)
    assert hub.stats["last_clip"] == "squillo_2.mp4"
