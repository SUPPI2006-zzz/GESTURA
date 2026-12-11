"""Local comparison server. Start from any directory with python server.py."""

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.exceptions import HTTPException
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

from python_engine.bmp_io import read_bmp

ROOT = Path(__file__).resolve().parent
LIMIT = 10 * 1024 * 1024
ENGINE = ROOT / "cpp_engine" / ("engine.exe" if os.name == "nt" else "engine")
UPLOAD_NAME = re.compile(r"[0-9a-f]{32}\.bmp")
OUTPUT_NAME = re.compile(r"(?:python|cpp)_[0-9a-f]{32}\.bmp")
STAGES = ("read", "skin", "morphology", "bfs", "histogram", "background",
          "write", "total_algorithm", "total_internal")


class RequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def cleanup() -> None:
    # Only expire files owned by this server. Manually generated demos may share outputs/.
    cutoff = time.time() - 3600
    for directory, pattern in (("uploads", UPLOAD_NAME), ("outputs", OUTPUT_NAME)):
        for path in (ROOT / directory).glob("*.bmp"):
            if pattern.fullmatch(path.name):
                try:
                    if path.stat().st_mtime < cutoff:
                        path.unlink(missing_ok=True)
                except FileNotFoundError:
                    pass  # Another request finished the same cleanup.


def measure(command: list[str], timeout: int) -> dict[str, float]:
    start = time.perf_counter()
    process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    wall = (time.perf_counter() - start) * 1000
    if process.returncode != 0:
        raise RequestError(500, process.stderr.strip() or "An engine exited without a result.")
    try:
        values = json.loads(process.stdout)
        timings = {stage + "_ms": values[stage + "_ms"] for stage in STAGES}
        if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
               for v in timings.values()):
            raise ValueError("Invalid duration")
    except (ValueError, TypeError, KeyError) as error:
        raise RequestError(500, "An engine returned invalid JSON timings.") from error
    timings["wall_ms"] = wall
    return timings


def benchmark(source: Path, python_out: Path, cpp_out: Path) -> tuple[dict, dict]:
    if not ENGINE.is_file():
        build = "mingw32-make" if os.name == "nt" else "make"
        raise RequestError(503, f"Build the C++ engine from the project folder: {build} -C cpp_engine")
    commands = ([sys.executable, "-m", "python_engine.cli", str(source), str(python_out)],
                [str(ENGINE), str(source), str(cpp_out)])
    samples = ([], [])
    # Alternate who starts each pair. Both engines get a fresh process for every run.
    for order in ((0, 1), (1, 0), (0, 1)):
        for index in order:
            samples[index].append(measure(commands[index], (120, 30)[index]))

    def median_run(runs: list[dict]) -> dict:
        return {key: sorted(run[key] for run in runs)[1] for key in runs[0]}

    return median_run(samples[0]), median_run(samples[1])


def process_image(body: bytes) -> dict:
    if body[:2] != b"BM":
        raise RequestError(415, "Expected BMP bytes beginning with BM.")
    job = uuid4().hex
    source = ROOT / "uploads" / f"{job}.bmp"
    py_out = ROOT / "outputs" / f"python_{job}.bmp"
    cpp_out = ROOT / "outputs" / f"cpp_{job}.bmp"
    try:
        source.write_bytes(body)
        try:
            read_bmp(source)  # Validate once so a malformed image gets a client error.
        except ValueError as error:
            raise RequestError(422, str(error)) from error
        py, cpp = benchmark(source, py_out, cpp_out)
        cpp_time = cpp["total_algorithm_ms"]
        return {
            "id": job,
            "python": {"output_url": "/outputs/" + py_out.name, "timings": py},
            "cpp": {"output_url": "/outputs/" + cpp_out.name, "timings": cpp},
            "outputs_identical": py_out.read_bytes() == cpp_out.read_bytes(),
            "speedup": py["total_algorithm_ms"] / cpp_time if cpp_time else None,
        }
    except Exception:
        for path in (source, py_out, cpp_out):
            path.unlink(missing_ok=True)
        raise


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = LIMIT
app.before_request(cleanup)


@app.after_request
def response_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
@app.get("/static/index.html")
def workspace():
    return render_template("index.html")


@app.get("/sample.bmp")
def sample():
    return send_from_directory(ROOT / "tests" / "fixtures", "skin_blob.bmp")


@app.get("/outputs/<name>")
def output(name: str):
    if not OUTPUT_NAME.fullmatch(name) or (ROOT / "outputs" / name).is_symlink():
        raise RequestError(404, "File missing or expired.")
    return send_from_directory(ROOT / "outputs", name, mimetype="image/bmp")


@app.post("/process")
def process():
    if request.mimetype != "application/octet-stream":
        raise RequestError(415, "Send raw BMP bytes as application/octet-stream.")
    if request.content_length is None:
        raise RequestError(411, "Content-Length is required.")
    if request.content_length >= LIMIT:
        raise RequestError(413, "The uploaded BMP must be under 10 MiB.")
    if request.content_length < 2 or request.headers.get("Transfer-Encoding"):
        raise RequestError(400, "Expected a nonempty BMP with a fixed length.")
    return jsonify(process_image(request.get_data(cache=False)))


@app.errorhandler(RequestError)
def invalid_request(error):
    return jsonify(error=str(error)), error.status


@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify(error=error.description), error.code


@app.errorhandler(subprocess.TimeoutExpired)
def timeout(error):
    return jsonify(error="An engine timed out. Try a smaller image."), 504


@app.errorhandler(OSError)
def system_error(error):
    app.logger.exception("Engine or filesystem failure")
    return jsonify(error="Could not run the engines or access a local file. See the server console."), 500


if __name__ == "__main__":
    for directory in ("uploads", "outputs"):
        (ROOT / directory).mkdir(exist_ok=True)
    app.run(host="127.0.0.1", port=int(os.environ.get("GESTURA_PORT", "8000")), threaded=True)
