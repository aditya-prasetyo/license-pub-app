"""Format lisensi bersama untuk tool penerbit accounting-soft."""
import json

APP_ID = "accounting-soft"


def canonical_payload(data):
    payload = {key: value for key, value in data.items() if key != "signature"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
