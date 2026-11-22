"""Exercise the real HTTP route against a loopback-only provider replay."""

import json
import os
import signal
import socket
import subprocess
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

from app.context.examples import ESTIMATION_EXAMPLES

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


@contextmanager
def replay_provider(saved, requests):
    usage = saved["usage"]
    reply = {
        "model": saved["model"],
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": saved["estimation"]},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": usage["input_tokens"],
            "completion_tokens": usage["output_tokens"],
            "total_tokens": usage["total_tokens"],
        },
    }

    class Replay(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            if self.headers.get("Authorization") != "Bearer solo-prueba-local":
                self.send_error(403)
                return
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Replay) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            worker.join()


@contextmanager
def estimator_server(provider_url):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = dict(
        os.environ,
        LLM_PROVIDER="openai",
        LLM_MODEL="gpt-4o-mini",
        OPENAI_API_KEY="solo-prueba-local",
        ANTHROPIC_API_KEY="solo-prueba-local",
        OPENAI_BASE_URL=provider_url,
        UVICORN_PORT=str(port),
        UVICORN_HOST="127.0.0.1",
        NO_PROXY="127.0.0.1,localhost",
        UV_OFFLINE="1",
        UV_LOCKED="1",
    )
    process = subprocess.Popen(
        ["uv", "run", "uvicorn", "app.main:app", "--reload"],
        cwd=ROOT,
        env=env,
        start_new_session=os.name != "nt",
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10
        ) as client:
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"Uvicorn exited with code {process.returncode}")
                try:
                    health = client.get("/health")
                    health.raise_for_status()
                    assert health.json()["status"] == "healthy"
                    break
                except httpx.ConnectError:
                    time.sleep(0.15)
            else:
                raise TimeoutError("Uvicorn did not start")
            yield client
    finally:
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True)
            else:
                os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=15)


def test_contadoria_por_http():
    entry = json.loads(
        (FIXTURES / "transcripcion_anonimizada_servicios_contables.json").read_bytes()
    )
    saved = json.loads((FIXTURES / "respuesta_contadoria_paso4.json").read_bytes())
    requests = []
    with replay_provider(saved, requests) as url, estimator_server(url) as client:
        docs = client.get("/docs")
        assert docs.status_code == 200 and "SwaggerUIBundle" in docs.text
        contract = client.get("/openapi.json")
        contract.raise_for_status()
        assert "post" in contract.json()["paths"]["/api/v1/estimate"]
        response = client.post("/api/v1/estimate", json=entry)
        assert response.status_code == 200
        assert response.json() == saved
    assert len(requests) == 1
    system, user = requests[0]["messages"]
    assert system["role"] == "system"
    assert user == {"role": "user", "content": entry["transcription"]}
    assert len(ESTIMATION_EXAMPLES) >= 2
    for example in ESTIMATION_EXAMPLES:
        assert example["meeting_summary"] in system["content"]
        assert example["estimation"].strip() in system["content"]
