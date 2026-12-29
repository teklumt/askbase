import uuid

from askbase.db import tenant_tx


def account() -> dict[str, str]:
    return {
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "password": "correct horse battery",
        "name": "Sam",
        "organization": "Sam's Store",
    }


async def test_signup_login_and_wrong_password(client):
    body = account()
    created = await client.post("/auth/signup", json=body)
    assert created.status_code == 201
    assert created.json()["role"] == "owner"
    assert (await client.post("/auth/signup", json=body)).status_code == 409

    good = await client.post("/auth/login", json=body)
    headers = {"Authorization": f"Bearer {good.json()['token']}"}
    me = await client.get("/me", headers=headers)
    assert me.json() == {"role": "owner", "organization": "Sam's Store"}

    bad = await client.post("/auth/login", json=body | {"password": "nope"})
    assert bad.status_code == 401


async def test_member_cannot_use_owner_routes(client, acme):
    member = account()
    added = await client.post("/members", json=member, headers=acme.headers)
    assert added.status_code == 201
    session = (await client.post("/auth/login", json=member)).json()
    assert session["role"] == "member"
    headers = {"Authorization": f"Bearer {session['token']}"}
    assert (await client.get("/members", headers=headers)).status_code == 403
    assert (await client.post("/api-keys", json={"name": "x"}, headers=headers)).status_code == 403


async def test_database_refuses_member_adding_members(client, acme):
    """The role check is repeated in SQL, so a bug in a route can't skip it."""
    import psycopg
    import pytest

    from askbase.db import Identity

    stranger = Identity(acme.identity.tenant_id, uuid.uuid4(), "member")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with tenant_tx(stranger) as conn:
            await conn.execute("SELECT auth_add_member('a@b.c', 'a', 'x', 'owner')")


async def test_api_key_is_limited_and_revocable(client, acme):
    key = (await client.post("/api-keys", json={"name": "mcp"}, headers=acme.headers)).json()["key"]
    headers = {"Authorization": f"Bearer {key}"}
    assert (await client.get("/me", headers=headers)).status_code == 403

    listed = (await client.get("/api-keys", headers=acme.headers)).json()
    assert key not in str(listed)
    await client.delete(f"/api-keys/{listed[0]['id']}", headers=acme.headers)
    assert (await client.get("/me", headers=headers)).status_code == 401


async def test_garbage_token(client):
    for token in ("nope", "ask_nope"):
        response = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
    assert (await client.get("/me")).status_code == 401
