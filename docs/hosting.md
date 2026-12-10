# Hosting and sharing

The practice app is a static site: HTML, CSS, JavaScript, a pinned PDF.js
build, a slim `app.json`, and one PDF plus one MIDI per score. It has no backend
and no login, so it can be served from a Mac on the local network or published
to any static host. There are no duplicate score images: the app renders the
PDF in the browser.

## Local app (iPad or any browser)

```bash
make library   # build the 12-key library and copy the app into build/library
make app       # serve build/library on port 8000
```

Find the Mac's local address, for example:

```bash
ipconfig getifaddr en0
```

Then open:

- Mac: <http://localhost:8000/>
- iPad/phone/other computer on the same Wi-Fi: `http://<mac-ip>:8000/`

The app is responsive; the same page works on desktop, iPad and phone. It uses
no iPad-specific APIs.

## Offline symbolic PWA

```bash
make pwa
docker compose up -d pwa
```

The experimental PWA is served on port 8001 and can also be exported under
`site/pwa/`. It uses a service worker, so installation and offline caching
require HTTPS or `localhost`; a plain LAN IP over HTTP will serve the app but
will not register the worker. The PDF app remains on port 8000.

The PWA paginates scores rather than scrolling them. Choose **Fit screen**
(the page follows the current viewport, including portrait/landscape),
**A4 portrait**, or **A4 landscape** before starting. In Fit screen mode the
layout targets three to five systems per page and forces system/page breaks
based on the viewport and piece length, so a landscape laptop does not put a
whole piece on one very wide line. Turn pages by tapping the left or right half
of the score, using the edge arrows, or pressing the arrow keys. The page size
control is persisted in browser storage. The practice toolbar also has a
**Listen** button for the synthesised MIDI preview; Info retains the MIDI file
link.

## Static site

```bash
make site
```

This writes `site/` containing the app, slim `app.json`, vendored PDF.js, and
the generated score PDFs/MIDI. The full `manifest.json` stays in
`build/library/` for verification. The app uses relative paths, so `site/` can
be served from:

- a domain root, e.g. `https://example.org/`
- a subpath, e.g. `https://example.org/scoreshift-keys/`
- GitHub Pages, Netlify, Cloudflare Pages, or any static file server

For a quick local check of the static export:

```bash
python3 -m http.server 8000 --directory site
```

The built-in Python server does not gzip, but the PDFs and MIDI are already
compressed; PDF.js adds about 1.5 MB once, cached by the browser. GitHub Pages,
Netlify and Cloudflare Pages compress text assets automatically.

The full PDF-only library is roughly 150–200 MB including MIDI, comfortably
inside free static-hosting limits. Keeping PDF as the only score artifact is
what makes this small enough to host for free.

## GitHub Pages

The repository includes `.github/workflows/pwa-pages.yml`, which builds the
symbolic PWA with `make pwa` and deploys `build/pwa/` to GitHub Pages on pushes
to `main` (and on manual dispatch). The repository is configured with **Pages → Build and deployment → Source →
GitHub Actions**. The app is then
served over HTTPS at:

- `https://<owner>.github.io/scoreshift-keys/`

The workflow deploys the PWA only; the PDF library remains a local/static
option until a full-site build is added. The build runs the pinned Docker
toolchain, so it needs a GitHub-hosted runner with Docker (the standard
`ubuntu-latest` runner has it). For this repository the published URL is
<https://robynrox.github.io/scoreshift-keys/>.

Alternatives:

1. Publish `site/` from a `gh-pages` branch (keep generated output out of the
   main branch).
2. Use Netlify/Cloudflare Pages to publish the `site/` folder; no build command
   is needed if the folder is uploaded directly.
3. Add a later workflow that runs `make site`; this builds the full PDF library
   and takes considerably longer.

`site/` and `build/` are generated output and are ignored by git. Do not commit
them.

## Attribution and licensing

The music is from the Open Hymnal Project and is public domain. The app footer
links to the **Credits & licences** page, which acknowledges Open Hymnal and the
GPL-3.0, GPL-2+, Apache-2.0 and AGPL-3+ tools used to build the scores. The
project code is GPL-3.0; individual scores/MIDI are CC0; the compilation as a
whole is CC BY-SA 4.0. Keep `LICENSE`, `LICENSE-CC0`, `LICENSE-CC-BY-SA`,
`vendor/abc2xml/LICENSE` and `web/vendor/pdfjs/LICENSE` with the
source/container/site distributions.

## Regenerating individual pieces

For inspection or after a manual source fix:

```bash
make single ID=031 KEY=G
```

This writes the PDF, a PNG preview and MIDI under `build/single/`. Re-run
`make library` to refresh the app/library after a fix. The library itself keeps
only the PDF and MIDI.
