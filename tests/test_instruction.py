import json

from src.app.services.groq_service import SYSTEM_PROMPT


def test_instruction_returns_llm_routing_json(client, fake_groq):
    fake_groq.will_answer({"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}})
    r = client.post("/instruction", json={"transcription": "añade comprar leche a mi lista"})
    assert r.status_code == 200
    assert r.json() == {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}}


def test_instruction_does_not_execute_anything(client, fake_groq):
    fake_groq.will_answer({"endpoint": "/tasks", "method": "POST", "params": {"title": "X"}})
    client.post("/instruction", json={"transcription": "añade x"})
    assert client.get("/tasks").json() == []


def test_request_uses_json_mode_and_zero_temperature(client, fake_groq):
    fake_groq.will_answer({"endpoint": "/tasks", "method": "GET", "params": {}})
    client.post("/instruction", json={"transcription": "qué tengo"})
    call = fake_groq.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    assert call["temperature"] == 0
    assert call["messages"][0]["content"] == SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT


def test_current_tasks_are_sent_so_the_llm_can_resolve_ids(client, fake_groq):
    client.post("/tasks", json={"title": "Comprar leche"})
    fake_groq.will_answer({"endpoint": "/tasks/{task_id}", "method": "DELETE", "params": {"task_id": 1}})
    client.post("/instruction", json={"transcription": "borra la de la leche"})
    user_msg = fake_groq.calls[0]["messages"][1]["content"]
    assert json.dumps({"id": 1, "title": "Comprar leche", "done": False}) in user_msg


def test_method_is_normalised_to_upper_case(client, fake_groq):
    fake_groq.will_answer({"endpoint": "/tasks", "method": "get", "params": None})
    r = client.post("/instruction", json={"transcription": "lista"})
    assert r.json() == {"endpoint": "/tasks", "method": "GET", "params": {}}


def test_invalid_json_is_retried_once_then_succeeds(client, fake_groq):
    fake_groq.will_answer("esto no es json", {"endpoint": "/tasks", "method": "GET", "params": {}})
    r = client.post("/instruction", json={"transcription": "lista"})
    assert r.status_code == 200 and len(fake_groq.calls) == 2


def test_invalid_json_twice_is_502(client, fake_groq):
    fake_groq.will_answer("no json", '{"endpoint": 5}')
    r = client.post("/instruction", json={"transcription": "lista"})
    assert r.status_code == 502


def test_empty_transcription_is_422(client, fake_groq):
    assert client.post("/instruction", json={"transcription": ""}).status_code == 422
    assert client.post("/instruction", json={}).status_code == 422
    assert fake_groq.calls == []
