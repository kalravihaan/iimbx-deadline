# My Deadlines

A personal IIMBx deadline tracker, built the same way the "Deadline Dash" site
you asked about almost certainly works: a script logs into IIMBx with your
own credentials, pulls your enrolled courses and their due dates from the
platform's own REST API, and a small static site renders them as live
countdowns.

## How it works

IIMBx runs on **Open edX**. Once logged in, two of its standard REST
endpoints give you everything needed:

- `GET /api/enrollment/v1/enrollment` - your enrolled courses
- `GET /api/course_home/v1/dates/{course_id}` - that course's assignment /
  CLA / live-session due dates

Both just need a valid logged-in session cookie - no special API key or
institutional partnership required. `fetch_deadlines.py` logs in, calls
these two endpoints for each of your active courses, and writes the result
to `public/deadlines.json`. `public/index.html` + `script.js` read that file
and render the countdown UI - no backend needed to serve the site itself.

## 1. Run it locally first

```bash
cd deadline-tracker
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
cp .env.example .env
# edit .env and put in your real IIMBx email + password
python fetch_deadlines.py
```

If it works, `public/deadlines.json` will be filled in with your real
deadlines. Open `public/index.html` in a browser (or run
`python -m http.server --directory public 8000` and visit
`http://localhost:8000`) to see it rendered.

### If login fails

I based the login call (`POST /api/user/v1/account/login_session/` with a
CSRF token) on the standard Open edX login API, but I couldn't test the
actual login step myself — that would mean handling your password, which I
don't do. If `fetch_deadlines.py` errors out on login:

1. Open your browser's DevTools → Network tab.
2. Log out of IIMBx and log back in normally.
3. Find the POST request your login form actually makes (look for something
   under `/api/user/v1/account/` or `/login_ajax`) and compare its URL,
   headers, and JSON body shape to what's in `login()` in
   `fetch_deadlines.py`.
4. Adjust the function to match - it's usually a one-line fix (a different
   field name or endpoint path).

## 2. Automate it

`.github/workflows/update-deadlines.yml` runs the script every 3 hours via
GitHub Actions and commits the refreshed `deadlines.json` back to the repo.

Setup:
1. Push this folder to a new GitHub repo.
2. In the repo's Settings → Secrets and variables → Actions, add two repo
   secrets: `IIMBX_EMAIL` and `IIMBX_PASSWORD`. These are encrypted by
   GitHub and never appear in logs.
3. The workflow will run on schedule, or you can trigger it manually from
   the Actions tab (`workflow_dispatch`).

## 3. Deploy the site (GitHub Pages)

No third-party host needed - the workflow deploys straight to GitHub Pages.

One-time setup:
1. In your repo, go to Settings → Pages.
2. Under "Build and deployment" → "Source," choose **GitHub Actions**.
3. Go to the Actions tab, open "Update deadlines and deploy," and click
   "Run workflow" once. When it finishes, Settings → Pages will show your
   live URL (something like `https://<your-username>.github.io/<repo-name>/`).

After that, every scheduled run (every 3 hours) both refreshes
`deadlines.json` and redeploys the Pages site automatically - nothing else
to click.

## Security notes

- Your password never touches this codebase - it only ever lives in your
  local `.env` (gitignored) or GitHub's encrypted Actions secrets.
- The generated `deadlines.json` is public once deployed (same as the site
  you were reviewing). It contains your course names and assignment titles/
  links, not credentials. GitHub Pages sites are public by default (private
  Pages sites require a paid GitHub plan) - if you'd rather keep this data
  off the public internet, keep the repository itself private and skip the
  Pages deployment, running the site locally instead.
- If you ever suspect your password's been exposed, change it and rotate
  the GitHub secret.

## Customizing

- `classify()` in `fetch_deadlines.py` sorts each due-date into
  `cla` / `midterm` / `assignment` / `liveSession` by keyword-matching the
  title. Tune it if your course titles don't match those patterns.
- Urgency thresholds (`URGENT_MS` / `WARNING_MS` in `script.js`) default to
  24h / 72h, same as the site you reviewed.
