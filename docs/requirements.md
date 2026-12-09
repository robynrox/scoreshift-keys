# ScoreShift Keys — requirements and design (v0.1)

## Purpose

Help learner pianists (and later organists and other musicians) practise
sight-reading using short, unfamiliar pieces. The core loop is:

1. look briefly at a piece
2. play it through once, with the score visible
3. move on to another piece

The material comes from the public-domain Open Hymnal Project ABC/MIDI corpus in
`Copyright-free Music/`.

## Agreed v1 scope

| Area | Decision |
|---|---|
| Arrangement | Full SATB as written, grand staff |
| Source keys | Original-key versions preserved |
| Pilot | 20-piece C-major review sample |
| Difficulty | Shortest note value, with tuplets as the top level |
| Library | All eligible standard SATB pieces in all 12 major keys |
| PDF layout | A4, one or more pages, title/composer/lyrics hidden |
| Navigation | Every full bar numbered; anacrusis unnumbered |
| Practice surface | Static web app, plus PDF/MIDI library; PDF.js on screen |
| Practice loop | Random piece; no timer, checker or tempo enforcement |
| Key choice | Circle of fifths, 12 major keys |
| A minor | Deferred until minor-key repertoire is sourced |

### Corpus facts

- 346 ABC files and 346 matching MIDI files, numbered 027–372 with no gaps.
- 328 standard four-voice SATB; 6 two-voice; 12 custom 3/5/6-voice layouts.
- Keys (raw): G 72, F 71, C 48, D 45, E♭ 40, B♭ 26, A♭ 22, A 11, E 6, D♭ 4,
  plus one malformed `K: FC` (normalised to F, giving F 72 after parsing).
- **No minor-key pieces.** `%OHCOMPLEXITY` distribution: 1:69, 2:166, 3:75,
  4:31, 5:5.
- Median length 16 bars (mostly 13–18, max 48).
- Lyrics in every file. 20 pieces use `M:none` (chant-like). 268 contain
  repeat/ending barlines.

### Excluded from the pilot

- the 20 `M:none` pieces
- the 12 non-standard voice layouts
- the malformed `K: FC` file (piece 103)
- long pieces that cannot fit comfortably on one A4 page

These can be handled in a later pass.

## The A-minor problem

C major can be produced by transposing any major-key hymn. A minor cannot:
there are no minor-key pieces in the source set, and changing a major piece to
minor would alter the music. Minor repertoire must come from another
public-domain source or from files supplied by the user.

## Output design

### PDF

- A4 portrait; short pieces fit one page, longer pieces may span two or more.
- Music only: no title, composer, lyrics or page number.
- Small footer with source ID, rhythm level and key for identification.
- Bar numbers on every full bar, with the anacrusis left unnumbered.
- Optional Open Hymnal attribution in the footer.
- LilyPond engraving with the open Emmentaler font.
- System count derived from the bar count, roughly four bars per system.
- Auto-beaming disabled: this matches traditional SATB flags and avoids beam
  collisions between the two voices on each staff.
- Staff size/configurable; short pieces fit one page and long pieces may span
  two pages.
- Short first measures are detected in MusicXML and marked implicit, so
  `musicxml2ly` emits a real `\partial` pickup instead of padding the bar with
  rests. The spurious barline after the partial is removed.
- One final barline per staff, attached to the first voice. `musicxml2ly`
  originally put `\bar "|."` in every voice, which LilyPond drew twice on each
  shared staff.
- `musicxml2ly` sometimes pads a lower voice with a rest before a spurious
  final barline and puts the real final note in an extra measure. That padding
  rest and spurious barline are removed, so the lower voice ends with the same
  final measure as the upper voice.
- A short final bar after a pickup is correct, not a timing error: for example,
  a one-beat pickup in 3/4 is complemented by a two-beat final bar.

### Notation validation for the pilot

