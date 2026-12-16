import groq
import httpx
import pytest

REQ = httpx.Request("POST", "https://api.groq.com/test")


def raising(exc):
    def _raise(**kwargs):
        raise exc
    return _raise


def make(status_code):
    resp = httpx.Response(status_code, request=REQ)
    cls = {401: groq.AuthenticationError, 429: groq.RateLimitError, 500: groq.InternalServerError}[status_code]
    return cls("boom", response=resp, body=None)


@pytest.mark.parametrize("exc, expected", [
    (groq.APITimeoutError(request=REQ), 504),
    (groq.APIConnectionError(request=REQ), 502),
    (make(401), 502),
    (make(429), 503),
    (make(500), 502),
])
def test_groq_failures_become_clean_http_errors(client, fake_groq, exc, expected):
    fake_groq.chat.completions.create = raising(exc)
    r = client.post("/instruction", json={"transcription": "lista"})
    assert r.status_code == expected
    assert "test-key-not-real" not in r.text


def test_audio_failure_is_clean_too(client, fake_groq):
    import io
    fake_groq.audio.transcriptions.create = raising(groq.APITimeoutError(request=REQ))
    r = client.post("/transcribe", files={"file": ("c.webm", io.BytesIO(b"x"), "audio/webm")})
    assert r.status_code == 504
