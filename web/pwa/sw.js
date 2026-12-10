"use strict";

const SHELL_CACHE = "scoreshift-pwa-shell-v28";
const CORPUS_CACHE = "scoreshift-pwa-corpus-v1";
const SHELL = [
  "./",
  "./index.html",
  "./style.css",
  "./app.js",
  "./credits.html",
  "./manifest.webmanifest",
  "./icon-192.png",
  "./icon-512.png",
  "./vendor/verovio/verovio-module.mjs",
  "./vendor/verovio/verovio.mjs",
  "./vendor/verovio/LICENSE",
  "./corpus/corpus.json"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== SHELL_CACHE && key !== CORPUS_CACHE)
          .map((key) => caches.delete(key)),
      ),
    ).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;
      return fetch(request).then((response) => {
        if (response.ok && new URL(request.url).pathname.includes("/corpus/")) {
          const copy = response.clone();
          caches.open(CORPUS_CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      });
    }),
  );
});
