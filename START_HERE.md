# Corporate Banking Onboarding Brief — Quick Start

## 1. Test Immediately (No API Key Needed)
Open a terminal in this folder and run:

```bash
python3 daily_onboarding_brief.py --dry-run --serve
```

This generates `daily_signals.json` and opens the web app in your browser at `http://localhost:8000/corporate_onboarding_brief_app.html`.

## 2. Turn On Live AI Summaries
1. Install the Gemini SDK once:
   ```bash
   pip install -r requirements.txt
   ```
2. Set your Gemini API key and run:
   ```bash
   export GEMINI_API_KEY="your-api-key"
   python3 daily_onboarding_brief.py --serve
   ```

## 3. Optional: Auto-Send to Teams/Slack or Email
- **Teams or Slack:**
  ```bash
  python3 daily_onboarding_brief.py --webhook-url "https://your-webhook-url"
  ```
- **Email (SMTP):** Set `SMTP_HOST`, `SMTP_USER`, `SMTP_PASS`, and run:
  ```bash
  python3 daily_onboarding_brief.py --email-to "exec1@company.com,exec2@company.com"
  ```

## 4. Optional: Run Automatically Every Weekday
Push this folder to a private GitHub repository and add `GEMINI_API_KEY` (plus `WEBHOOK_URL` or `EMAIL_TO` / `SMTP_*` if desired) under **Settings → Secrets and variables → Actions**. The included `.github/workflows/daily_brief.yml` runs automatically Monday–Friday at 06:30 HKT.
