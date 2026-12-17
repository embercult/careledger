def test_login_logout_me(client):
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={"name": "Viplav", "password": "wrong"}).status_code == 401
    r = client.post("/api/login", json={"name": "Viplav", "password": "pw-test"})
    assert r.status_code == 200 and r.json()["user"]["name"] == "Viplav"
    assert client.get("/api/me").json()["user"]["name"] == "Viplav"
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401


def test_upload_requires_login(client, synthetic_pdf):
    r = client.post("/api/documents", files={"file": ("r.pdf", synthetic_pdf, "application/pdf")})
    assert r.status_code == 401
