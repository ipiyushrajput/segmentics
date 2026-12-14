# End-to-end QA

`e2e.cjs` exercises a running StreamLens through nginx, as a browser behind the load balancer
does: the `/streamlens/` prefix, a realtime run with its report and network log, an aging run
that must name a missing segment, delete, settings, every tab in Chromium (console errors,
form-field audit), and the load an idle page puts on the load balancer.

It runs against stubs, never a real service: `stubs.py` serves fixture channels (one clean, one
with a missing segment). Every value is made up.

## Running it

```bash
# MySQL 8 with a small sort buffer, so a listing that sorts rows fails here and not in PRD
docker run -d --name qa-mysql --network host -e MYSQL_ROOT_PASSWORD=qa-root \
  -e MYSQL_DATABASE=rba -e MYSQL_USER=qa -e MYSQL_PASSWORD=qa-pass mysql:8.0 \
  --port=13306 --sort-buffer-size=262144

mkdir -p qa/out
backend/.venv/bin/python qa/stubs.py qa/out/stubs.json &       # fixture channels

# the backend as a deployed instance (RBA_ENV=production), pointed at MySQL
cd backend && RBA_ENV=production \
  RBA_PUBLIC_ORIGIN=http://127.0.0.1:18080 RBA_CORS_ORIGINS=http://127.0.0.1:18080 \
  DB_ENGINE=mysql DB_HOST=127.0.0.1 DB_PORT=13306 DB_USER=qa DB_PASSWORD=qa-pass DB_NAME=rba \
  .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --port 18010 &

# the bundle, and nginx on :18080 from the shipped template and site
#   (frontend/nginx/streamlens-locations.conf.template, deploy/rba-frontend.nginx.conf)
cd frontend && VITE_BASE_PATH=/streamlens/ npx vite build --outDir <webroot>/streamlens

node qa/e2e.cjs        # prints N/N passed; writes qa/out/results.json and qa/out/shots/
```

`qa/out/` is not committed.
