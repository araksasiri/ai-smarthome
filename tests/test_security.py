import pytest
from fastapi.testclient import TestClient

from app.core.image_security import validate_and_sanitize_image
from app.main import app
from app.services.store_links import build_store_links


client = TestClient(app)


def test_block_svg_upload():
    svg_payload = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    with pytest.raises(ValueError, match="SVG"):
        validate_and_sanitize_image(svg_payload)


def test_block_oversized_upload():
    big_bytes = b"0" * (2 * 1024 * 1024 + 1)
    with pytest.raises(ValueError, match="ขนาดเกิน"):
        validate_and_sanitize_image(big_bytes)


def test_build_store_links_all_four_stores():
    links = build_store_links("กล่องเก็บของ 30 ลิตร")
    assert len(links) == 4
    stores = {entry["store"]: entry["url"] for entry in links}
    assert "ikea.com/th/th/search" in stores["IKEA"]
    assert "site%3Ahomepro.co.th" in stores["HomePro"]
    assert "shopee.co.th/search" in stores["Shopee"]
    assert "lazada.co.th/catalog" in stores["Lazada"]


def test_pwa_manifest_and_service_worker():
    m = client.get("/manifest.json")
    assert m.status_code == 200
    assert m.json()["display"] == "standalone"

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "Service-Worker-Allowed" in sw.headers

    icon = client.get("/static/icon-192.png")
    assert icon.status_code == 200
    assert icon.headers["content-type"] == "image/png"


def test_phase3_status_and_qr():
    st = client.get("/api/status")
    assert st.status_code == 200
    assert st.json()["version"] == "3.0.0"

    qr = client.get("/api/containers/A-01/qr.png")
    assert qr.status_code == 200
    assert qr.headers["content-type"] == "image/png"


def test_phase3_smart_placement_and_semantic_search():
    p_resp = client.post("/api/ai/suggest-placement", data={"item_name": "สายชาร์จ USB-C"})
    assert p_resp.status_code == 200
    pdata = p_resp.json()
    assert pdata["detected_item_name"]
    assert pdata["recommended_room"]

    s_resp = client.get("/api/items/semantic-search", params={"q": "สายชาร์จ"})
    assert s_resp.status_code == 200
    assert "items" in s_resp.json()
