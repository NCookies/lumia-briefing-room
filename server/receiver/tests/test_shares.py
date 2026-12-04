import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.objectstore import MemoryObjectStore
from app.shares import ShareService

TOKEN = "secret"
ADMIN = "admin-secret"
SHARE = dict(
    share_bucket="lumia-clips", share_namespace="ns", share_region="ap-chuncheon-1",
    share_public_url="https://lumia.example",
)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


def make(tmp_path, **overrides):
    settings = Settings(data_dir=tmp_path, api_tokens=(TOKEN,), max_body_bytes=10_000, admin_token=ADMIN,
                        **{**SHARE, **overrides})
    store = MemoryObjectStore()
    client = TestClient(create_app(settings, object_store=store))
    return client, store


@pytest.fixture
def env(tmp_path):
    client, store = make(tmp_path)
    return client, store, tmp_path


def h(token=TOKEN):
    return {"X-Api-Token": token}


def create_body(install_id, **extra):
    return {
        "installId": str(install_id), "schemaVersion": 1, "mode": "release", "lifetimeDays": 30,
        "sizeBytes": 50_000_000, "durationSec": 75.5, "width": 1920, "height": 1080, "thumbnailBytes": 120_000,
        **extra,
    }


def share(client, store, install_id, *, size=50_000_000, thumb=True, **extra):
    ticket = client.post("/v1/shares", json=create_body(install_id, sizeBytes=size, **extra), headers=h())
    assert ticket.status_code == 200, ticket.text
    ticket = ticket.json()
    store.upload(ticket["uploadUrl"], size)
    if thumb:
        store.upload(ticket["thumbnailUploadUrl"], 1000)
    done = client.post(f"/v1/shares/{ticket['shareId']}/complete", json={"installId": str(install_id)}, headers=h())
    assert done.status_code == 200, done.text
    return done.json()


def test_share_endpoints_are_off_unless_configured(tmp_path):
    settings = Settings(data_dir=tmp_path, api_tokens=(TOKEN,), max_body_bytes=10_000)
    c = TestClient(create_app(settings))
    assert c.get("/v1/share/config", headers=h()).json() == {"enabled": False}
    assert c.post("/v1/shares", json=create_body(uuid4()), headers=h()).status_code == 404
    assert c.get(f"/v1/installs/{uuid4()}/shares", headers=h()).status_code == 404
    assert c.get("/c/abcdefghjk").status_code == 404


def test_config_advertises_limits_and_needs_token(env):
    c, _, _ = env
    assert c.get("/v1/share/config").status_code == 401
    config = c.get("/v1/share/config", headers=h()).json()
    assert config["enabled"] is True and config["lifetimes"] == [30, 90]
    assert config["maxBytes"] == 200 * 1024 * 1024 and config["videoKbps"] == 6000 and config["maxHeight"] == 1080


def test_create_issues_write_only_urls_for_one_object_each_under_the_lifetime_prefix(env):
    c, store, _ = env
    r = c.post("/v1/shares", json=create_body(uuid4(), lifetimeDays=90), headers=h())
    assert r.status_code == 200
    ticket = r.json()
    assert set(ticket) == {"shareId", "uploadUrl", "thumbnailUploadUrl", "uploadExpiresAt"}
    pars = list(store.pars.values())
    assert {p["access"] for p in pars} == {"write"}
    assert {p["object"] for p in pars} == {f"d90/{ticket['shareId']}.mp4", f"d90/{ticket['shareId']}.jpg"}
    assert all(p["expires"] - datetime.now(timezone.utc) < timedelta(minutes=31) for p in pars)


def test_complete_swaps_write_urls_for_read_urls_and_page_embeds_the_video(env):
    c, store, _ = env
    info = share(c, store, uuid4())
    assert info["pageUrl"] == f"https://lumia.example/c/{info['shareId']}"
    assert {p["access"] for p in store.pars.values()} == {"read"}
    video = next(p["url"] for p in store.pars.values() if p["object"].endswith(".mp4"))
    page = c.get(f"/c/{info['shareId']}")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    for needle in (f'property="og:video" content="{video}"', 'property="og:video:secure_url"',
                   'content="video/mp4"', 'property="og:video:width" content="1920"', 'property="og:image"',
                   'name="twitter:card" content="player"', 'name="robots" content="noindex"'):
        assert needle in page.text, needle
    assert c.head(f"/c/{info['shareId']}").status_code == 200


def test_page_has_no_image_tag_when_no_thumbnail_was_uploaded(env):
    c, store, _ = env
    info = share(c, store, uuid4(), thumb=False)
    assert 'og:image' not in c.get(f"/c/{info['shareId']}").text


