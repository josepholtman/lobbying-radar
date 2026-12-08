# Undercurrent

Tracks where US federal lobbying money is moving, groups it into sectors, and publishes quarterly AI-written briefs tailored to each visitor's sectors and goals.

**Live site:** `https://YOUR-USERNAME.github.io/lobbying-radar/` (replace after setup)

## How it works

```
LDA.gov API ──► pipeline/fetch_lda.py ──► data/quarters/*.json   (per-quarter summaries)
                                              │
                pipeline/build_dashboard.py ◄─┘──► docs/data/dashboard.json
                pipeline/generate_briefs.py (Claude Haiku) ──► docs/data/briefs.json
                                              │
                docs/ (static site on GitHub Pages) reads both JSON files
```

- GitHub Actions runs the pipeline monthly and commits the updated data.
- There's no server or database. Only aggregated summaries are stored, which keeps the project free and small.
- Method choices (amount field, even split across issue areas, amendment handling, sector grouping, 12-month growth) are documented in the code and in the site FAQ.

---

## Setup (about 45 minutes, done once)

### 1. Put the code on GitHub
1. Sign in at github.com and click **New repository**.
2. Name it `lobbying-radar`, select **Public**, and click **Create repository**. Don't tick any boxes.
3. On the empty repo page, click **uploading an existing file**.
4. Unzip `lobbying-radar.zip` on your computer.
5. Open the folder and drag **everything inside it** into the browser window.
   - On a Mac, press **Cmd + Shift + .** in Finder first to show hidden items. The `.github` folder must be included.
   - On Windows, tick **View → Hidden items** in File Explorer first.
6. Click **Commit changes**.
7. Check that the repo now shows `.github`, `data`, `docs` and `pipeline`.
   - If `.github` is missing, click **Add file → Create new file**.
   - Type `.github/workflows/refresh.yml` as the name, paste in that file's contents, and commit.

### 2. Turn on the website
1. In the repo, go to **Settings → Pages**.
2. Set **Source** to **Deploy from a branch**, **Branch** to `main`, and the folder to `/docs`.
3. Click **Save**.
4. Wait about 2 minutes, then refresh the page. The site's address appears at the top.
5. Open it. You'll see **sample data** with a notice saying so.

### 3. Add your lobbying API key
1. Register for a free API key on lda.gov (in its API section).
2. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**.
3. Set **Name** to `LDA_API_KEY`, paste the key as the **Secret**, and save.

### 4. Test the data connection
1. Go to **Actions → Refresh data → Run workflow**, choose **mode: test**, and click **Run workflow**.
2. Open the run, then open the **Download lobbying data** step.
3. Copy its output and send it to Claude. It shows the total number of filings per quarter and the data fields, which confirms the scripts match the API.

### 5. Load 10 years of history
Run the workflow once per year of history:
1. Choose **mode: backfill**.
2. Enter a year in **years**, e.g. `2016`. Leave **briefs** unticked.
3. Repeat for each year up to the current year.

Notes:
- Each run saves its progress. If a run stops at its time limit, run the same year again and it continues where it left off.
- Only one run happens at a time. Extra runs wait in a queue.
- The sample data is replaced automatically after the first backfill run.

### 6. Turn on AI briefs (the only paid step)
1. Go to console.anthropic.com and buy **$5** of credits.
2. Under **Settings → Limits**, set a monthly spend limit, if one is offered.
3. Create an API key.
4. Add it to the repo as a secret named `ANTHROPIC_API_KEY` (same steps as in step 3).
5. Run the workflow with **mode: latest** and **briefs** ticked.

After that, monthly runs only call Claude when a new quarter arrives, about 16 short requests per quarter.

### 7. Keeping it running
- GitHub disables scheduled workflows in repos with no activity for 60 days, and it emails you before doing so.
- The monthly run usually commits new data, which counts as activity. If you get the email, click the link in it to keep the workflow on.

---

## Roadmap
- [x] Phase 1: lobbying data, dashboard, personalised briefs, FAQ
- [ ] Phase 2: Federal Register rules plus a methodology page testing whether lobbying growth comes before rulemaking
- [ ] Phase 3: USAspending contract totals, company/issue search

## Limitations
- Issue areas are policy topics, not industries. Sector totals are approximate.
- The data shows spend, not the position lobbied for, and not outcomes.
- AI briefs are generated automatically from the figures and not individually reviewed.

*Source: LDA.gov. Senate Office of Public Records cannot vouch for the data or analyses derived from these data after the data have been retrieved from LDA.gov.*
