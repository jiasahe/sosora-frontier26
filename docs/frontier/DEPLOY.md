# Deploying the FRONTIER build

This uses new services. It does not touch `sosora-command-demo` or the shared repository. **Nothing has been deployed yet.**

1. **API, on Render.** Open [render.com/deploy](https://render.com/deploy?repo=https://github.com/jiasahe/sosora-frontier26) and choose Apply. It reads [`render.yaml`](../../render.yaml) and creates `sosora-frontier-api` on the free plan. No secrets are needed.
2. **Site, on Vercel.** [Import the repository](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fjiasahe%2Fsosora-frontier26&root-directory=frontend&project-name=sosora-frontier26) with root directory `frontend`, project name `sosora-frontier26` and:

   ```text
   NEXT_PUBLIC_APP_API_URL=https://sosora-frontier-api.onrender.com
   NEXT_PUBLIC_HOSTED_DEMO=true
   ```

3. **If either address comes out different,** update `APP_CORS_ORIGINS` in Render or `NEXT_PUBLIC_APP_API_URL` in Vercel, then redeploy.

The October project's own Render settings are kept in [`deploy/original-render.yaml`](../../deploy/original-render.yaml).

4. **Check it.**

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
