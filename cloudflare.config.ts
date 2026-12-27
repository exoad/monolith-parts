export default {
  worker: {
    name: "monolith-parts",
    compatibilityDate: "2026-12-17",
    triggers: [{ type: "fetch", pattern: "mono.exoad.net/parts*", zone: "exoad.net" }],
    workersDev: false,
    assets: { notFoundHandling: "404-page" },
  },
};
