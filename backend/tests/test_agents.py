import pytest
from test_tenancy import API, c, user
from app.db import AgentVersion, Session

def test_agent_lifecycle_and_isolation():
    a, b, v = user("o@example.com"), user("other@example.com"), user("v@example.com")
    org = c.post(f"{API}/organizations", json={"name": "One", "slug": "one"}, headers=a).json()["id"]
    other = c.post(f"{API}/organizations", json={"name": "Two", "slug": "two"}, headers=b).json()["id"]
    invite = c.post(f"{API}/organizations/{org}/invitations", json={"email": "v@example.com"}, headers=a).json()
    assert c.post(f"{API}/invitations/accept", json=invite, headers=v).status_code == 200

    url = f"{API}/organizations/{org}/agents"
    cfg = {"name": "Support", "instructions": "first", "model": "any"}
    one = f"{url}/{c.post(url, json=cfg, headers=a).json()['id']}"
    assert c.post(f"{one}/publish", headers=a).json() == {"number": 1}
    assert c.put(one, json={**cfg, "instructions": "second"}, headers=a).status_code == 200
    assert c.post(f"{one}/publish", headers=a).json() == {"number": 2}
    assert [x["instructions"] for x in c.get(f"{one}/versions", headers=v).json()] == ["first", "second"]

    assert c.put(one, json=cfg, headers=v).status_code == 403
    assert c.put(one, json=cfg, headers=b).status_code == 404
    foreign = one.replace(org, other)  # own organization, someone else's agent ID
    assert c.put(foreign, json=cfg, headers=b).status_code == 404
    assert c.get(f"{foreign}/versions", headers=b).status_code == 404
    assert c.post(f"{foreign}/publish", headers=b).status_code == 404
    assert c.post(f"{foreign}/archive", headers=b).status_code == 404

    with Session() as s, pytest.raises(RuntimeError):
        s.query(AgentVersion).first().instructions = "tampered"
        s.commit()

    assert c.post(f"{one}/archive", headers=a).status_code == 200
    assert c.put(one, json=cfg, headers=a).status_code == 409
    assert c.post(f"{one}/publish", headers=a).status_code == 409
