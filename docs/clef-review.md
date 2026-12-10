# Clef and ledger-line review: 322 and 038

The 322 ledger lines are inherent in the source: the alto sits mostly below the
treble staff (A3–G4), and the bass occasionally drops to F#2. The original Open
Hymnal PDF uses the same two-staff placement and has the same character.

038 exposed a separate problem in the transposition octave choice. In its
original key of Eb the ranges are normal:

| Piece | Soprano | Alto | Tenor | Bass |
|---|---|---|---|---|
| 322 (original C) | C4–D5 | A3–G4 | E3–E4 | F#2–C4 |
| 038 (original Eb) | D#4–C5 | A#3–D#4 | D#3–C4 | G2–F3 |

When 038 was rendered in C, the old shift chooser only considered the soprano
median. It selected **+9 semitones** over **−3**, which lifted the tenor and
bass well above the staves and produced the high ledger lines seen in the
C-major render. The corrected chooser scores all four voices and selects
**−3 semitones** for 038 in C, keeping the tenor and bass in comfortable
written ranges.

The PDF library was built before this change, so its existing 038 files still
use the old +9 transposition. A full `make library` rebuild will apply the fix
there too.

## Options considered

1. **Keep the two-staff keyboard layout.** This is source-faithful and is the
   usual hymnal keyboard presentation.
2. **Offer a four-staff vocal layout.** Soprano on treble, alto and tenor on
   treble-8 (or alto/tenor C clefs), bass on bass. A prototype removes nearly
   all ledger lines, but uses roughly twice the vertical space.
3. **Per-piece layout overrides.** Store staff count/clef overrides for
   exceptional pieces.
4. **Octave-display normalisation.** Move individual voices by octaves while
   preserving pitch classes. This changes voicing and harmonic spacing and is
   not recommended as a general rule.

**Decision:** keep the two-staff keyboard layout. The remaining ledger lines,
especially in 322, are accepted as part of the reading challenge. Four-part
vocal layout is not a goal for this app. The transposition-octave fix applies to
the symbolic/PWA corpus now and to the PDF library after its next rebuild.
