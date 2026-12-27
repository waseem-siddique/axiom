"""A stand-in for an OpenAI-compatible endpoint, used to test the model path.

Run: python tools/llm_stub.py  (listens on 127.0.0.1:8899)
STUB_MODE=invalid makes it answer with a subject that is not in the evidence,
which the planner must reject and fall back from.
"""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer

MODE = os.environ.get("STUB_MODE", "valid")

class H(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        evidence = json.loads(body["messages"][1]["content"])
        codes = evidence["allowed_subject_codes"]
        subj = next(s for s in evidence["subjects"] if len(s["units"]) > 1)
        if MODE == "valid":
            payload = {
                "explanation": (
                    "Compiler Design leads because the total is the lowest on record and attendance is "
                    "well under the college rule. Syntax Analysis is the first unit that carries exam "
                    "weight, so it gets the sessions this week. Everything else is holding."
                ),
                "confidence": 0.72,
                "priorities": [
                    {
                        "subject_code": subj["subject_code"],
                        "topic": subj["units"][1],
                        "reason": f"Total {subj['total_percent']:.0f}% with attendance at {subj['attendance_percent']:.0f}%, so both the paper and the register need work.",
                        "recommended_actions": [
                            "Attend every Compiler Design class this week",
                            "Work through two previous-year parsing questions",
                        ],
                    }
                ],
            }
        else:
            payload = {
                "explanation": "A reply that names a subject which is not in the evidence at all, which must be rejected.",
                "confidence": 0.5,
                "priorities": [{"subject_code": "FAKE999", "topic": None, "reason": "Invented subject.", "recommended_actions": ["Do something"]}],
            }
        out = json.dumps({"model": "stub-model-1", "choices": [{"message": {"content": json.dumps(payload)}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)
    def log_message(self, *args):
        pass

HTTPServer(("127.0.0.1", 8899), H).serve_forever()