def test_complete_before_upload_is_refused_and_other_installs_cannot_complete(env):
    c, store, _ = env
    iid = uuid4()
    ticket = c.post("/v1/shares", json=create_body(iid), headers=h()).json()
    url = f"/v1/shares/{ticket['shareId']}/complete"
    r = c.post(url, json={"installId": str(iid)}, headers=h())
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not-uploaded"
    store.upload(ticket["uploadUrl"], 10)
    assert c.post(url, json={"installId": str(uuid4())}, headers=h()).status_code == 404
    assert c.post(url, json={"installId": str(iid)}, headers=h()).status_code == 200


def test_uploaded_object_over_the_limit_is_deleted(env):
    c, store, _ = env
    iid = uuid4()
    ticket = c.post("/v1/shares", json=create_body(iid, sizeBytes=1000), headers=h()).json()
    store.upload(ticket["uploadUrl"], 300 * 1024 * 1024)
    r = c.post(f"/v1/shares/{ticket['shareId']}/complete", json={"installId": str(iid)}, headers=h())
    assert r.status_code == 413
    assert not store.objects and not store.pars
    assert c.get(f"/c/{ticket['shareId']}").status_code == 404


@pytest.mark.parametrize("extra", [{"sizeBytes": 201 * 1024 * 1024}, {"durationSec": 181}, {"thumbnailBytes": 3 * 1024 * 1024}])
def test_create_refuses_clips_over_the_caps(env, extra):
    c, _, _ = env
    assert c.post("/v1/shares", json=create_body(uuid4(), **extra), headers=h()).status_code == 413


def test_create_validates_body_and_lifetime(env):
    c, _, _ = env
    assert c.post("/v1/shares", json=create_body(uuid4(), lifetimeDays=7), headers=h()).status_code == 422
    assert c.post("/v1/shares", json=create_body("not-a-uuid"), headers=h()).status_code == 422


def test_per_install_count_and_byte_quotas(tmp_path):
    c, store = make(tmp_path, share_install_max_active=2, share_install_max_bytes=100)
    iid = uuid4()
    share(c, store, iid, size=40)
    share(c, store, iid, size=40)
    r = c.post("/v1/shares", json=create_body(iid, sizeBytes=1), headers=h())
    assert r.status_code == 409 and r.json()["detail"]["code"] == "active-count"
    c2, store2 = make(tmp_path / "b", share_install_max_bytes=100)
    share(c2, store2, iid, size=60)
    r = c2.post("/v1/shares", json=create_body(iid, sizeBytes=50), headers=h())
    assert r.json()["detail"]["code"] == "active-bytes"
    assert c2.post("/v1/shares", json=create_body(uuid4(), sizeBytes=50), headers=h()).status_code == 200


def test_daily_limit_counts_deleted_shares_too(tmp_path):
    c, store = make(tmp_path, share_install_daily=2)
    iid = uuid4()
    for _ in range(2):
        info = share(c, store, iid, size=10)
        c.delete(f"/v1/installs/{iid}/shares/{info['shareId']}", headers=h())
    r = c.post("/v1/shares", json=create_body(iid, sizeBytes=10), headers=h())
    assert r.status_code == 409 and r.json()["detail"]["code"] == "daily"


def test_server_wide_byte_cap(tmp_path):
    c, store = make(tmp_path, share_total_max_bytes=100)
    share(c, store, uuid4(), size=80)
    r = c.post("/v1/shares", json=create_body(uuid4(), sizeBytes=30), headers=h())
    assert r.json()["detail"]["code"] == "server-full"


def test_list_and_delete_own_shares(env):
    c, store, _ = env
    iid, other = uuid4(), uuid4()
    first = share(c, store, iid)
    share(c, store, other)
    listed = c.get(f"/v1/installs/{iid}/shares", headers=h()).json()["shares"]
    assert [s["shareId"] for s in listed] == [first["shareId"]]
    assert set(listed[0]) == {"shareId", "pageUrl", "lifetimeDays", "sizeBytes", "durationSec", "createdAt", "expiresAt"}
    assert c.delete(f"/v1/installs/{other}/shares/{first['shareId']}", headers=h()).json() == {"deleted": False}
    assert c.delete(f"/v1/installs/{iid}/shares/{first['shareId']}", headers=h()).json() == {"deleted": True}
    assert c.get(f"/c/{first['shareId']}").status_code == 410
    assert not any(p["object"].startswith(f"d30/{first['shareId']}") for p in store.pars.values())
    assert f"d30/{first['shareId']}.mp4" not in store.objects
    assert c.get(f"/v1/installs/{iid}/shares", headers=h()).json() == {"shares": []}


def test_delete_install_also_deletes_shares(env):
    c, store, root = env
    iid = uuid4()
    info = share(c, store, iid)
    assert c.delete(f"/v1/installs/{iid}", headers=h()).json() == {"deleted": True}
    assert not store.objects
    assert c.get(f"/c/{info['shareId']}").status_code == 404
    assert str(iid) not in "".join(p.read_text(encoding="utf-8") for p in root.rglob("*.json"))


