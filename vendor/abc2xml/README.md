# abc2xml (vendored)

`abc2xml.py` is vendored from:

- <https://github.com/willem179/abc2xml>
- version 118

It converts ABC notation to MusicXML. The project is licensed under the GNU
General Public License, version 3; see `LICENSE` in this directory. It is run as
a separate command-line tool by the ScoreShift Keys pipeline.

We vendor it so the container build does not depend on a network download at
runtime. Update it deliberately, record the new version, and re-run the spike
before rebuilding the library.
