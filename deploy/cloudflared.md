# Deploying Avatar behind Caddy + Cloudflare Tunnel

Avatar is local-first and refuses non-loopback clients. The shared-server deployment keeps that
boundary: Caddy terminates the public Cloudflare quick tunnel, requires Basic Auth, rewrites the
upstream `Host`/`Origin` to Avatar's canonical loopback origin, and proxies to Avatar on
`127.0.0.1:8791`. Avatar itself stays loopback-only with its full Host/Origin checks intact.

```text
Internet -> Cloudflare quick tunnel (https) -> Caddy 127.0.0.1:8085 (Basic Auth)
         -> Avatar 127.0.0.1:8791 (loopback only, canonical origin http://127.0.0.1:8791)
```

Existing sibling services keep their ports; Avatar uses Caddy `8085` and app `8791`.

## Files on the server

- `~/avatar` — clone of the repo, installed into `~/avatar/.venv`.
- `~/avatar/Caddyfile.avatar` — port 8085, Basic Auth (same shared user/hash as the other sites),
  upstream `127.0.0.1:8791`, `header_up Host {upstream_hostport}` and
  `header_up Origin "http://127.0.0.1:8791"`.
- `~/avatar-url.txt`, `~/avatar.pid`, `~/avatar-tunnel.pid`, `~/avatar-service.log`,
  `~/avatar-tunnel.log` — runtime files outside the repo.

The Caddy Basic Auth hash is copied from the existing `~/Caddyfile.portmemo` on the server; no
credential is stored in this repository.

## Start / restart

```bash
cd ~/avatar
bash deploy/avatar-start.sh
```

The script is idempotent: it keeps a live quick-tunnel URL when possible, starts Caddy only if
`:8085` is not listening, restarts the Avatar service on `:8791`, and updates the tunnel if needed.
After a reboot a new quick-tunnel hostname is created and saved to `~/avatar-url.txt`.

## Public demo

Because the public deployment is behind Basic Auth, the fixture demo can be seeded from the server:

```bash
cd ~/avatar
.venv/bin/avatar demo --url http://127.0.0.1:8791 --speed 0.4
```

Open `cat ~/avatar-url.txt` in a browser; sign in with the shared Basic Auth user. The public
instance runs the same committed build as the repo, with no model keys and no outbound calls.

## Verify

```bash
url=$(cat ~/avatar-url.txt); host=${url#https://}
curl -s -o /dev/null -w '%{http_code}\n' "https://$host/"            # 401 without Basic Auth
curl -s -u "michael:<password>" "https://$host/api/health"          # 200 JSON
curl -s -u "michael:<password>" "https://$host/api/ready"           # 200 ready
```

Quick tunnels (`trycloudflare.com`) get a new hostname when `cloudflared` restarts. For a stable
address, replace the quick tunnel with a named Cloudflare tunnel and DNS record; the Caddy + Avatar
side does not change.

## Notes

- Never expose Avatar directly without Caddy Basic Auth. Avatar trusts loopback and has no remote
  user auth of its own.
- The public deployment is a demo/viewer. Browser delete/clear actions work through Caddy because
  `Origin` is rewritten to the canonical loopback origin; mutations still require
  `X-Avatar-Client`. Do not put sensitive agent transcripts on the public instance.
- `nohup` processes are not systemd units; restart with the start script after a server reboot.
