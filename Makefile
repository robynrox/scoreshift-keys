SHELL := /bin/bash
COMPOSE := docker compose
IMAGE := scoreshift:dev

.PHONY: image spike pilot library app single enrich symbolic pwa site catalog test shell verify clean help

ID ?= 031
KEY ?= C
JOBS ?= 0

image:
	$(COMPOSE) build

spike: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift spike --id 027

pilot: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift build --key C --pilot

library: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift build --library --jobs $(JOBS)

app: image
	@test -f build/library/manifest.json || (echo "Run make library first"; exit 1)
	cp web/index.html web/style.css web/app.js web/credits.html build/library/
	cp LICENSE LICENSE-CC0 LICENSE-CC-BY-SA build/library/
	@if [ -d web/vendor ]; then cp -R web/vendor build/library/; fi
	@if [ -d web/licenses ]; then cp -R web/licenses build/library/; fi
	$(COMPOSE) up app

single: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift render --id $(ID) --key $(KEY)

enrich: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift enrich

symbolic: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift symbolic --jobs $(JOBS)

pwa: image symbolic
	rm -rf build/pwa
	mkdir -p build/pwa
	cp -R web/pwa/. build/pwa/
	rm -rf build/pwa/corpus
	cp -R build/symbolic build/pwa/corpus
	cp LICENSE LICENSE-CC0 LICENSE-CC-BY-SA build/pwa/
	@echo "PWA written to build/pwa/"

site:
	@test -f build/library/manifest.json || (echo "Run make library first"; exit 1)
	rm -rf site
	mkdir -p site
	cp web/index.html web/style.css web/app.js web/credits.html build/library/app.json site/
	cp LICENSE LICENSE-CC0 LICENSE-CC-BY-SA site/
	@if [ -d web/vendor ]; then cp -R web/vendor site/; fi
	@if [ -d web/licenses ]; then cp -R web/licenses site/; fi
	cp -R build/library/keys site/
	@if [ -d build/pwa ]; then cp -R build/pwa site/pwa; fi
	cp build/library/README.md build/library/known-issues.json site/
	touch site/.nojekyll
	@echo "Static site written to site/"

catalog: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift catalog

test: image
	$(COMPOSE) run --rm scoreshift python3 -m unittest discover -s tests -v

shell: image
	$(COMPOSE) run --rm scoreshift bash

verify: image
	@IMAGE_ID=$$(docker image inspect $(IMAGE) --format '{{.Id}}') \
	 GIT_COMMIT=$$(git rev-parse --short HEAD 2>/dev/null || echo unknown) \
	 $(COMPOSE) run --rm scoreshift python3 -m scoreshift verify

clean:
	@if [ -d build ]; then find build -mindepth 1 -delete; fi

help:
	@echo "make image    Build the pinned toolchain image"
	@echo "make spike    Transpose and render one test piece"
	@echo "make pilot    Build the 20-piece C-major pilot"
	@echo "make library  Build the 12-key library and web app (JOBS=8)"
	@echo "make app      Serve build/library at http://<mac-ip>:8000/"
	@echo "make single   Render one piece: make single ID=031 KEY=G"
	@echo "make enrich   Add difficulty scores to an existing library"
	@echo "make symbolic Build the original-key MusicXML/MIDI PWA corpus"
	@echo "make pwa      Build the offline symbolic PWA"
	@echo "make site     Copy the static app + scores to site/"
	@echo "make catalog  Write build/catalog.json and build/catalog.csv"
	@echo "make test     Run the unit tests inside the container"
	@echo "make shell    Open a shell in the container"
	@echo "make verify   Compare output hashes against the manifests"
	@echo "make clean    Delete generated files under build/"
