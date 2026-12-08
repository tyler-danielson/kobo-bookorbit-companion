# Development

Python 3.10+ and Lupa's LuaJIT 2.1 runtime are used for tests. The installed add-on itself requires neither Python nor a build step.

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/fetch_test_runtime.py
python tests/verify_text.py
python scripts/build_release.py
```

`dist/` contains the install ZIP and its SHA-256 checksum. The build uses an explicit file allowlist and deterministic ZIP metadata; local settings, downloaded plugins, test runtimes, books, and backups are not packaged.

## Test boundaries

- `test_requests_api.py` executes the actual Lua API client with synthetic HTTP/TLS responses. It covers URL restrictions, certificate/hostname checks, redirects, malformed/oversized responses, SSE parsing, and request data handling. It makes no server calls.
- `test_requests_ui.py` executes the request plugin and search adapter with mocked rendering/network boundaries. The small `tests/fixtures/bookorbit_catalog_lists.lua` file is an original contract fixture, not the official plugin. It covers confirmation, cancellation, duplicate/owned-book handling, query reuse, navigation, lifecycle, and header sizing.
- `verify_text.py` also runs `verify_panel.py` and `verify_toolbar.py`. These execute the real KOReader menu, power, font, annotation-filter, and geometry code from the pinned runtime. Hardware, font rendering, focus, and screen output are mocked. They do not replace physical-device testing.

`fetch_test_runtime.py` downloads the official **v2026.07.1** Kobo archive, verifies its published SHA-256, and extracts only Lua frontend source to `.cache/koreader`. To use an existing KOReader installation instead, set **`KOREADER_DIR`** to the folder containing `frontend/`. Do not add that installation to Git.

For an additional integration check, set **`BOOKORBIT_PLUGIN_DIR`** to a local official `bookorbit.koplugin` directory and rerun the unittest command. It loads only `bookorbit_catalog_lists.lua`, never a provision file or account settings. The original v2.5.0 controller was used for this integration check. Do not upload an account-configured BookOrbit bundle as a test fixture.

## Structure

```text
koreader/plugins/bookorbitrequests.koplugin/  Request UI, API client, search adapter
koreader/patches/2-reading-controls.lua       Swipe-down lighting panel
koreader/patches/2-reading-toolbar.lua        Top-tap reading menu
koreader/patches/2-reading-text.lua           Unified font/size/spacing panel
tests/                                      Lua execution harnesses
scripts/                                    Runtime fetcher and release builder
```

The search adapter checks for BookOrbit's internal methods before hooking them, installs once per catalog class, and routes callbacks to the relevant reader/file-manager instance. It keeps the query with each action. The reader patches use KOReader's existing events and native font callbacks so per-book persistence and annotation behavior remain on their normal paths.

The API key is sent only to the configured HTTPS origin. The client verifies certificate chain and hostname, refuses cross-origin redirects, bounds response sizes and timeouts, and runs HTTP work in a dismissible subprocess. It does not automatically retry non-idempotent submissions.

## Before a release

Run the tests and inspect the ZIP file list. Smoke-test on a Kobo: search with zero and multiple library matches; cancel and confirm a request; check My requests; open an EPUB; exercise the toolbar, lighting at zero, dark mode, fonts and spacing; return to the library; restart and check persistence. Use a test account for submissions.

Update `VERSION`, `CHANGELOG.md`, and the download filename in `README.md`, then run the build script. Attach the resulting ZIP and checksum to a GitHub release with a matching version tag. The ZIP contains the complete Lua source of the installed add-on.
