# Petit Planet Companion — Automatic Redemption Codes

## What is included

- `index.html` — complete companion file, retaining the full Dish Encyclopedia (no Show more pagination) and the prior event-task, inventory-performance, cooking-availability and login-link work.
- `.github/workflows/petit-planet-codes.yml` — scheduled GitHub Actions workflow (every 6 hours), manual run, and Pages deployment.
- `scripts/update_petit_planet_codes.py` — server-side scraper for the two trusted links already in the companion (Game8 and Gameta).
- `data/petit-planet-codes.json` — seed data and the feed the companion reads.

## One-time GitHub setup

1. Back up the current repository and its current `index.html`.
2. Replace the repository's existing `index.html` with this bundle's `index.html`; add the `.github`, `scripts`, and `data` folders at the repository root. Do not put them inside another nested folder.
3. In the repository, open **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**. This is needed because the workflow publishes the updated JSON and site together.
4. Open **Actions**, select **Update Petit Planet Redemption Codes and Publish Site**, and choose **Run workflow** for the first run.
5. Wait for the run to finish successfully, then refresh the GitHub Pages site.

No personal access token or repository secret is needed. The workflow uses the repository-scoped `GITHUB_TOKEN` with only the permissions declared in the workflow.

## How updates work

GitHub Actions runs every six hours (scheduled runs use UTC), fetches Game8 and Gameta from the server, merges codes by code string, and saves the result to `data/petit-planet-codes.json`. If one source fails or changes its page structure, the script preserves that source's last successful snapshot while still accepting the other source's fresh results. If neither source can be parsed and no previous data exists, it refuses to overwrite the feed with an empty file. The workflow then publishes the site and JSON together on GitHub Pages.

The site displays the newest reported code, reward, posted date, reported expiry, sources, last automatic update, and the other codes found. The existing manual “Mark Checked Today” date remains separate.

## Important limitations

- The scraper depends on the public page structure of Game8 and Gameta. If either site changes its layout or blocks automated requests, that source will be marked stale/unavailable and its last saved data will remain visible.
- “Newest” means newest posted/added date found on either trusted listing; it does not prove a code is redeemable in-game. Always check expiry and redeem in-game.
- The schedule runs on GitHub's UTC clock and may be delayed during high load.
- The first successful Actions run is required before automatic updates begin.

## Local testing

From the repository root, install dependencies and run:

```bash
python -m pip install requests beautifulsoup4
python scripts/update_petit_planet_codes.py
```

