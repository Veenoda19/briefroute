# BriefRoute

A single-reviewer Python app for triaging agency requests. A project manager pastes a brief, checks the proposed team, summary and follow-up question against the original, then approves or rejects it. Optional Slack delivery happens only after approval.

## Try it on Windows (PowerShell, Python 3.12)

Extract the archive, open the folder containing app.py and run:

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m unittest -v
$env:APP_TOKEN = [guid]::NewGuid().ToString("N")
$env:APP_TOKEN | Set-Clipboard
.\.venv\Scripts\python -m uvicorn app:app
~~~

Open http://127.0.0.1:8000 and paste the copied **app token** in the top right. Try fixed sample, approve it and reload the queue. This uses no model or webhook. Never enter an OpenAI key into this web page.

## Live mode

Stop the server with Ctrl+C. Create a project key at https://platform.openai.com/api-keys with API billing enabled. In the same terminal run:

~~~powershell
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('',(Read-Host 'OpenAI key' -AsSecureString)).Password
.\.venv\Scripts\python evaluate.py
.\.venv\Scripts\python -m uvicorn app:app
~~~

Live drafts and evaluations incur API usage. The default model is gpt-4.1-mini. Set OPENAI_MODEL to an available Responses API model supporting strict function calling if needed. Use synthetic data only. Try "The WordPress contact form returns 500 after submission." Check that Engineering is suggested and no unsupported facts were added. Reject incorrect drafts and resubmit with clearer information.

For Slack, set SLACK_WEBHOOK_URL privately on the server to a test channel's incoming webhook URL before starting. The approved summary, question and team are sent as plain text. Without it, decisions are local. No .env loader is used.

## Publish to GitHub and deploy to Render

1. Create an empty GitHub repository named briefroute. In the extracted folder run the following commands. Review the staged filenames before committing. Never commit credentials or the database.

~~~sh
git init -b main
git add .
git status
git commit -m "Add agency brief routing with human review"
git remote add origin https://github.com/Veenoda19/briefroute.git
git push -u origin main
~~~

**Quick deploy alternative after step 1** — In the Render dashboard choose New → Blueprint, connect this repo and select the included render.yaml. Enter a fresh random APP_TOKEN and your OPENAI_API_KEY privately when prompted. Review plan availability before deploying. Continue at step 4. For manual setup follow steps 2–3.

2. At https://dashboard.render.com create a Web Service from this repository. Choose Docker with the included Dockerfile. Set the health check path to /health. Use one instance. The image reads PORT automatically.
3. In the service environment set APP_TOKEN to a new random secret (32+ characters), OPENAI_API_KEY to the project key and optionally SLACK_WEBHOOK_URL. Save the app token in your password manager. Deploy and open the HTTPS URL. Only the app token goes in the browser.
4. Check /health, try the sample, reject a live draft, then approve a second one in a test channel. Confirm just one Slack post. For a public portfolio, share screenshots or a recording with synthetic data and no secrets. Keep access private.
5. SQLite uses queue.db. On ephemeral hosting records disappear after redeploy or restart. For persistence mount a writable disk and set DB_PATH to a file on it, e.g. /data/queue.db.

## Design and failure cases

POST /draft forces one draft_ticket call. The server validates the arguments using Pydantic, stores a pending ticket and returns the ID. GET /pending returns the latest 30 outstanding items. POST /ticket/{id}/approve or /reject changes only pending records. Use /docs with the bearer token for interactive REST calls.

- The model cannot select a webhook URL or approve its own proposal. Team labels are constrained. Valid schema does not guarantee truthful content. Compare every draft with the original.
- Timeouts, 429 and 5xx responses allow at most three model attempts with backoff. A retry may incur another charge. Invalid calls fail closed.
- An atomic database update prevents duplicate approval. A crash after commit can lose delivery. An ambiguous Slack timeout is never automatically retried. Check Slack manually before forwarding. A durable outbox and reconciliation would be the next improvement.
- This is a portfolio prototype. One shared token grants full review access. Before wider use add individual authentication, rate limits, audit logs, data retention controls and monitoring. SQLite stores original briefs in plain text.

## Evaluation and interview notes

Offline tests mock outbound requests. GitHub Actions runs them on pushes and pull requests. They check workflow logic, not model accuracy. The separate live evaluation scores eight synthetic briefs by exact team match, including vague input and an instruction override. It exits nonzero on a mismatch. Record model, prompt revision, errors and score before and after each change. Repeat runs and expand the held-out set before drawing conclusions.

For a pilot, ask a consenting reviewer to time manual triage and assisted triage on comparable synthetic briefs. Record corrections, missed risks, delivery failures and seconds per accepted ticket including review. Report observed results only. Be ready to explain why the model never receives a send tool and how you handle an uncertain delivery.

## Reading the dashboard

GET /metrics counts pending, approved and rejected live tickets in the current database. Fixed samples are excluded. Approval means a person accepted the draft, independent of Slack delivery. These counts do not measure time saved or model accuracy. Use the separate evaluation for routing accuracy.
