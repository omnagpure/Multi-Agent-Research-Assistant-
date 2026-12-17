# Frontend

The web page for the research assistant: Next.js (App Router, TypeScript, Tailwind), built as a
static site (`output: "export"`), so `npm run build` produces plain files in `out/`.

```bash
npm install
npm run dev        # http://localhost:3000, talks to the backend at NEXT_PUBLIC_API_URL
npm run build      # static files in out/
```

Set `NEXT_PUBLIC_API_URL` in `.env.local` (see `.env.example`). It defaults to
`http://localhost:8000`.

- `app/page.tsx`: the page layout
- `lib/api.ts`: health check and reading the backend's event stream
- `lib/useResearch.ts`: all the state of one run, driven by the events
- `components/`: pipeline view, activity log, report, sources

See the main [README](../README.md) and [docs/DEPLOY.md](../docs/DEPLOY.md).
