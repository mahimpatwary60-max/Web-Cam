# CamPhantom — STATUS

- Version: 2.0 (2026-12-26)
- Stack: Python 3.11+, aiogram 3, FastAPI/uvicorn, SQLite, vanilla JS admin SPA

## v2.0 changes
- Render deploy: `render.yaml` blueprint, `$PORT` binding, `/healthz` health check,
  `PUBLIC_URL` auto-filled from `RENDER_EXTERNAL_URL`, `DATA_DIR` env for persistent disk,
  `imageio-ffmpeg` fallback so MP4 remux works without system ffmpeg.
- In-bot admin panel (inline buttons, `panel.py`): users list/card (ban, unban, premium,
  coins, create link, per-user delay), links list/card (toggle, delete, per-link delay),
  coin settings, daily bonus (set amount, grant to all), default delay, settings,
  find user, broadcast.
- New user features: coins balance, daily bonus (2× for premium), extra links cost coins
  after the free daily quota, ban enforcement (banned users blocked; their links expire).
- Capture delay: per-link → per-user → global default, injected into capture page countdown.
- DB auto-migration adds users.coins / banned / last_bonus / delay and links.delay.
- Web admin panel also gets ban/unban, coins (+10 / set), link delay.

## Verified
- py_compile all modules; import check with aiogram 3.
- TestClient smoke: /healthz, /c/<code> delay injection, banned owner → 404, /admin login,
  admin API ban/coins/delay/premium.
- DB functions: coins, spend, claim_bonus once/day, grant_bonus_all, delay priority, ban.

## Notes
- Render free plan sleeps after 15 min idle (use a pinger on /healthz) and has no disk.
- Camera requires HTTPS — Render URLs are HTTPS by default.
