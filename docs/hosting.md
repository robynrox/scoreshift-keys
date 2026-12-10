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

The repository is not yet initialised as a Git repository. When it is, the
simplest options are:

1. Publish `site/` from a `gh-pages` branch (keep generated output out of the
   main branch).
2. Add a GitHub Actions workflow that builds and deploys `site/`. The score
   build needs Docker with LilyPond, so this takes a few minutes and a runner
   with Docker; a prebuilt `site/` deployment is simpler.
3. Use Netlify/Cloudflare Pages to publish the `site/` folder; no build command
   is needed if the folder is uploaded directly.

`site/` is generated output. It is currently not in `.gitignore`; decide whether
to commit it, publish it on a separate branch, or upload it to a static host.
Do not commit `build/`.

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
