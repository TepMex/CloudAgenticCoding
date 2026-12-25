const root = import.meta.dir;
Bun.serve({
  port: 4173,
  async fetch(req) {
    const url = new URL(req.url);
    let file = url.pathname === "/" ? "/index.html" : url.pathname;
    const dist = `${root}/dist${file}`;
    const f = Bun.file(dist);
    if (await f.exists()) return new Response(f);
    return new Response(Bun.file(`${root}/dist/index.html`));
  },
});
console.log("polyglot-llm static report on http://127.0.0.1:4173");
