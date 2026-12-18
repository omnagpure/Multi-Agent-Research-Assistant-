# Deploying

The backend (FastAPI) goes on **Render's free plan**. The frontend is a static site, so it goes on
**Cloudflare** as plain files. Both are free. Do the backend first, because the frontend needs its URL.

```
Browser ──▶ Cloudflare (static HTML/JS/CSS) 
   │
   └────▶ Render (FastAPI + agents) ──▶ Groq API, DuckDuckGo / Tavily, web pages
```

## 1. Backend on Render

1. Sign in at [render.com](https://render.com) with your GitHub account.
2. **New → Blueprint**, pick the `Multi-Agent-Research-Assistant-` repo. Render reads `render.yaml`
   from the repo root and sets everything up.
3. Render asks for the values marked `sync: false`:
   - `GROQ_API_KEY`: your Groq key
   - `TAVILY_API_KEY`: your Tavily key
   - `ALLOWED_ORIGINS`: put `http://localhost:3000` for now. You'll change it after step 2.
4. Click **Apply**. The first build takes a few minutes.
5. Open `https://<your-service>.onrender.com/health`. You should see `{"status":"ok"}`.

Things to know about the free plan:
- The server **sleeps after ~15 minutes** with no traffic. The first request after that takes
  about a minute. The frontend calls `/health` on page load to wake it and shows a message.
- If Render asks for a card, use the Hugging Face fallback below.
- Your `.env` file is never uploaded. Keys live only in Render's dashboard.

## 2. Frontend on Cloudflare

The page needs to know the backend URL **when it is built**, because Next.js writes
`NEXT_PUBLIC_API_URL` into the JavaScript files.

1. Sign in at [dash.cloudflare.com](https://dash.cloudflare.com).
2. **Workers & Pages → Create → Import a repository**, pick the repo.
3. Settings:

   | Setting | Value |
   |---|---|
   | Root directory | `frontend` |
   | Build command | `npm run build` |
   | Deploy command | `npx wrangler deploy` |
   | Build variable `NEXT_PUBLIC_API_URL` | `https://<your-service>.onrender.com` (no slash at the end) |

   `frontend/wrangler.jsonc` tells Cloudflare to serve the `out/` folder that `npm run build` creates.
4. Deploy. You get a URL like `https://research-assistant.<you>.workers.dev`.

If your Cloudflare dashboard offers **Pages** instead, the same works there: root directory
`frontend`, build command `npm run build`, output directory `out`, plus the same variable.

## 3. Connect the two

1. In Render → your service → **Environment**, set `ALLOWED_ORIGINS` to your Cloudflare URL,
   for example `https://research-assistant.<you>.workers.dev`. Keep `http://localhost:3000`
   too (comma-separated) if you want to test your local frontend against the live backend.
2. Render redeploys automatically.
3. Open the Cloudflare URL and run one topic end to end.

If the page says it can't reach the server, open the browser's developer tools (F12) →
Console. A "CORS" error means `ALLOWED_ORIGINS` doesn't exactly match the page's address
(check `https`, and no slash at the end).

## Fallback: backend on Hugging Face Spaces (Docker)

Use this if Render asks for a card.

1. At [huggingface.co/new-space](https://huggingface.co/new-space), create a Space with
   **SDK: Docker** (blank template).
2. Copy everything inside `backend/` (including `Dockerfile` and `.dockerignore`, but **not** `.env`
   or `.venv`) into the Space's repository.
3. At the top of the Space's `README.md`, keep the settings block and make sure it says:
   ```yaml
   sdk: docker
   app_port: 7860
   ```
4. In the Space's **Settings → Variables and secrets**, add `GROQ_API_KEY` and `TAVILY_API_KEY`
   as **secrets**, and `ALLOWED_ORIGINS` as a variable.
5. The backend URL is `https://<your-username>-<space-name>.hf.space`. Use it as
   `NEXT_PUBLIC_API_URL` in Cloudflare.

The Dockerfile has not been test-built on the development machine (Docker isn't installed there);
Hugging Face builds it on their servers.

## Checklist

- [x] `/health` on the backend URL returns `{"status":"ok"}`
- [x] Frontend loads and shows "backend online"
- [ ] One full run finishes, citations link to the sources, Download .md works
- [x] `ALLOWED_ORIGINS` contains only your own frontend URL(s)
- [x] Live links added to the README
