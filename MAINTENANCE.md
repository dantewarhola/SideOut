# Sideout maintenance guide

How the site keeps itself up to date, how to check it's working, and what to do each season.

## How it works

```
Supabase (pg_cron)  ──every 30 min──▶  GitHub Actions "Hourly data update"  ──push──▶  main  ──▶  Vercel redeploys
   game hours only                       fetches NCAA, rebuilds data            (only if data changed)
```

1. **Supabase is the clock.** A scheduled job named `sideout-update` runs every 30 minutes from about noon to 1:30 AM Eastern, August through December. All it does is ask GitHub to start the workflow, the same as clicking **Run workflow** yourself. It stores no data.
2. **GitHub Actions does the work** (`.github/workflows/update.yml`):
   - Restores its cache of downloaded games, then asks NCAA.com for the last 4 days of games plus upcoming tournament games.
   - Downloads the box score and play-by-play for any newly finished game.
   - Rebuilds the site data with `scripts/parse.py` into `public/data/<season>/`. Roster photos in `ph/` are kept.
   - Commits and pushes only if the data actually changed. If someone else pushed in the meantime, it pulls and retries.
3. **Vercel** redeploys automatically on every push to `main`. Data files are cached in browsers for up to 5 minutes (`vercel.json`).

A finished game usually shows up within 30 to 40 minutes: up to 30 minutes until the next run, about 2 minutes for the run, and about 1 minute for Vercel.

GitHub's own `schedule:` line is still in the workflow, but GitHub never fired it for this repo. Supabase is what actually starts the runs.

## Checking that it's working

| Where | What you should see |
|---|---|
| GitHub → Actions | New "Hourly data update" runs every :00 and :30 during game hours, with green checks |
| A run's "Commit and push" step | Either `Data update <time>` and a push, or `No changes to the published data` (normal when no game finished) |
| Vercel → Deployments | A new deployment after each data commit |
| Supabase → SQL Editor | `select * from cron.job_run_details order by start_time desc limit 5;` shows `succeeded` |
| Supabase → SQL Editor | `select status_code, content from net._http_response order by created desc limit 5;` shows `204` |

## When something breaks

- **No runs in Actions:** check the two Supabase queries above.
  - `401`: the GitHub token expired or is wrong. Make a new one (see below).
  - `404`: the repo or the workflow file was renamed.
  - No rows at all: the Supabase project may be paused. Open it in the dashboard and click **Resume project**.
- **Run fails at "Fetch new matches":** NCAA.com changed something or was down. Re-run it later. If it keeps failing, the NCAA query hashes in `scripts/scrape.py` may have changed.
- **Run fails at "Commit and push":** usually a conflict with a manual edit. Re-run the workflow.
- **Site shows old scores after a successful run:** check Vercel deployments, then hard-refresh with Ctrl+Shift+R.
- **Run it right now:** GitHub → Actions → Hourly data update → **Run workflow**.

## Supabase cheat sheet

```sql
-- see the schedule
select jobid, jobname, schedule, active from cron.job;

-- pause / resume it
select cron.alter_job((select jobid from cron.job where jobname='sideout-update'), active := false);
select cron.alter_job((select jobid from cron.job where jobname='sideout-update'), active := true);

-- replace the GitHub token
select vault.update_secret((select id from vault.secrets where name='sideout_github_token'), 'NEW_TOKEN');

-- remove the schedule entirely
select cron.unschedule('sideout-update');
```

Free Supabase projects pause after about a week of low activity, and the schedule stops while paused. Supabase emails a warning first. A paused project can be resumed with one click for up to a year.

## Costs

- The repo is private, so GitHub gives 2,000 free Actions minutes a month. Each run bills about 2 minutes.
  - Every 30 minutes in game hours is 28 runs a day, about **1,700 minutes a month**. That's close to the limit.
  - Hourly (`7 0-5,16-23 * 8-12 *`) is about 850 minutes a month, but games show up up to an hour late.
  - Making the repo public makes Actions minutes unlimited, so every 30 minutes (or even every 15) costs nothing.
- Supabase and Vercel stay on their free plans.

## Before each new season (by early August)

Supabase starts the runs again on its own in August. But the workflow and site are set up for 2026, so runs will skip until you do this:

1. **Supabase:** if the project was paused, open it and click **Resume project**.
2. **GitHub token:** if it expired, make a new one (fine-grained, SideOut only, Actions: Read and write) and update the Vault secret (cheat sheet above).
3. **`.github/workflows/update.yml`:** set
   - `SEASON: "2027"`
   - `SEASON_END: "20271222"` (a few days after that year's national final)
4. **`public/index.html`:** find `const SEASONS=[2026,...],CUR=2026;` and add the new year, for example `const SEASONS=[2027,2026,2025,2024,2023,2022],CUR=2027;`.
5. **Tournament dates (December):** in `public/index.html`, find `SCHED={2026:{...}}` and add the new year's regional final, semifinal and final dates. Without this, games whose teams aren't set yet won't appear on the Scores page. The bracket still works.
6. **First run:** click **Run workflow**. With no cache for the new season it downloads everything so far (about 15 minutes). After that, runs take about 2 minutes.

Optional: roster headshots for the new season come from `tools/rosters.py` and `tools/photos.py`. They're a one-time manual step, and players show jersey-number badges until then.

## Files at a glance

| Path | What it is |
|---|---|
| `public/index.html` | The whole site (one page) |
| `public/data/<year>/` | Season data: `index.json.gz`, `pgames.json.gz`, `m/*.json.gz` (matches), `bracket.json`, `ph/` (photos) |
| `public/data/logos.json` | Team logos |
| `scripts/scrape.py` | Downloads games from NCAA.com |
| `scripts/parse.py` | Turns downloaded games into site data |
| `.github/workflows/update.yml` | The update job |
| `vercel.json` | Vercel settings (serves `public/`) |
