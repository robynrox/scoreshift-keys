# Clef and ledger-line review: 322 and 038

The ledger lines in pieces 322 and 038 are not caused by a transposition or
octave bug in the pipeline. The generated pitches match the ABC source and the
original Open Hymnal PDFs.

## Ranges

| Piece | Soprano | Alto | Tenor | Bass |
|---|---|---|---|---|
| 322 | C4–D5 | A3–G4 | E3–E4 | F#2–C4 |
| 038 | D#4–C5 | A#3–D#4 | D#3–C4 | G2–F3 |

These are normal SATB ranges. The problem is the two-staff layout:

- **322**: the alto sits mostly below the treble staff (A3–G4), and the bass
  occasionally drops to F#2. This produces many ledger lines below the treble
  staff and around the bass staff.
- **038**: the tenor sits mostly above the bass staff (D#3–C4), producing
  ledger lines above the bass staff. The bass line itself is within the bass
  staff.

The Open Hymnal source PDFs use the same two-staff placement and therefore
have the same ledger-line character. Shifting the voices by the octaves
suggested in review would move 322's soprano to C6–D7 and would not preserve
the original voicing.

## Options

1. **Keep the two-staff keyboard layout.** This is source-faithful and is the
   usual hymnal keyboard presentation, but ledger lines are unavoidable where
   an inner voice sits outside the shared staff.
2. **Offer a four-staff vocal layout.** Soprano on treble, alto and tenor on
   treble-8 (or alto/tenor C clefs), bass on bass. This removes nearly all
   ledger lines. It uses roughly twice the vertical space, so it will paginate
   sooner and needs a separate system-height calculation.
3. **Per-piece layout overrides.** Store a small override in the corpus
   manifest for exceptional pieces: staff count, clef per voice, and optional
   display octave. Use 322 and 038 as the first test cases.
4. **Octave-display normalisation.** Move individual voices by octaves while
   preserving pitch classes. This can change voicing and harmonic spacing and
   is not recommended as a general rule.

A four-staff prototype was rendered for both pieces; it removes the ledger
lines cleanly with treble-8 clefs for alto and tenor. It is not being shipped.

**Decision:** keep the two-staff keyboard layout. The ledger lines are accepted
as part of the reading challenge, and the occasional awkward source piece can
simply be skipped. Four-part vocal layout is not a goal for this app.
