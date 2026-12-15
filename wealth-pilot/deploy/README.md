# Wealth Pilot in the Lumina workspace

Open `/wealth-advisor/?tab=wealth-pilot` on the Lumina host. The workspace tab uses the Lumina Bearer token to establish an iframe session. Gateway checks the current `wealth:app:wealth-pilot` grant and passes the verified tenant and user identity to the private Python service. The iframe uses `/wealth-advisor/api/wealth-pilot/ui/` for the original Jinja2 pages, static assets, and business requests.

## Deploy

From the Lumina repository root, deploy the base stack with both application overlays.

```sh
docker compose -f docker-compose.yml -f docker-compose.wealth-advisor.yml -f docker-compose.wealth-pilot.yml up -d --build
```

| Variable | Value |
|---|---|
| `WEALTH_PILOT_PROXY_KEY` | Gateway-to-FastAPI key of at least 32 visible ASCII characters, distinct from `WEALTH_ADVISOR_PROXY_KEY` |
| `WEALTH_PILOT_TENANT_ID` | Lumina tenant ID allowed to use this instance |
| `WEALTH_PILOT_DATABASE_URL` | Business database URL |
| `WEALTH_PILOT_ENV_FILE` | Business service configuration, default `./wealth-pilot/app.env` |
| `WEALTH_PILOT_URI` | Optional Gateway upstream, default `http://wealth-pilot:9528` |

Wealth Pilot registers the business routes that Lumina may forward through
`GatewayRoute` and the iframe-only pages through `GatewayUiRoute`. Deploy the
updated Wealth Pilot service before the Gateway version that forwards the
Wealth Pilot prefix.

Use `/health` for the service health probe. Keep port 9528 private. The legacy Nginx configuration in this directory redirects browser bookmarks to the workspace. Update the previous public ingress when switching the deployment.

## Existing business data

New holdings, reports, transactions, feedback, usage events and investor settings use tables prefixed with `wealth_lumina_`. Their owner key is the Lumina tenant and user pair. Existing business tables and the old users table remain intact.

To carry forward already bound data, stop the Wealth Pilot service before the new version accepts business traffic. From the Wealth Pilot directory, point `DATABASE_URL` and `WEALTH_PILOT_TENANT_ID` at the intended instance and preview:

```sh
python -m tools.migrate_lumina_ownership
```

Run the same command with `--apply` to copy those records. The command preserves legacy record IDs, rejects a populated destination and skips accounts with no verified Lumina binding. Repeat runs after a successful copy are safe.