Before accepting a piece into the pilot, sum each measure's MusicXML duration
and compare it with the time signature. Allow a short first measure and a
matching short final measure for an anacrusis; flag any other incomplete or
overfull measure instead of silently including it.

The pilot selection uses this check. Candidate **332** was rejected because its
short first bar is not balanced by a short final bar, and **054** was rejected
because the lower voice has an overfull measure. Backups **189** and **059**
were used instead.

### MIDI

- Generated from the cleaned transposed ABC with `abc2midi`.
- Intended for optional checking after an attempt, not for previewing.
- The MIDI input is sanitised (decorations and unusual tie syntax removed), so
  the pilot has no MIDI warnings.

### Catalogue and index

- `build/catalog.json` and `build/catalog.csv` with title, tune, composer,
  original key, complexity, layout, bars, tempo, etc.
- `build/pilot/index.html` with linked PDFs and MIDI (historical review sample).
- `build/pilot/manifest.json` / `.csv` with selection metadata and hashes.

### Practice app

- Static HTML/CSS/JavaScript; no backend. Works on desktop, iPad and phone.
- **Selection screen**: a circle of fifths for the 12 major keys, a grouping
  choice (rhythm level or overall difficulty score), a difficulty selector,
  and a Start button. The key circle disappears once practice begins.
- **Practice screen**: the score fills the screen, with only **Menu**, **Info**
  and **Next** in a small toolbar. Multi-page scores scroll. The PDF is rendered
  client-side with a pinned PDF.js build; no page-image duplicates are stored.
- **No timer, no accuracy checker, no score entry, no tempo enforcement.** The
  printed tempo is a suggestion; the user may look for as long as they like.
- **Next** chooses another unseen piece in the same key and difficulty; after
  all pieces have been seen it starts a new round. **Info** reveals the title,
  original key, metre, rhythm detail and objective difficulty score, and offers
  a simple synthesised MIDI preview, the MIDI file, the printable practice PDF,
  and the original titled Open Hymnal score. **Menu** returns to the key circle.
- Title is hidden until Info; the score PDF is available from Info.
- The library is every eligible standard SATB piece in all 12 major keys,
  generated ahead of time as a one-off build.
- Hosting is static: serve `build/library/` locally for the iPad, or export
  `site/` for GitHub Pages, Netlify, Cloudflare Pages or any static host.

## Difficulty model

The editorial `%OHCOMPLEXITY` rating is not used for the app/library groups.
Difficulty is rhythmic and transparent:

1. **Level 1** — crotchets and longer
2. **Level 2** — quavers
3. **Level 3** — semiquavers
4. **Level 4** — tuplets or irregular groups

The level comes from the shortest note value used anywhere in the piece. Tuplets
override the base level. Dotted rhythms are recorded as extra detail but do not
change the level.

An objective score is also recorded:

- **Accidentals**: written accidentals in the music, ignoring the key
  signature. 0 if none, 1 for one, 2 for multiple or any double sharp/flat.
- **Dynamics**: 1 if any dynamic marking is present.
- **Ornaments**: 1 if any ornament or grace note is present.
- **Note lengths**: 0 for crotchets or longer, 1 for quavers, 2 for
  semiquavers, 3 for tuplets/irregular groups.

The total is 0–7 and is mapped to a broad band. The app can group pieces by
either the rhythm level or the overall score; Info shows the full breakdown.

Later refinements can add:

- dotted rhythm and tie complexity
- syncopation
- accidental density
- interval leaps and range
- voice independence and chord density
- tempo and length
- phrase repetition/predictability

The user's playing feedback is the calibration standard.

## Technical architecture

### Container

- Debian 12 slim, pinned by digest.
- Pinned packages: `abcm2ps`, `abcmidi`, LilyPond, Ghostscript, `qpdf`,
  Python 3, fonts.
- Vendored `abc2xml` 118 (GPL-3.0) for ABC -> MusicXML.
- Source music mounted read-only at `/data/source`.
- Build output at `/work/build` (host `build/`).
- Static app source in `web/`, copied into `build/library/` and `site/`.
- `Dockerfile`, `compose.yaml`, `Makefile`.

