import io

import pytest


def say(client, fake_groq, text, instruction):
    fake_groq.will_answer(instruction)
    return client.post("/transcribe", json={"transcription": text})


def test_create_by_voice_text_then_list(client, fake_groq):
    r = say(client, fake_groq, "añade comprar leche", {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}})
    assert r.status_code == 200
    body = r.json()
    assert body["transcription"] == "añade comprar leche"
    assert body["instruction"]["method"] == "POST"
    assert body["result"] == {"id": 1, "title": "Comprar leche", "done": False}
    r = say(client, fake_groq, "qué tengo", {"endpoint": "/tasks", "method": "GET", "params": {}})
    assert r.json()["result"] == [{"id": 1, "title": "Comprar leche", "done": False}]


def test_complete_update_delete_by_voice(client, fake_groq):
    client.post("/tasks", json={"title": "Comprar leche"})
    r = say(client, fake_groq, "hecha", {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 1, "done": True}})
    assert r.json()["result"]["done"] is True
    r = say(client, fake_groq, "renombra", {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 1, "title": "Comprar pan"}})
    assert r.json()["result"]["title"] == "Comprar pan"
    r = say(client, fake_groq, "reemplaza", {"endpoint": "/tasks/{task_id}", "method": "PUT", "params": {"task_id": 1, "title": "Otra", "done": False}})
    assert r.json()["result"] == {"id": 1, "title": "Otra", "done": False}
    r = say(client, fake_groq, "borra", {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": 1}})
    assert r.status_code == 200 and client.get("/tasks").json() == []


def test_task_id_as_string_or_in_path_is_accepted(client, fake_groq):
    client.post("/tasks", json={"title": "A"})
    r = say(client, fake_groq, "x", {"endpoint": "/tasks/1", "method": "PATCH", "params": {"done": True}})
    assert r.json()["result"]["done"] is True
    r = say(client, fake_groq, "x", {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": "1"}})
    assert r.status_code == 200


def test_unknown_task_is_404(client, fake_groq):
    r = say(client, fake_groq, "x", {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": 42}})
    assert r.status_code == 404


@pytest.mark.parametrize("instruction", [
    {"endpoint": "/unknown", "method": "GET", "params": {}},
    {"endpoint": "/users", "method": "GET", "params": {}},
    {"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": None}},
    {"endpoint": "/tasks", "method": "POST", "params": {}},
    {"endpoint": "/tasks", "method": "DELETE", "params": {}},
    {"endpoint": "/tasks/{task_id}", "method": "PATCH", "params": {"task_id": 1}},
])
def test_unusable_instructions_are_422_and_change_nothing(client, fake_groq, instruction):
    client.post("/tasks", json={"title": "A"})
    r = say(client, fake_groq, "x", instruction)
    assert r.status_code == 422
    assert client.get("/tasks").json() == [{"id": 1, "title": "A", "done": False}]


def test_audio_upload_is_transcribed_then_routed(client, fake_groq):
    fake_groq.transcript = "  añade comprar leche  "
    fake_groq.will_answer({"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}})
    r = client.post(
        "/transcribe",
        files={"file": ("command.webm", io.BytesIO(b"audio-falso"), "audio/webm")},
        data={"language": "es"},
    )
    assert r.status_code == 200
    assert r.json()["transcription"] == "añade comprar leche"
    audio_call = fake_groq.calls[0]
    assert audio_call["language"] == "es" and audio_call["file"][0] == "command.webm"


def test_audio_with_no_speech_is_422(client, fake_groq):
    fake_groq.transcript = "   "
    r = client.post("/transcribe", files={"file": ("c.webm", io.BytesIO(b"x"), "audio/webm")})
    assert r.status_code == 422


def test_bad_language_code_is_400(client, fake_groq):
    r = client.post("/transcribe", files={"file": ("c.webm", io.BytesIO(b"x"), "audio/webm")}, data={"language": "español!"})
    assert r.status_code == 400


def test_empty_audio_is_400(client, fake_groq):
    r = client.post("/transcribe", files={"file": ("c.webm", io.BytesIO(b""), "audio/webm")})
    assert r.status_code == 400


def test_transcribe_rejects_other_content_types(client, fake_groq):
    assert client.post("/transcribe", content="hola", headers={"content-type": "text/plain"}).status_code == 415
    assert client.post("/transcribe", json={}).status_code == 422


def test_cors_allows_the_frontend_origin_only(client):
    ok = client.options("/transcribe", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    bad = client.options("/transcribe", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_healthcheck(client):
    assert client.get("/").json() == {"status": "ok"}
