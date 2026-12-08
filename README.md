# Kobo BookOrbit Companion

Request a missing book from BookOrbit search, and use simple Kindle-style reading controls in KOReader on a Kobo.

This unofficial add-on contains a request plugin and three KOReader user patches. Install it alongside the [official BookOrbit plugin](https://bookorbit.app/koreader-plugin).

## What it adds

| Where | What you get |
| --- | --- |
| BookOrbit search results | **Request book**, with your search already filled in—even when the library has no matches. Choose an edition and confirm before submitting. |
| Tap the top centre of a book | **Home**, **Aa Text**, **Go to**, **Notes**, **Bookmarks**, **Search**, a page bookmark toggle, and **More settings**. |
| Swipe down from the top centre | Direct brightness and warmth sliders, **Dark mode**, and **Back to library**. Warmth appears on supported hardware. |
| **Aa Text** | Font choice, A−/A+ size controls, and Tight / Normal / Wide line spacing in one panel. |
| Tools → BookOrbit requests | Search beyond the library, check **My requests**, configure the account, and test the connection. |

**Home** and **Back to library** open the BookOrbit library. The reading menu's **Search** searches the current book; request search starts in the BookOrbit library. There is no extra request button on the BookOrbit home screen.

## Install

1. Install [KOReader on your Kobo](https://github.com/koreader/koreader/wiki/Installation-on-Kobo-devices), then install the [official BookOrbit plugin](https://bookorbit.app/koreader-plugin) from **your own BookOrbit account**. Confirm that you can browse and download a book.
2. Download **`kobo-bookorbit-companion-v0.1.0.zip`** from [Releases](https://github.com/tyler-danielson/kobo-bookorbit-companion/releases/latest) and unzip it on your computer.
3. Exit KOReader, connect the Kobo by USB, and accept **Connect** on the device.
4. Copy the supplied **`bookorbitrequests.koplugin`** folder from `koreader/plugins/` into the Kobo's `.adds/koreader/plugins/` folder. Copy the three `.lua` files from `koreader/patches/` into `.adds/koreader/patches/` (create `patches` if needed). Merge these files into the existing installation; keep its other files.
5. Eject the Kobo, unplug it, and reopen KOReader.
6. Open **Tools → BookOrbit requests → Settings**, enter your server URL and your own **BookOrbit API key**, then use **Test connection**. See [account setup](docs/SETUP.md#connect-requests) for permissions and a computer-based way to enter a long key.

On Windows, type the Kobo drive followed by `\.adds\koreader` into File Explorer's address bar. On macOS, press **Command–Shift–.** to show hidden folders. If you are reading a book after installation, **tap top centre → More settings** opens KOReader's original menu with Tools.

For only the search/request feature, install the plugin folder and leave out `patches`. For the complete experience, install both.

## Compatibility

The original setup uses **Kobo Clara BW**, **KOReader v2026.07.1**, **BookOrbit plugin v2.5.0**, and the **BookOrbit v3.11 request API**. The request flow was confirmed on the device; reading-control logic and layout also have automated tests against that KOReader release with hardware and rendering boundaries mocked. Other Kobo models and later versions need verification.

- This runs inside **KOReader**, not Kobo's built-in reader.
- The search button hooks BookOrbit's native catalog UI. OPDS search does not use that UI.
- Keep KOReader's top-menu activation set to **Tap or swipe**. Custom gesture bindings or other patches that replace the same reader-menu handlers can conflict.
- **Aa Text** is for reflowable books such as EPUB. Fixed-layout documents use KOReader's normal text/configuration menu.
- Font changes use KOReader's normal per-book settings. Global font defaults are not changed.
- On a narrow layout or very large interface scale, the search header may not have space for the request button. **Tools → BookOrbit requests → Search for a book** remains available.
- BookOrbit may change its internal UI or request API. If an update breaks integration, disable the affected component and report the versions used.

See [setup and troubleshooting](docs/SETUP.md), [development and tests](docs/DEVELOPMENT.md), and [release notes](CHANGELOG.md).

## Update or remove

Exit KOReader and connect USB before changing files. Back up the existing add-on folder and three patch files to your computer before replacing them. Account settings stay in KOReader's settings file.

To uninstall, delete `.adds/koreader/plugins/bookorbitrequests.koplugin/` and these three files from `.adds/koreader/patches/`:

```text
2-reading-controls.lua
2-reading-toolbar.lua
2-reading-text.lua
```

Restart KOReader. Its original top menus return. Removing the files does not erase books or annotations. Revoke the request API key in BookOrbit if you no longer need it; uninstalling the plugin does not revoke the key or remove its saved settings.

## License and credits

[AGPL-3.0-or-later](LICENSE). These patches extend KOReader's existing widgets and reader modules. See [NOTICE](NOTICE) for upstream credits. KOReader, the official BookOrbit plugin, fonts, books, and account credentials are installed separately. This project is not affiliated with Kobo, Amazon, KOReader, or BookOrbit.
