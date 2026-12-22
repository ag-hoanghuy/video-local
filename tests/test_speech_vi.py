"""Tests for `--asr-lang vi` in rea-video (Vietnamese speech with Whisper turbo). sherpa-onnx is replaced by a
stand-in, so no model and no network are needed.

Run with capsule-cinema's Python:  capsule-cinema\\.venv\\Scripts\\python.exe -m pytest tests
"""

from __future__ import annotations

import sys
import types
import unicodedata
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rea-video"))

from rea_video import speech  # noqa: E402
from rea_video.util import ASR_LANGS  # noqa: E402

LINE = "Xin chào, hôm nay mình nấu cá kho làng Vũ Đại."


class FakeRecognizer:
    calls: list[tuple[str, dict]] = []
    options: list[tuple[str, str]] = []

    @classmethod
    def from_whisper(cls, **kw):
        cls.calls.append(("whisper", kw))
        return cls()

    @classmethod
    def from_sense_voice(cls, **kw):
        cls.calls.append(("sense_voice", kw))
        return cls()

    def create_stream(self):
        return types.SimpleNamespace(set_option=lambda k, v: self.options.append((k, v)), accept_waveform=lambda sr, x: None, result=types.SimpleNamespace(text=LINE))

    def decode_stream(self, st):
        pass


@pytest.fixture
def fake(monkeypatch, tmp_path):
    FakeRecognizer.calls, FakeRecognizer.options = [], []
    monkeypatch.setitem(sys.modules, "sherpa_onnx", types.SimpleNamespace(OfflineRecognizer=FakeRecognizer))
    monkeypatch.delenv("REA_ASR_LANG", raising=False)
    monkeypatch.setattr(speech, "_sherpa_version", lambda: (2, 0, 4))
    monkeypatch.setattr(speech, "available", lambda: True)
    monkeypatch.setattr(speech, "extract_audio", lambda a, sr: np.zeros(sr * 4, dtype=np.float32))
    monkeypatch.setattr(speech, "_stretches", lambda x, vad: [(0.5, np.zeros(speech.SR * 3, dtype=np.float32))])
    monkeypatch.setattr(speech, "ensure_vi_models", lambda: (tmp_path, tmp_path / "vad"))
    monkeypatch.setattr(speech, "ensure_models", lambda: (tmp_path / "m", tmp_path / "t", tmp_path / "vad"))
    return FakeRecognizer


def test_vi_uses_whisper_in_vietnamese(fake):
    got = speech.transcribe("a.wav", language="vi")
    assert got["ok"] and got["language"] == "vi" and "whisper" in got["engine"]
    assert got["lines"] == [{"start": 0.5, "end": 3.5, "text": LINE}]
    name, kw = fake.calls[0]
    assert name == "whisper" and kw["language"] == "vi" and kw["task"] == "transcribe"
    assert fake.options == [("max_tokens_per_second", "20")]  # at the default of 6 every line is cut short
    assert kw["encoder"].endswith("turbo-encoder.int8.onnx") and kw["decoder"].endswith("turbo-decoder.int8.onnx")


def test_asr_lang_option_reaches_the_recognizer(fake, monkeypatch):
    assert "vi" in ASR_LANGS
    monkeypatch.setenv("REA_ASR_LANG", "vi")
    assert speech.transcribe("a.wav")["language"] == "vi"


def test_default_is_still_sensevoice(fake):
    got = speech.transcribe("a.wav")
    assert "sensevoice" in got["engine"] and [c[0] for c in fake.calls] == ["sense_voice"]
    assert fake.options == []


def test_words_with_vietnamese_accents_count_once():
    text = "nghệ thuật ẩm thực Việt Nam"
    assert speech._size(text) == 6
    assert speech._size(unicodedata.normalize("NFD", text)) == 6
    assert speech._size("the quick brown fox") == 4 and speech._size("你好吗") == 3


def test_a_line_written_twice_is_kept_once():
    assert speech._once(f"{LINE} {LINE}") == LINE
    assert speech._once(f"{LINE} {LINE} {LINE}") == LINE
    for real in (LINE, "nhanh lên nhanh lên", "", f"{LINE} Xin chào."):
        assert speech._once(real) == real


def test_settle_keeps_vietnamese_lines():
    heard = {"ok": True, "language": "vi", "lines": [{"start": 0, "end": 2, "text": LINE}, {"start": 3, "end": 4, "text": "Ừ."}]}
    speech.settle(heard, {"present": True}, 10.0)
    assert len(heard["lines"]) == 2 and "dropped" not in heard


def test_an_old_sherpa_is_refused_not_cut_short(fake, monkeypatch):
    monkeypatch.setattr(speech, "_sherpa_version", lambda: (1, 13, 8))
    got = speech.transcribe("a.wav", language="vi")
    assert got["ok"] is False and "too old" in got["reason"]


def test_a_failed_download_does_not_stop_the_breakdown(fake, monkeypatch):
    def offline():
        raise OSError("checksum mismatch")

    monkeypatch.setattr(speech, "ensure_vi_models", offline)
    got = speech.transcribe("a.wav", language="vi")
    assert got["ok"] is False and "checksum" in got["reason"]