def test_admin_can_list_and_take_down(env):
    c, store, _ = env
    info = share(c, store, uuid4())
    assert c.get("/v1/admin/shares", headers={"X-Admin-Token": "nope"}).status_code == 401
    listed = c.get("/v1/admin/shares", headers={"X-Admin-Token": ADMIN}).json()["shares"]
    assert listed[0]["shareId"] == info["shareId"] and listed[0]["state"] == "active"
    assert c.delete(f"/v1/admin/shares/{info['shareId']}", headers={"X-Admin-Token": ADMIN}).json() == {"removed": True}
    page = c.get(f"/c/{info['shareId']}")
    assert page.status_code == 410 and "운영자" in page.text
    assert not store.objects
    assert c.delete("/v1/admin/shares/abcdefghjk", headers={"X-Admin-Token": ADMIN}).status_code == 404


def test_unknown_or_malformed_ids_are_404(env):
    c, _, _ = env
    assert c.get("/c/abcdefghjk").status_code == 404
    assert c.get("/c/..%2F..%2Fetc").status_code == 404


def test_stored_record_has_no_ip_or_title(env):
    c, store, root = env
    info = share(c, store, uuid4())
    record = json.loads((root / "shares" / f"{info['shareId']}.json").read_text(encoding="utf-8"))
    assert "testclient" not in json.dumps(record)
    assert not {"title", "memo", "ip", "nickname"} & set(record)


def service(tmp_path, clock, **overrides):
    settings = Settings(data_dir=tmp_path, api_tokens=(TOKEN,), max_body_bytes=10_000, **{**SHARE, **overrides})
    store = MemoryObjectStore()
    return ShareService(tmp_path, settings, store, clock=clock), store


def _create(svc, store, *, upload=True, lifetime=30):
    ticket = svc.create(install_id="i", mode="release", lifetime_days=lifetime, size_bytes=10, duration_sec=5,
                        width=1920, height=1080, thumbnail_bytes=0)
    if upload:
        store.upload(ticket["uploadUrl"], 10)
        svc.complete(ticket["shareId"], "i")
    return ticket["shareId"]


def test_page_is_gone_at_expiry_even_before_the_sweep(tmp_path):
    clock = Clock()
    svc, store = service(tmp_path, clock)
    share_id = _create(svc, store)
    assert svc.page(share_id)[0] == 200
    clock.now += timedelta(days=30)
    assert svc.page(share_id)[0] == 410
    assert svc.list_for("i") == []


def test_sweep_removes_abandoned_and_expired_objects_then_old_records(tmp_path):
    clock = Clock()
    svc, store = service(tmp_path, clock)
    abandoned = _create(svc, store, upload=False)
    store.objects[f"d30/{abandoned}.mp4"] = 5
    live = _create(svc, store, lifetime=90)
    expiring = _create(svc, store)
    clock.now += timedelta(hours=1)
    assert svc.sweep() == 1
    assert f"d30/{abandoned}.mp4" not in store.objects
    clock.now += timedelta(days=30)
    svc.sweep()
    assert f"d30/{expiring}.mp4" not in store.objects and f"d90/{live}.mp4" in store.objects
    assert svc.page(expiring)[0] == 410
    clock.now += timedelta(days=31)
    svc.sweep()
    assert not (tmp_path / "shares" / f"{expiring}.json").exists()
    assert (tmp_path / "shares" / f"{live}.json").exists()


def test_page_escapes_urls(tmp_path):
    clock = Clock()
    svc, store = service(tmp_path, clock)
    store.base_url = 'https://x.invalid/"><script>'
    share_id = _create(svc, store)
    assert "<script>" not in svc.page(share_id)[1]


def test_oci_store_builds_full_par_url_and_maps_404_to_missing():
    oci = pytest.importorskip("oci")
    from types import SimpleNamespace

    from app.objectstore import OciObjectStore

    calls = []

    class FakeClient:
        def create_preauthenticated_request(self, ns, bucket, details):
            calls.append((ns, bucket, details.access_type, details.object_name))
            return SimpleNamespace(data=SimpleNamespace(id="par1", access_uri="/p/xyz/n/ns/b/lumia-clips/o/d30/a.mp4"))

        def head_object(self, ns, bucket, name):
            raise oci.exceptions.ServiceError(404, "ObjectNotFound", {}, "missing")

    store = OciObjectStore.__new__(OciObjectStore)
    store._oci, store._client = oci, FakeClient()
    store.namespace, store.bucket = "ns", "lumia-clips"
    store.endpoint = "https://objectstorage.ap-chuncheon-1.oraclecloud.com"
    par_id, url = store.create_par("d30/a.mp4", "write", datetime.now(timezone.utc))
    assert par_id == "par1"
    assert url == "https://objectstorage.ap-chuncheon-1.oraclecloud.com/p/xyz/n/ns/b/lumia-clips/o/d30/a.mp4"
    assert calls == [("ns", "lumia-clips", "ObjectWrite", "d30/a.mp4")]
    assert store.object_size("d30/a.mp4") is None
