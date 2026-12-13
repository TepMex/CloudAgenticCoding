# Frontend

React and TypeScript sources live in `src/`. The production bundle in `dist/` is embedded into the `babel` binary, so running the server does not require Node.js or Bun.

To rebuild the bundle:

```bash
cd frontend
bun install
bun build ./src/main.tsx --outdir ./dist --minify
cp dist/main.js embed/app.js
cp src/app.css embed/app.css
cp index.html embed/index.html
```

The server embeds `embed/`, because the repository ignores directories named `dist`.
