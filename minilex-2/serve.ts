const root = `${import.meta.dir}/report`;
const server = Bun.serve({
  port: 4174,
  async fetch(req) {
    const url = new URL(req.url);
    let file = url.pathname === "/" ? "/index.html" : url.pathname;
    const path = `${root}${file}`;
    const blob = Bun.file(path);
    if (!(await blob.exists())) return new Response("Not found", { status: 404 });
    return new Response(blob);
  },
});
console.log(`minilex-2 report on http://127.0.0.1:${server.port}`);
