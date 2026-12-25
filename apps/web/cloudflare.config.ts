// The Worker that serves the web app and the pipeline's data as static assets
// (ADR 0003, docs/web.md). It has no entrypoint: `mise run //apps/web:worker`
// writes the Build Output from the assembled dist/ (`cf deploy dist --dry-run`), and
// the deploy workflow publishes it (docs/delivery.md).
import { defineConfig } from "cf/config";

export default defineConfig({
  worker: {
    name: "railnet",
    compatibilityDate: "2026-12-01",
    // Always set this: without a route or domain in this file, cf turns workers.dev
    // on by default (cf 1.4.0). risu729/infra manages the hostname.
    workersDev: false,
    // Left unset, previewUrls is not sent and preview URLs follow the workers.dev
    // setting; set it so that the Build Output states it.
    previewUrls: false,
    // assets.notFoundHandling stays at its default ("none"): a missing tile must
    // answer 404, never index.html.
  },
});
