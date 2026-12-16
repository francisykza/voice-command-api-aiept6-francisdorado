def test_empty_list(client):
    r = client.get("/tasks")
    assert r.status_code == 200 and r.json() == []


def test_create_returns_201_and_task_with_id(client):
    r = client.post("/tasks", json={"title": "Comprar leche"})
    assert r.status_code == 201
    assert r.json() == {"id": 1, "title": "Comprar leche", "done": False}


def test_create_with_done_true(client):
    r = client.post("/tasks", json={"title": "Ya hecha", "done": True})
    assert r.json()["done"] is True


def test_create_requires_non_empty_title(client):
    assert client.post("/tasks", json={}).status_code == 422
    assert client.post("/tasks", json={"title": ""}).status_code == 422
    assert client.post("/tasks", json={"title": "   "}).status_code == 422


def test_ids_are_unique_and_never_reused_after_delete(client):
    client.post("/tasks", json={"title": "A"})
    client.post("/tasks", json={"title": "B"})
    client.delete("/tasks/2")
    r = client.post("/tasks", json={"title": "C"})
    assert r.json()["id"] == 3
    assert [t["id"] for t in client.get("/tasks").json()] == [1, 3]


def test_put_replaces_whole_task(client):
    client.post("/tasks", json={"title": "A"})
    r = client.put("/tasks/1", json={"title": "Nueva", "done": True})
    assert r.status_code == 200
    assert r.json() == {"id": 1, "title": "Nueva", "done": True}


def test_put_requires_both_fields(client):
    client.post("/tasks", json={"title": "A"})
    assert client.put("/tasks/1", json={"title": "Nueva"}).status_code == 422


def test_patch_done_only_keeps_title(client):
    client.post("/tasks", json={"title": "A"})
    r = client.patch("/tasks/1", json={"done": True})
    assert r.json() == {"id": 1, "title": "A", "done": True}


def test_patch_title_only_keeps_done(client):
    client.post("/tasks", json={"title": "A", "done": True})
    r = client.patch("/tasks/1", json={"title": "B"})
    assert r.json() == {"id": 1, "title": "B", "done": True}


def test_patch_without_fields_is_400(client):
    client.post("/tasks", json={"title": "A"})
    assert client.patch("/tasks/1", json={}).status_code == 400


def test_delete_returns_confirmation_and_removes(client):
    client.post("/tasks", json={"title": "A"})
    r = client.delete("/tasks/1")
    assert r.status_code == 200 and "message" in r.json()
    assert client.get("/tasks").json() == []


def test_missing_task_is_404_everywhere(client):
    assert client.put("/tasks/99", json={"title": "x", "done": False}).status_code == 404
    assert client.patch("/tasks/99", json={"done": True}).status_code == 404
    assert client.delete("/tasks/99").status_code == 404


def test_task_id_must_be_integer(client):
    assert client.delete("/tasks/abc").status_code == 422
