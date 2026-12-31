import base64
import io
import urllib.error

import pytest

from app import create_app, tamil_speech
from app.rules import evaluate
from app.store import Store
from app.tamil_speech import SarvamError, chunk_text


class FakeSarvam:
    """Stand-in for the Sarvam API; returns response shapes from the API docs."""

    def __init__(self):
        self.calls = []

    def __call__(self, path, payload, timeout=60):
        self.calls.append((path, payload))
        if path == "/translate":
            return {"translated_text": "தமிழ் சுருக்கம்.", "source_language_code": "en-IN", "request_id": None}
        if path == "/text-to-speech":
            return {"audios": [base64.b64encode(b"ID3-fake-mp3").decode()], "request_id": None}
        raise AssertionError(path)


@pytest.fixture
def fake_sarvam(monkeypatch):
    fake = FakeSarvam()
    monkeypatch.setattr(tamil_speech, "_post", fake)
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    return fake


def _store_analysis(tmp_path):
    store = Store(tmp_path / "analyses")
    result = evaluate({"ldl": {"value": 146, "name": "LDL", "flag": "High"}}, {"sex": "male"})
    return store.save({"files": [], "profile": {}, "analytes": [], "result": result})


def test_chunk_text_respects_limit_and_keeps_all_words():
    text = " ".join(f"Sentence number {i} about cholesterol and blood sugar." for i in range(200))
    chunks = chunk_text(text, 300)
    assert all(len(c) <= 300 for c in chunks)
    assert " ".join(chunks).split() == text.split()


def test_chunk_text_splits_long_run_without_spaces():
    assert [len(c) for c in chunk_text("x" * 2500, 1000)] == [1000, 1000, 500]


def test_translate_then_synthesize_uses_documented_fields(fake_sarvam):
    tamil_text, audio = tamil_speech.english_to_tamil_speech("Key observations. Please review.")
    assert tamil_text == "தமிழ் சுருக்கம்."
    assert audio == b"ID3-fake-mp3"

    (t_path, t_body), (s_path, s_body) = fake_sarvam.calls
    assert t_path == "/translate"
    assert t_body["source_language_code"] == "en-IN" and t_body["target_language_code"] == "ta-IN"
    assert s_path == "/text-to-speech"
    assert s_body["language_code"] == "ta-IN"
    assert s_body["text"] == "தமிழ் சுருக்கம்."
    assert s_body["output_audio_codec"] == "mp3"


def test_missing_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(SarvamError, match="SARVAM_API_KEY"):
        tamil_speech._api_key()


def _failing(status, body):
    def failing_urlopen(*args, **kwargs):
        raise urllib.error.HTTPError("url", status, "err", {}, io.BytesIO(body))
    return failing_urlopen


def test_http_error_message_does_not_echo_body(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(tamil_speech.urllib.request, "urlopen",
                        _failing(429, b'{"error": {"code": "rate_limit", "message": "private text"}}'))
    with pytest.raises(SarvamError) as info:
        tamil_speech._post("/translate", {})
    msg = str(info.value)
    assert "429" in msg and "rate_limit" in msg and "private" not in msg


def test_403_message_explains_key_and_access(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(tamil_speech.urllib.request, "urlopen", _failing(403, b'{"error": {"code": "forbidden"}}'))
    with pytest.raises(SarvamError) as info:
        tamil_speech._post("/translate", {})
    msg = str(info.value)
    assert "rejected" in msg and "SARVAM_API_KEY" in msg and "forbidden" in msg


def test_tamil_endpoint_returns_text_and_audio(tmp_path, fake_sarvam):
    client = create_app(data_dir=tmp_path / "analyses").test_client()
    aid = _store_analysis(tmp_path)

    r = client.post(f"/analysis/{aid}/tamil")
    assert r.status_code == 200
    body = r.get_json()
    assert body["text"] == "தமிழ் சுருக்கம்."
    assert base64.b64decode(body["audio"]) == b"ID3-fake-mp3"
    # Only the summary text is sent; no patient identifiers.
    sent = " ".join(str(p) for _, p in fake_sarvam.calls)
    assert "Lakshminarayanan" not in sent and "1972" not in sent


def test_tamil_endpoint_503_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    client = create_app(data_dir=tmp_path / "analyses").test_client()
    aid = _store_analysis(tmp_path)

    r = client.post(f"/analysis/{aid}/tamil")
    assert r.status_code == 503
    assert "SARVAM_API_KEY" in r.get_json()["error"]


def test_analysis_page_has_tamil_button(tmp_path):
    client = create_app(data_dir=tmp_path / "analyses").test_client()
    aid = _store_analysis(tmp_path)
    page = client.get(f"/analysis/{aid}").data.decode()
    assert 'id="speak-ta"' in page
    assert f"/analysis/{aid}/tamil" in page
