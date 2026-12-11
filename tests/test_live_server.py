from getpass import getpass
from pathlib import Path
import socket
from threading import Thread
from time import monotonic, sleep

import pytest
import requests
import uvicorn

from tests.auth_helpers import AGENT_ID, provision_test_agent

BASE_URL = "http://127.0.0.1:8000"


def sign_in(client, base_url, identifier, password):
    client.headers["Origin"] = base_url
    response = client.post(
        f"{base_url}/login", data={"identifier": identifier, "password": password},
        allow_redirects=False, timeout=10,
    )
    assert response.status_code == 303 and response.headers["Location"] == "/", "Agent sign-in failed"


@pytest.fixture
def live_agent_client(tmp_path):
    with provision_test_agent(tmp_path, allow_http=True) as password, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        base_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config("web.app:app", log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.02)
            assert server.started, "Test dashboard did not start"
            with requests.Session() as client:
                sign_in(client, base_url, AGENT_ID, password)
                yield base_url, client
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def test_endpoints(live_agent_client):
    base_url, client = live_agent_client
    print("Testing GET / ...")
    r = client.get(f"{base_url}/")
    assert r.status_code == 200
    print("  [OK] GET / OK")

    print("Testing GET /api/stats ...")
    r = client.get(f"{base_url}/api/stats")
    assert r.status_code == 200
    print("  [OK] GET /api/stats OK:", r.json()["total_claims_processed"])

    print("Testing GET /api/vehicle-claims ...")
    r = client.get(f"{base_url}/api/vehicle-claims")
    assert r.status_code == 200
    print("  [OK] GET /api/vehicle-claims OK:", r.json()["total"])

    print("Testing POST /api/vehicle-claim/create ...")
    payload = {
        "customer_name": "Test Customer",
        "policy_no": "POL-889900",
        "contact": "+91 98765 43210",
        "vehicle_reg": "KA 05 AB 1234",
        "vehicle_model": "Tata Harrier XZ",
        "model_year": "2023"
    }
    r = client.post(f"{base_url}/api/vehicle-claim/create", json=payload)
    assert r.status_code == 200
    claim = r.json()
    claim_id = claim["claim_id"]
    print("  [OK] Claim created:", claim_id)

    print(f"Testing GET /api/vehicle-claim/{claim_id} ...")
    r = client.get(f"{base_url}/api/vehicle-claim/{claim_id}")
    assert r.status_code == 200
    print("  [OK] Claim retrieved successfully")

    print("Testing POST /api/vehicle-claim/verify-part ...")
    img_path = Path("tests/test_images/clean_vehicle.jpg")
    with open(img_path, "rb") as f:
        files = {"file": ("bumper.jpg", f, "image/jpeg")}
        data = {
            "claim_id": claim_id,
            "part_name": "Front Bumper",
            "damage_type": "dent"
        }
        r = client.post(f"{base_url}/api/vehicle-claim/verify-part", data=data, files=files)
    assert r.status_code == 200
    verify_res = r.json()
    print("  [OK] Verify part result:", verify_res["is_valid"], verify_res["verdict"], verify_res["overall_score"])

    print("Testing GET /api/registry/records ...")
    r = client.get(f"{base_url}/api/registry/records")
    assert r.status_code == 200
    print("  [OK] Registry total records:", r.json()["total"])

    print("Testing GET /api/analytics ...")
    r = client.get(f"{base_url}/api/analytics")
    assert r.status_code == 200
    print("  [OK] Analytics vectors:", len(r.json()["fraud_vectors"]))

    print("Testing GET /api/policies ...")
    r = client.get(f"{base_url}/api/policies")
    assert r.status_code == 200
    print("  [OK] Policies loaded:", r.json()["layer1_magic_bytes"])

    print("ALL API ENDPOINTS FUNCTIONING 100% PERFECTLY!")

    print("ALL API ENDPOINTS FUNCTIONING 100% PERFECTLY!")

if __name__ == "__main__":
    with requests.Session() as client:
        sign_in(client, BASE_URL, input("Agent email or ID: "), getpass("Password: "))
        test_endpoints((BASE_URL, client))
