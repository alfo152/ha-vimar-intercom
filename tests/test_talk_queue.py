"""The voice queued for the panel is capped, so the delay cannot build up."""

from custom_components.vimar_intercom import media_handler as media


def test_a_burst_keeps_only_the_newest_80_ms(monkeypatch):
    proto = media.RTPAudioProtocol()
    proto.remote_addr = ("198.51.100.7", 40000)
    monkeypatch.setattr(media, "audio_proto", proto)
    for i in range(50):                       # 1 s of voice at once (20 ms blocks)
        media.send_audio(bytes([i]) * 320)
    assert len(proto.tx_buf) == media._TX_MAX == 640
    assert proto.tx_buf[-1] == media.ulaw_encode(bytes([49]) * 2)[0], "newest kept"


def test_homehub_60ms_bursts_do_not_clip_opening_syllables(monkeypatch):
    """Home Hubs relaying remote HomeKit views negotiate 60 ms Opus packets
    (480 B μ-law per burst). With the default 640 B cap, two 60 ms bursts back
    to back clipped 320 B (40 ms = 33%); tx_cap_for(60) holds two bursts plus
    one 20 ms pacer slot (1120 B) with zero clipping while keeping 20 ms at 640 B."""
    assert media.tx_cap_for(20) == 640
    assert media.tx_cap_for(40) == 800
    assert media.tx_cap_for(60) == 1120

    proto = media.RTPAudioProtocol()
    proto.remote_addr = ("198.51.100.7", 40000)
    monkeypatch.setattr(media, "audio_proto", proto)
    cap = media.tx_cap_for(60)
    # Two 60 ms bursts (960 samples = 1920 PCM bytes -> 960 μ-law bytes) arrive together
    # due to Wi-Fi / HomeHub jitter or voice-decoder startup flush.
    for burst in (1, 2):
        media.send_audio(bytes([burst]) * 960, max_bytes=cap)
    assert len(proto.tx_buf) == 960, "neither 60 ms burst was clipped"
    # Standing backlog is still tightly bounded at 140 ms (1120 B).
    for burst in range(3, 10):
        media.send_audio(bytes([burst]) * 960, max_bytes=cap)
    assert len(proto.tx_buf) == 1120
