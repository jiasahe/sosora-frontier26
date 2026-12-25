# Deploying the FRONTIER build

This uses new services. It does not touch `sosora-command-demo` or the shared repository. **Nothing has been deployed yet.**

1. **Push `frontier26` to a repository you own**, not the shared `origin`.
2. **API, on Render.** Choose New → Blueprint and set the path to `deploy/frontier/render.yaml`. It creates `sosora-frontier-api` on the free plan. No secrets are needed.
3. **Site, on Vercel.** Create a new project with root directory `frontend` and set:

   ```text
   NEXT_PUBLIC_APP_API_URL=https://<your-render-service>.onrender.com
   NEXT_PUBLIC_HOSTED_DEMO=true
   ```

4. **Connect them.** In Render, set `APP_CORS_ORIGINS` to the exact Vercel address, then redeploy.
5. **Check it.**

   ```bash
   backend/.venv/bin/python scripts/frontier/smoke.py --base https://<api> --origin https://<site>
   ```

   ```bash
   node scripts/frontier/browser_check.mjs --site https://<site>
   ```

## Know before you demo

- Render's free plan sleeps. Open the site a few minutes before judging.
- A restart erases exercises. Residents with an old code see "not found". Start a new exercise.
- The API used about 234 MB in a local run of the hosted entry point. Render's free plan has 512 MB.
- iPhone reports are off by default on a public server, because anyone with the app could reach the exercise. Turn them on in Command, under Resident phone.
- Street tiles come from OpenFreeMap. If they fail, Command draws the local road network instead.

## Tested and not tested

The hosted entry point passed 15 of 15 checks locally, run from the same files the Dockerfile copies. Docker is not installed on the build machine, so **the image itself has not been built**.
