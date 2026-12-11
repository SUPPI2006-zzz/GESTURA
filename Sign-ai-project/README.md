# Gestura

Upload a hand image and compare two from-scratch implementations of the same classical segmentation pipeline. Both engines produce a 24-bit BMP. The page compares the entire files and displays the median of three runs per engine.

## Run on Windows

Use Python 3.10 or later and a C++17-capable g++ with MinGW Make on your PATH. The engines use their standard libraries. The web layer uses Flask and its Jinja2 dependency.

```powershell
cd 'E:\GESTURA 2.0\Sign-ai-project'
python -m pip install -r requirements.txt
mingw32-make -C cpp_engine
python tests/make_test_images.py
python server.py
```

Open [the local app](http://127.0.0.1:8000/). Click **Use sample**, then **Run comparison**. To use your own image, choose a file or drop it on the upload box, then run again. PNG and JPEG inputs are converted to BMP in the browser. Transparent areas become white. Converted images are scaled proportionally when needed to keep the uploaded BMP under 10 MiB. The original panel shows the actual engine input.

Inspect the two result previews, the byte-equality badge and the stage table. Inspect the algorithm and wall-time charts. Drag the before/after divider, zoom, pan or select the pixel-difference view. **Download BMP** saves either result. The server expires its generated uploads and outputs after one hour on the next request. Stop a foreground server with Ctrl+C.

If Make is unavailable, build directly from the project root:

```powershell
g++ -O2 -std=c++17 cpp_engine/main.cpp cpp_engine/image.cpp cpp_engine/processing.cpp -o cpp_engine/engine.exe
```

For a Unix-like toolchain, the equivalent build command is `make -C cpp_engine`, or `make -C cpp_engine CXX=clang++`. The Makefile produces `cpp_engine/engine` there. Verification for this project was performed on Windows.

## Verify each phase

| Phase | Command from the project root | What to look for |
|---|---|---|
| 0 · Fixtures | `python tests/make_test_images.py` | Four synthetic BMPs. The 97-pixel-wide fixture has one padding byte per row. |
| 1 · Python | `python -m unittest discover -s tests -v` | Passing tests for BMPs, the individual stages and fixture outputs. |
| 2 · C++ | `python tests/compare_engines.py` | Both command-line engines succeed and every fixture matches byte for byte. |
| 3 · Server | `python server.py` | A listening address appears in the terminal. |
| 4 · Browser | Open the local app and run the sample | Three images, two BMP downloads, an equality badge and timing measurements. |
| 5 · Measurements | `python tests/benchmark_sizes.py` | Three image sizes, measured totals and an equality check for each size. |

To inspect individual runs:

```powershell
python -m python_engine.cli tests/fixtures/two_blobs.bmp outputs/python_demo.bmp
.\cpp_engine\engine.exe tests\fixtures\two_blobs.bmp outputs\cpp_demo.bmp
```

## File guide

| File or folder | Responsibility |
|---|---|
| `server.py` | Accept raw BMP uploads, run both engines, aggregate timings and serve previews. |
| `python_engine/__init__.py` | Mark the Python package. |
| `python_engine/bmp_io.py` | Translate BMP bytes to and from flat RGB buffers. |
| `python_engine/processor.py` | Implement each image stage and measure its duration. |
| `python_engine/cli.py` | Connect input and output filenames to one Python run. |
| `cpp_engine/image.h`, `image.cpp` | Define the C++ image and implement BMP reading and writing. |
| `cpp_engine/processing.h`, `processing.cpp` | Declare the timing result and implement the C++ pipeline. |
| `cpp_engine/main.cpp`, `Makefile` | Provide the executable entry point and compile it with optimization. |
| `templates/index.html` | Define the upload controls, previews, chart and accessible table. |
| `static/style.css` | Arrange the comparison panels and support narrow screens and dark mode. |
| `static/app.js` | Prepare images, encode browser BMPs, submit uploads and display measurements. |
| `tests/make_test_images.py` | Draw repeatable synthetic input images without a dataset. |
| `tests/test_python_engine.py` | Check known expected values, boundary cases and complete Python runs. |
| `tests/test_server.py` | Check three-run medians, one-hour retention and cleanup of failed jobs. |
| `tests/compare_engines.py` | Run both CLIs, validate their timings and compare complete BMP files. |
| `tests/benchmark_sizes.py` | Repeat the server's measurement protocol on three scaled versions of the same hand. |
| `uploads/`, `outputs/` | Hold job inputs and completed images. Server jobs have unique IDs. |

## API

`POST /process` accepts raw bytes with `Content-Type: application/octet-stream` and a fixed `Content-Length`. On success, the response contains `id`, `python`, `cpp`, `outputs_identical` and `speedup`. Each engine entry contains `output_url` and `timings`. Timings use milliseconds. Speedup divides the median Python algorithm time by the median C++ algorithm time. A zero C++ median gives JSON `null` and the page displays Unavailable. Errors return an HTTP error status and a JSON `error` message.

See the [project report](docs/REPORT.md) for formulas, measurements and limitations, and the [five-minute viva sheet](docs/VIVA.md) for a presentation walkthrough.