### Renderer decision

`abcm2ps` was rejected for the practice scores: it works, but the music font,
staff spacing and overall engraving look dated. `abc2ly` was unusable on this
ABC Plus corpus. MuseScore 4 has a beautiful Leland font, but headless
containerisation is heavy and the initial MusicXML layout was poor.

LilyPond was chosen. It produces professional engraving, a proper piano brace,
clean two-voice staves, configurable A4 layout and uses the open Emmentaler
font. It is fully command-line and reproducible in the container.

### Pipeline

1. Scan ABC files and parse metadata/encoding.
2. Transpose to the target key with `abc2abc`, using a range-aware octave choice.
3. Prepare a conversion ABC: remove title, composer, lyrics and presentation
   directives; keep `%%staves` and the music.
4. Convert to MusicXML with vendored `abc2xml`.
5. Convert MusicXML to LilyPond with `musicxml2ly`.
6. Post-process the LilyPond: A4 paper, two staves in a `PianoStaff`, no
   title/lyrics, a source/level/key footer, every-bar numbers, and a system count
   derived from the bar count. Handle pickups, duplicate final barlines and
   lower-voice padding.
7. Validate measure durations from the MusicXML.
8. Engrave with `lilypond`; normalise with `qpdf`.
9. Render MIDI with `abc2midi`.
10. Record hashes and build metadata.
11. For the app library, render every eligible standard SATB piece in all 12
    major keys, generating one PDF and one MIDI per score, with a JSON manifest.
    The app renders the PDF with a pinned legacy PDF.js build.
12. Add objective difficulty scores to the manifest without re-rendering.
13. Serve the static app locally for the iPad, or export `site/` for static
    hosting.

### Pilot selection

- The pilot is a 20-piece C-major review sample: 10 pieces from each Open
  Hymnal complexity bucket. The A/B folder names are historical and are not the
  app's difficulty system.
- Standard four-voice SATB only; valid time signature; 12–20 bars.
- Varied original keys and metres.
- Preferred list plus catalogue backups, so a rejected piece is replaced rather
  than leaving a gap.
- Each accepted piece must have no measure-duration issues.

The full library uses every eligible SATB piece and groups it by the rhythmic
levels above.

### Reproducibility

- Pin base image digest and package versions.
- Fix `SOURCE_DATE_EPOCH`, `TZ=UTC`, `LANG=C.UTF-8`.
- Normalise LilyPond PDFs: decompress with `qpdf --qdf`, replace the random
  document `/ID` with a fixed value, then recompress with `qpdf`.
- Record image/package versions, vendored `abc2xml` version, Git commit, input
  hashes and output hashes.
- Repeated spike and pilot runs are byte-identical for the PDFs, MIDI,
  manifests and build-info with the pinned image. The library manifest records
  PDF/MIDI hashes; `make verify` checks them. Strict Debian snapshot pinning
  can be added later for archive-level reproducibility.

## Phases

1. **Technical spike (done)** — one piece transposed and rendered with LilyPond;
   layout, transposition, page fit and repeatability verified.
2. **Pilot (built)** — 20-piece C-major review sample in `build/pilot/`, with
   PDFs, MIDI, manifest, linked index and known-issues note.
3. **Practice app (built)** — two-screen static app with key circle, rhythm
   difficulty, score-first practice screen, no timer or checker.
4. **Full 12-key library (built)** — 3,348 scores (279 per key), PDF/MIDI,
   with duration validation and known-issues handling. 30 source pieces with
   genuine timing errors are excluded in every key.
5. **Hosting/GitHub** — publish the static site and set up the repository.
6. **Anomaly review** — fix source/conversion timing errors over time.
7. **Minor and more advanced keys** — source minor repertoire; add minor keys
   and a wider key ladder.
8. **Other formats** — organ three-stave + pedal, melody-only, lead sheets.
