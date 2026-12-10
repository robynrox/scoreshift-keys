# Known timing issues

These pieces were excluded from the full PDF library because the MusicXML
measure durations do not add up. They are not in the PDF practice app. The
symbolic PWA corpus still includes all 309 source pieces, so these can be
reviewed there; the PDF library remains the validated path. The generated
`build/library/known-issues.json` records the exact measures for each key:
30 pieces × 12 keys = 360 excluded scores.

The cause is not yet classified: it may be a source error, an ABC -> MusicXML
conversion artefact, or an unusual anacrusis. They can be fixed individually.

| ID | Title | Rhythm level | Source file |
|---|---|---|---|
| 040 | Gabriel's Message | 1 | `040.Gabriels_Message-Gabriel.abc` |
| 054 | All My Heart This Night Rejoices | 1 | `054.All_My_Heart_This_Night_Rejoices-Ebeling-Bonn-Warum_Sollt_Ich-All_My_Heart_This_Night.abc` |
| 086 | In His Temple Now Behold Him | 2 | `086.In_His_Temple_Now_Behold_Him-Westminster_Abbey.abc` |
| 088 | Songs of Thankfulness and Praise | 2 | `088.Songs_Of_Thankfulness_And_Praise-St_Georges_Windsor.abc` |
| 095 | O Wondrous Type, O Vision Fair | 2 | `095.O_Wondrous_Type_O_Vision_Fair-Deo_Gracias-Agincourt.abc` |
| 105 | The Kingdom Satan Founded | 2 | `105.The_Kingdom_Satan_Founded-Au_Meines_Herzens_Grunde-I_Doden_Jesus_Blunded-Jeg_Vil_Din_Pris_Udsjunge.abc` |
| 110 | All Glory, Laud, and Honor | 2 | `110.All_Glory_Laud_And_Honor-Valet_Will_Ich_Dir_Geben-St_Theodulph.abc` |
| 115 | 'Tis Midnight and On Olive's Brow | 1 | `115.Tis_Midnight_and_On_Olives_Brow-St_Cross.abc` |
| 116 | 'Twas On That Dark, That Doleful Night | 1 | `116.Twas_On_That_Dark_That_Doleful_Night-St_Cross.abc` |
| 133 | The Strife Is O'er, The Battle Done | 1 | `133.The_Strife_Is_Oer_The_Battle_Done-Victory-Palestrina.abc` |
| 138 | The Cloud Received Christ From Their Sight | 1 | `138.The_Cloud_Received_Christ_From_Their_Sight-Azmon.abc` |
| 145 | The Comforter Has Come | 2 | `145.The_Comforter_Has_Come-The_Comforter_Has_Come.abc` |
| 160 | Baptized Into Thy Name Most Holy | 1 | `160.Baptized_Into_Your_Name_Most_Holy-O_Dass_Ich_Tausend_Zungen_Hatte_Dretzel.abc` |
| 192 | I Need Thee Every Hour | 2 | `192.I_Need_Thee_Every_Hour-I_Need_Thee_Every_Hour.abc` |
| 205 | The Galilean Fishers Toil | 2 | `205.The_Galilean_Fishers_Toil-Old_137th.abc` |
| 206 | The Lily of the Valley | 3 | `206.The_Lily_of_the_Valley-Salvation-The_Lily_of_the_Valley.abc` |
| 207 | We Know Thee Who Thou Art | 2 | `207.We_Know_Thee_Who_Thou_Art-Sellinge.abc` |
| 214 | O Love, How Deep, How Broad, How High | 2 | `214.O_Love_How_Deep-Deo_Gracias-Agincourt.abc` |
| 226 | Moment By Moment | 2 | `226.Moment_By_Moment-Whittle.abc` |
| 267 | Savior, Like A Shepherd Lead Us | 2 | `267.Savior_Like_A_Shepherd_Lead_Us-Bradbury.abc` |
| 271 | Yet Before We See Your Plans | 2 | `271.Yet_Before_We_See_Your_Plans-Holy_Manna.abc` |
| 274 | He Who Would Valiant Be | 2 | `274.He_Who_Would_Valiant_Be-Monks_Gate.abc` |
| 284 | We Now Implore God the Holy Ghost | 2 | `284.We_Now_Implore_God_The_Holy_Ghost-Nun_Bitten_Wir_Den_Heiligen_Geist.abc` |
| 297 | My Soul, Now Praise Thy Maker | 2 | `297.My_Soul_Now_Praise_Thy_Maker-Non_Lob_Mein_Seel.abc` |
| 303 | Rejoice, O Pilgrim Throng | 2 | `303.Rejoice_O_Pilgrim_Throng-Marion.abc` |
| 332 | The Lord's My Shepherd | 1 | `332.The_Lords_My_Shepherd-Marosa-Brother_James_Air.abc` |
| 337 | Come Forth! Come On, with Solemn Song! | 2 | `337.Come_Forth_Come_On_With_Solemn_Song-Jeg_Har_Min_Sag_Til_Gud_Hjemstilt-My_All_I_To_My_God_Commend.abc` |
| 344 | Lift High The Cross | 2 | `344.Lift_High_The_Cross-Crucifier.abc` |
| 361 | Awake My Soul, An Offering Bring | 2 | `361.Awake_My_Soul_An_Offering_Bring-Melismata_22.abc` |
| 365 | Evening and Morning | 2 | `365.Evening_and_Morning-Die_Guldne_Sonne-Franconia_Ebeling-Philippi.abc` |

## Notes on the first two

- **332 The Lord's My Shepherd** — the first bar is short in 3/2 and is not
  balanced by a short final bar.
- **054 All My Heart This Night Rejoices** — the lower voice has an overfull
  measure (8 beats in 4/4).

## Renderer note: 344 Lift High The Cross

The symbolic PWA includes 344. Its final bar ends with a run of grace notes
after a whole note. Verovio 6.0 allocates a wide bar but places the trailing
grace group near the whole note, leaving a large empty remainder and making the
grace cluster tight. Wider pages (screen/A4) avoid the worst overlap with the
whole notes, but the cluster itself remains cramped. This is a Verovio layout
limitation, separate from the timing issue that excludes 344 from the PDF
library.

## Regenerating after a fix

```bash
make single ID=054 KEY=C
# inspect build/single/c-major/054-...
make library   # rebuild the full library and app
```
