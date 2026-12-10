# ScoreShift Keys

Keyboard sight-reading in every key. Practice material for learning to
sight-read at the keyboard, built from the public-domain
[Open Hymnal Project](http://openhymnal.org/) ABC/MIDI corpus.

The first goal is a library of clean SATB scores for sight-reading — usually
one page, with longer pieces spanning two — look briefly, play through once,
move on. The build is containerised so the toolchain is pinned and repeatable.

## Status

The technical spike, the 20-piece pilot, the 12-key library and the local
practice app are built:

- parse the ABC corpus
- transpose hymns into any of the 12 major keys
- convert ABC to MusicXML with the vendored `abc2xml`
- engrave SATB scores with LilyPond (one page where possible, two for longer pieces)
- render matching MIDI for optional listening after playing
- validate measure lengths and final barlines
- serve a random-piece practice app with no timer or checker
- render the PDF directly in the app with PDF.js; no duplicate page images
- record tool versions and input/output hashes

The reviewable C-major pilot is in `build/pilot/`. The full app library is in
`build/library/`: every eligible standard SATB piece in all 12 major keys.
The current build has **3,348 scores** (279 per key); 30 source pieces with
genuine timing errors are excluded in every key. Of the scores, 2,988 are one
page and 360 are two pages. Difficulty is grouped by shortest note value, with
tuplets as the top level.

## Requirements

- Docker Desktop (with Compose)

No host installation of `abcmidi`, LilyPond, Ghostscript, `abc2xml` or Python
is needed.

## Quickstart

```bash
make image     # build the pinned Debian toolchain image
make catalog   # scan the ABC corpus -> build/catalog.json / .csv
make spike     # transpose and render piece 027 -> build/spike/027/
make pilot     # build the 20-piece C-major pilot -> build/pilot/
make library   # all eligible pieces x 12 major keys -> build/library/ + app
make library JOBS=8   # explicit worker count (0 = auto)
make symbolic  # original-key MusicXML/MIDI pack -> build/symbolic/
make app       # serve the app at http://<mac-ip>:8000/
make site      # export the static site to site/
make single ID=031 KEY=G   # regenerate one piece for inspection
make test
make verify    # check spike, pilot and library hashes
make shell     # interactive shell inside the container
```

Outputs are written under `build/` on the host. The source music directory is
mounted read-only at `/data/source` and is never modified. The repository tracks
the Open Hymnal ABC files; the original source MIDI corpus is excluded because
the pipeline generates its own MIDI.

## What the spike produces

For `make spike`, look in `build/spike/027/`:

- `027-c-major.pdf` — clean one-page C-major LilyPond score
- `027-c-major.mid` — matching MIDI
- `027-original.pdf` — original-key comparison
- `027-c-major-page-1.png` — preview image
- `027-c-major-lilypond/` — intermediate ABC, MusicXML and LilyPond source
- `spike-report.json` — ranges, commands, warnings, hashes
- `build/build-info.json` — toolchain and input hashes

The score hides title, composer and lyrics. A small footer shows the source ID,
rhythm level and target key, and every full bar is numbered. The engraving uses
LilyPond's open Emmentaler font.

## The pilot

`make pilot` builds a 20-piece C-major review sample into `build/pilot/`:

- `index.html` — linked table of contents
- `manifest.csv` / `manifest.json` — titles, keys, metres, hashes
- `group-a/`, `group-b/` — historical review folders (not app groups)
- `selection-report.json` — preferred choices, backups and any rejections
- `known-issues.json` — pieces excluded by the duration check
- `work/` — intermediate ABC, MusicXML and LilyPond source

The pilot was selected as 10 pieces from each Open Hymnal complexity bucket.
Those A/B folders are historical: the app and full library use the rhythm
levels above. Candidates must be standard SATB with a valid time signature.
Each rendered piece is checked for measure-duration anomalies; long pieces may
span more than one page.

Two preferred candidates were rejected and replaced:

- **332** (*The Lord's My Shepherd*) — the first bar is short (2 beats in 3/2)
  and is not balanced by a short final bar.
- **054** (*All My Heart This Night Rejoices*) — the lower voice has an overfull
  8-beat measure in 4/4.

The replacements are **189** (*Crown Him With Many Crowns*) and **059**
(*Come, Your Hearts and Voices Raising*). All 20 selected pieces are one page,
with zero score/MIDI warnings and no duration issues.

## The practice app

`make library` generates every eligible standard SATB piece in all 12 major
keys and builds a static practice app in `build/library/`. It renders in
parallel; `JOBS=0` picks up to eight workers. `make app` serves it on port 8000.
The library keeps one PDF and one MIDI per score — the app renders the PDF with
a pinned PDF.js build, so there are no duplicate PNG/SVG files. The full
`manifest.json` is for verification; the app fetches the smaller `app.json`.

`make symbolic` builds the compact PWA corpus: one original-key MusicXML and
MIDI per piece, plus signed shifts from the original key to each of the twelve
major keys. This is the foundation for offline, client-side transposition and
rendering; the PDF library remains the current app and print path.

Difficulty is rhythmic, not editorial:

- **Level 1** — crotchets and longer
- **Level 2** — quavers
- **Level 3** — semiquavers
- **Level 4** — tuplets or irregular groups

The catalogue also records an objective difficulty score: written accidentals
(1 for one, 2 for multiple or any double; key signature ignored), 1 for
dynamics, 1 for ornaments, and 0–3 for note lengths. The total is 0–7 and
is mapped to a broad band. The selection screen can group pieces by rhythm
level or by this overall score; Info shows the full breakdown.

The app has two screens:

1. **Selection** — a circle of fifths for the 12 major keys, a grouping choice
   (rhythm or overall score), a difficulty selector, then **Start**.
2. **Practice** — the score fills the screen, with only **Menu**, **Listen**,
   **Info** and **Next** in a small toolbar. Longer pieces are paginated: tap or
   click the left/right half of the score, use the edge arrows, or press the
   arrow keys. **Listen** plays the synthesised MIDI preview without opening
   Info. The PDF is rendered at device resolution, so it stays sharp on a
   retina iPad; **Info** also offers the PDF and MIDI file.

There is no timer, no accuracy checker and no tempo enforcement. You can look
at the score for as long as you like; **Next** brings up another unseen piece in
the same key and difficulty. **Info** reveals the title, original key, metre
and rhythm detail, and offers a simple synthesised **Listen** preview, the MIDI
file, the printable practice PDF, and the original titled Open Hymnal score.
**Menu** returns to the key circle.

The layout works on desktop, iPad and phone; it has no iPad-specific APIs. The
app is plain static HTML/CSS/JavaScript and can be published to any static host.
See `docs/hosting.md` for local-network, static-site and GitHub Pages options.
See `docs/clef-review.md` for the 322/038 ledger-line and clef review.

### Offline symbolic PWA (experimental)

```bash
make pwa
docker compose up -d pwa
```

Open `http://localhost:8001/`. This is a separate app from the PDF practice app
on port 8000. It uses the **Verovio 6.0.0** client renderer and the compact
original-key symbolic corpus:

- `make symbolic` creates one original-key MusicXML and MIDI per piece, plus
  signed shifts to the twelve major keys.
- `make pwa` packages the app, Verovio, and the corpus.
- The **Download for offline** button stores the corpus in Cache Storage; after
  that the app renders and transposes without a network.
- The corpus is about **17 MB raw**, plus ~6 MB for Verovio, versus ~138 MB for
  the twelve-key PDF library.
- Choose **Fit screen** (the page follows the current portrait/landscape
  viewport), **A4 portrait**, or **A4 landscape** on the selection screen. Long
  scores paginate; tap the left/right half of the score or use the arrows to
  turn pages. In Fit screen mode the page shape and staff size are chosen from
  the viewport and the piece length, with explicit system breaks so a wide
  laptop screen gets three or four usable grand staffs instead of one very
  wide line.

Service workers require a secure context: use `localhost` or HTTPS. On an iPad
over a plain LAN `http://` address the PDF app works, but PWA installation and
offline caching do not. The PDF app remains the default and the print/fallback
path while the client layout quality is reviewed.

The PWA currently uses Verovio **6.0.0** because 6.1+ fails to initialise in
Firefox/Zen with a WASM validation error. The score page is now one page of a
paginated score rather than a scrolling, auto-height render. The `.github`
workflow publishes the PWA to GitHub Pages at
<https://robynrox.github.io/scoreshift-keys/>; the repository is configured with
**Pages → Source → GitHub Actions**. The HTTPS site has been tested with the
service worker and the full offline corpus download. See `docs/hosting.md`.

## Layout

```
Dockerfile              pinned Debian toolchain
compose.yaml            runtime service, read-only source mount
Makefile                host-side shortcuts
src/scoreshift/          Python pipeline
LICENSE                 GPL-3.0 (code)
LICENSE-CC0             CC0 1.0 (individual generated scores/MIDI)
LICENSE-CC-BY-SA        CC BY-SA 4.0 (the compilation as a whole)
vendor/abc2xml/         vendored ABC -> MusicXML converter (GPL-3.0)
web/                    static practice app source
web/credits.html        credits and third-party licences
web/vendor/pdfjs/       pinned legacy PDF.js build (Apache-2.0)
tests/                  unit and integration tests
docs/requirements.md    agreed scope and design
docs/hosting.md         local and static hosting notes
build/                  generated output (ignored by git)
build/pilot/            the 20-piece reviewable pilot
build/library/          the 12-key app library
site/                   optional static export from `make site`
Copyright-free Music/   Open Hymnal ABC source (source MIDI not tracked)
```

## Reproducibility

The image pins the Debian base digest and the versions of `abcm2ps`,
`abcmidi`, LilyPond, Ghostscript, `qpdf`, Python and fonts. Builds record:

- image ID and package versions
- Git commit and source-date epoch
- SHA-256 hashes of every input ABC file
- SHA-256 hashes of generated PDFs/MIDI

`SOURCE_DATE_EPOCH` is fixed. LilyPond PDFs are normalised by replacing the
random document ID with a fixed value and recompressing with `qpdf`. Repeated
spike and pilot runs produce identical SHA-256 hashes for the PDFs, MIDI,
manifests and build-info with this pinned image. `make verify` checks the spike
outputs, the pilot manifest and the full library manifest (PDF and MIDI hashes;
spike/pilot previews are checked where present).

## Licence and credits

Copyright © 2026 the ScoreShift Keys authors.

- The pipeline and web app are licensed under **GPL-3.0**; see `LICENSE`.
- Individual generated PDFs and MIDI files are dedicated to the public domain
  under **CC0 1.0**; see `LICENSE-CC0`.
- The compilation as a whole — selection, ordering, presentation and manifests —
  is licensed under **CC BY-SA 4.0**; see `LICENSE-CC-BY-SA`. Redistributing the
  collection as a body requires attribution to *ScoreShift Keys* and the Open Hymnal
  Project, and derivative compilations must be shared under the same licence.
  Individual CC0 files can still be extracted and used separately.
- The underlying hymn music is public domain.

The music comes from the [Open Hymnal Project](https://openhymnal.org/) and is
public domain. The source files retain their original headers and attribution.
The app's home page links to a **Credits & licences** page
(`web/credits.html`) that acknowledges the corpus and every library and tool:
Open Hymnal, `abc2xml` (GPL-3.0), LilyPond (GPL-3+), `abcMIDI` (GPL-2+), `qpdf`
(Apache-2.0), Ghostscript (AGPL-3+), PDF.js (Apache-2.0), Python and Debian.

Keep `LICENSE`, `LICENSE-CC0`, `LICENSE-CC-BY-SA`,
`vendor/abc2xml/LICENSE`, `web/vendor/pdfjs/LICENSE` and the credit page with
any distribution of the source tree, container image or static site.

## Deferred

- A-minor and other minor-key repertoire (the source set contains no minor keys)
- reviewing and fixing the remaining source/conversion timing anomalies
- adding more rhythmic difficulty detail (dotted rhythms, syncopation, ties)
- GitHub repository setup and published hosting
- organ (three-stave + pedal) and melody-only arrangements
