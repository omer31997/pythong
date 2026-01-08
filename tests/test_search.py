from fastapi.testclient import TestClient
from main import app
import traceback

client = TestClient(app)

try:
    resp = client.get("/patients/search/?passport_no=AB123456")
    print("status:", resp.status_code)
    print("text:", resp.text)
    try:
        print("json:", resp.json())
    except Exception as e:
        print("json parse failed:", e)
except Exception:
    print("Exception during request:")
    traceback.print_exc()
