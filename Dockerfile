# syntax=docker/dockerfile:1

# Pinned base image. The digest is the multi-architecture manifest list.
FROM debian:12-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

ARG DEBIAN_FRONTEND=noninteractive
ARG SOURCE_DATE_EPOCH=1700000000

# Tool versions are pinned so the build is repeatable. Override any of these
# with --build-arg if a package version disappears from the Debian archive.
ARG ABCM2PS_VERSION=8.14.14-1
ARG ABCMIDI_VERSION=20230208+ds1-1
ARG GHOSTSCRIPT_VERSION=10.0.0~dfsg-11+deb12u9
ARG LILYPOND_VERSION=2.24.1-2
ARG QPDF_VERSION=11.3.0-1+deb12u1
ARG PYTHON3_VERSION=3.11.2-1+b1
ARG MAKE_VERSION=4.3-4.1
ARG FONTS_URW_VERSION=20200910-7
ARG FONTS_DEJAVU_VERSION=2.37-6

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    TZ=UTC \
    SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH} \
    PYTHONPATH=/work/src \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      abcm2ps=${ABCM2PS_VERSION} \
      abcmidi=${ABCMIDI_VERSION} \
      ghostscript=${GHOSTSCRIPT_VERSION} \
      lilypond=${LILYPOND_VERSION} \
      qpdf=${QPDF_VERSION} \
      python3=${PYTHON3_VERSION} \
      make=${MAKE_VERSION} \
      fonts-urw-base35=${FONTS_URW_VERSION} \
      fonts-dejavu-core=${FONTS_DEJAVU_VERSION} \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /work

COPY src/ /work/src/
COPY tests/ /work/tests/
COPY vendor/ /work/vendor/
COPY web/ /work/web/
COPY docs/ /work/docs/
COPY README.md /work/README.md
COPY Makefile /work/Makefile

CMD ["python3", "-m", "scoreshift", "--help"]
