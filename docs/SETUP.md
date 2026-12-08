# Setup and troubleshooting

## Before copying files

Use the official [KOReader Kobo installation guide](https://github.com/koreader/koreader/wiki/Installation-on-Kobo-devices). This add-on assumes KOReader already starts successfully on the device.

In your BookOrbit account, open **Settings → KOReader** and follow the [BookOrbit plugin setup](https://bookorbit.app/koreader-plugin). Its download can contain your personal sync credentials: download it from your own account and keep that ZIP private. Confirm library browsing works before installing this add-on.

The installed files should look like this:

```text
Kobo drive/
└── .adds/
    └── koreader/
        ├── plugins/
        │   ├── bookorbit.koplugin/          ← official plugin, installed separately
        │   └── bookorbitrequests.koplugin/
        │       ├── _meta.lua
        │       ├── main.lua
        │       ├── bookorbit_requests_api.lua
        │       └── bookorbit_requests_search.lua
        └── patches/
            ├── 2-reading-controls.lua
            ├── 2-reading-toolbar.lua
            └── 2-reading-text.lua
```

Do not create `.adds/koreader/koreader/`. Copy the plugin folder and the individual patch files into their matching existing folders.

## Connect requests

Requests use a separate API key from the official plugin's progress-sync credentials.

1. On the BookOrbit website, create an API key for the reader's account under **Settings → You → API keys**. The account needs permission to create API keys and request books; a server administrator can help grant the required access.
2. Give the key **Read and write** access and **Request books** permission, with access to the libraries the reader should use. An admin or request-moderation key is not required.
3. In KOReader, open **Tools → BookOrbit requests → Settings**. Enter the HTTPS server origin, for example `https://books.example.com`, and the key beginning with `bok_`.
4. Save, then choose **Test connection**. A successful test confirms access to the request list. Request submission additionally needs the request permission.

Requests still follow your server's normal approval and processing rules. The add-on does not grant access to libraries or bypass approval.

### Enter a long key on the computer instead

While KOReader is closed and the Kobo is connected by USB, create a plain-text file named **`bookorbit_requests_provision.lua`** inside the installed `bookorbitrequests.koplugin` folder. Replace the two placeholders:

```lua
return {
    server_url = "https://books.example.com",
    api_key = "PASTE_YOUR_OWN_BOOKORBIT_API_KEY_HERE",
}
```

Save as UTF-8, with the `.lua` extension rather than `.lua.txt`. On the next start, the plugin imports valid values, verifies they were saved, and removes this temporary file. If it remains, check the URL/key and available storage. Delete any computer copy containing the key after setup.

The saved key is stored in KOReader's local settings. Keep device backups private. Never share a provision file, `settings.reader.lua`, or another reader's configured plugin download. Share this repository's release ZIP instead.

## Everyday use

**Request a book:** Open the BookOrbit library and search. Tap **Request book** above the results, confirm or refine the prefilled title, tap **Search**, select an edition, and confirm **Request book**. An existing request offers **Follow request**. Already-owned books are identified instead of requested again.

**Check progress:** Use **Tools → BookOrbit requests → My requests**. Once a book is available, return to the BookOrbit library to download it.

**Reading controls:** Tap the top-centre menu area of an open book for navigation and **Aa Text**. Swipe down from that same area for lighting and dark mode. **More settings** opens the original KOReader menu. **Home** returns to BookOrbit.

**Text:** Choose a font, use A−/A+, or choose Tight (90%), Normal (100%), or Wide (120%) line spacing. The panel stays open while changing settings. **More text options** opens KOReader's full options.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No request plugin in Tools | Check the folder nesting above, enable the plugin in KOReader's plugin management if needed, and restart KOReader. The Tools tab may appear as a wrench icon. |
| No Request book in search | Use the official BookOrbit catalog, enter a nonempty search, and leave bulk-selection mode. Check the compatibility versions. Try a smaller UI scale or use the Tools shortcut. |
| Top tap/swipe does nothing | Open a book first. Enable both tap and swipe for the top menu in KOReader's menu activation settings. Check user patches are enabled and no custom gesture overrides the top-centre zone. |
| Original top menu needed | Tap top centre → **More settings**. Removing the three patches and restarting also restores it. |
| Home does not open a library | Confirm the official BookOrbit plugin is installed, enabled, and connected. |
| No warmth slider | It appears only when KOReader reports natural-light support. |
| Aa opens standard settings | The simple panel requires a reflowable document with KOReader's font module. PDFs and other fixed-layout formats fall back to native settings. |
| Unauthorized / permission denied | Check the request key, its expiry, account request permission, and allowed libraries. Do not use the official plugin's sync password as this API key. |
| HTTPS connection fails | Use the HTTPS server origin with a certificate the device trusts. Check Wi-Fi and the device clock. HTTP-only servers, URL subpaths, and self-signed certificates are not supported by this client. |
| Canceled or failed while submitting | Check **My requests** before submitting again; the server may already have received it. Submissions are not automatically retried. |
| Broken after an upstream update | Remove the affected add-on files, restart, and report device/KOReader/BookOrbit versions and steps to reproduce. Redact keys, URLs, and personal book information from logs. |

KOReader explains its patch mechanism in the [user-patches guide](https://github.com/koreader/koreader/wiki/User-patches). This project leaves the official BookOrbit plugin and KOReader source files unchanged; its hooks apply while KOReader runs.
