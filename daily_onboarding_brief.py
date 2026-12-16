#!/usr/bin/env python3
"""
Daily Corporate Banking Onboarding Briefing Pipeline
----------------------------------------------------
1. Fetches recent RSS/Atom items from banking & regulatory feeds.
2. Summarizes relevant onboarding, KYC/KYB, and proposition signals via Gemini.
3. Deterministically enforces the <= 300-word executive limit.
4. Writes `daily_signals.json` (for the web app) and `daily_brief.txt`.
5. Optionally sends the brief to Teams/Slack or Email, or opens the web app locally.

Quick Start (No API key needed):
  python3 daily_onboarding_brief.py --dry-run --serve

Live Run:
  pip install google-genai
  export GEMINI_API_KEY="your-api-key"
  python3 daily_onboarding_brief.py --serve
"""

import argparse
import datetime as dt
import functools
import http.server
import json
import os
import smtplib
import socketserver
import sys
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from email.message import EmailMessage
from pathlib import Path
from typing import Any

PILLARS = [
    ("developments", "Key Developments"),
    ("news", "News"),
    ("propositions", "Propositions"),
    ("thought_leadership", "Thought Leadership"),
]

DEFAULT_FEEDS = [
    "https://www.finextra.com/rss/headlines.aspx",
    "https://www.fca.org.uk/news/rss.xml",
]

KEYWORDS = {
    "hsbc", "citi", "citigroup", "jpmorgan", "j.p. morgan", "ubs",
    "onboarding", "kyc", "kyb", "corporate banking", "wholesale",
    "treasury", "tokenized", "tokenised", "digital identity", "cdi",
    "aml", "beneficial ownership", "ubo", "kinexys",
}


def count_words(text: str) -> int:
    return len([w for w in text.strip().split() if w])


def fetch_rss_items(feed_urls: list[str], max_per_feed: int = 12) -> list[dict[str, str]]:
    """Fetch recent headlines & summaries from RSS/Atom feeds using stdlib."""
    collected: list[dict[str, str]] = []
    for url in feed_urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "OnboardingBriefBot/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
            root = ET.fromstring(raw)
            items = root.findall(".//item")[:max_per_feed]
            for item in items:
                title = (item.findtext("title") or "").strip()
                desc = (item.findtext("description") or "").strip()
                link = (item.findtext("link") or "").strip()
                combined = f"{title} {desc}".lower()
                if any(kw in combined for kw in KEYWORDS):
                    collected.append({
                        "title": title,
                        "summary": desc[:500],
                        "source": link or url,
                    })
        except Exception as exc:
            print(f"[warn] Could not fetch {url}: {exc}", file=sys.stderr)
    return collected


def summarize_with_gemini(articles: list[dict[str, str]], audience: str) -> list[dict[str, Any]]:
    """Call Gemini API to structure raw articles into onboarding signals."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = f"""
You are a senior corporate banking intelligence analyst.
From the source items below, extract the most material signals relating to corporate banking onboarding, digital KYC/KYB, client implementation, and institutional propositions.
Prioritize HSBC, Citi, J.P. Morgan, UBS, and major regulatory/industry thought leadership.
Audience: {audience}.

Return a JSON array of 6 to 10 objects. Each object MUST have:
- "bank": one of ["HSBC", "Citi", "J.P. Morgan", "UBS", "Industry"]
- "pillar": one of ["developments", "news", "propositions", "thought_leadership"]
- "priority": integer 1-10 (10 = highest)
- "concise": 1 crisp executive sentence (18-26 words)
- "ultra": ultra-tight 10-15 word summary
- "source": short source label

Source items:
{json.dumps(articles, indent=2)}
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    signals = json.loads(response.text)
    today = dt.date.today().isoformat()
    for idx, sig in enumerate(signals):
        sig["id"] = f"sig-{today}-{idx+1}"
        sig["edition"] = today
        sig["enabled"] = True
    return signals


def sample_dry_run_signals() -> list[dict[str, Any]]:
    today = dt.date.today().isoformat()
    return [
        {
            "id": f"sig-{today}-1",
            "edition": today,
            "bank": "HSBC",
            "pillar": "developments",
            "priority": 10,
            "enabled": True,
            "concise": "HSBC digital onboarding synergies delivered 60,000 new-to-bank customers while CIB servicing agents cut client resolution times by over 30%.",
            "ultra": "HSBC digital onboarding added 60k new-to-bank clients; CIB AI agents cut resolution >30%.",
            "source": "HSBC Results",
        },
        {
            "id": f"sig-{today}-2",
            "edition": today,
            "bank": "Citi",
            "pillar": "developments",
            "priority": 9,
            "enabled": True,
            "concise": "Citi scaled GenAI across 6,000 Services agents in 72 countries, cutting corporate onboarding document review times by 80%.",
            "ultra": "Citi deployed GenAI to 6,000 Services agents, cutting onboarding doc review 80%.",
            "source": "Citi Services",
        },
        {
            "id": f"sig-{today}-3",
            "edition": today,
            "bank": "J.P. Morgan",
            "pillar": "propositions",
            "priority": 10,
            "enabled": True,
            "concise": "J.P. Morgan Kinexys partnered with DBS and Partior to offer Tier-1 multinationals 24/7 tokenized USD settlement with embedded KYC/AML screening.",
            "ultra": "J.P. Morgan Kinexys partnered with DBS/Partior for 24/7 tokenized USD settlement with embedded KYC.",
            "source": "Kinexys / Partior",
        },
        {
            "id": f"sig-{today}-4",
            "edition": today,
            "bank": "UBS",
            "pillar": "news",
            "priority": 8,
            "enabled": True,
            "concise": "UBS reached 608 live AI use cases (+81% YoY), deploying Harvey in Group Legal while expanding APAC corporate and wealth hiring.",
            "ultra": "UBS hit 608 live AI use cases (+81% YoY), deploying Harvey alongside HK hiring.",
            "source": "UBS Disclosures",
        },
        {
            "id": f"sig-{today}-5",
            "edition": today,
            "bank": "Industry",
            "pillar": "thought_leadership",
            "priority": 9,
            "enabled": True,
            "concise": "FCA’s Mills Review warns senior managers must evidence AI gates and real-time Corporate Digital Identity audit trails for onboarding decisions.",
            "ultra": "FCA Mills Review requires senior managers to evidence AI gates and real-time CDI audit trails.",
            "source": "FCA Mills Review",
        },
    ]


def serialize_brief(signals: list[dict[str, Any]], mode: str, edition: str, audience: str) -> str:
    lines = [f"Corporate Banking Onboarding Brief ({edition}) — {audience}"]
    for pillar_id, pillar_label in PILLARS:
        p_items = [s for s in signals if s.get("pillar") == pillar_id]
        if not p_items:
            continue
        lines.append(f"\n{pillar_label}:")
        for item in p_items:
            text = item["ultra"] if mode == "ultra" else item["concise"]
            lines.append(f"- {item['bank']}: {text}")
    return "\n".join(lines)


def enforce_word_cap(
    signals: list[dict[str, Any]],
    word_cap: int = 300,
    audience: str = "Group ExCo & Senior Stakeholders",
) -> tuple[str, int]:
    """Deterministically guarantee the final brief stays <= word_cap."""
    edition = dt.date.today().strftime("%d %b %Y")
    chosen = sorted(signals, key=lambda s: s.get("priority", 0), reverse=True)

    mode = "concise"
    brief = serialize_brief(chosen, mode, edition, audience)
    words = count_words(brief)

    if words > word_cap:
        mode = "ultra"
        brief = serialize_brief(chosen, mode, edition, audience)
        words = count_words(brief)

    while words > word_cap and len(chosen) > 1:
        pillar_counts: dict[str, int] = {}
        for s in chosen:
            pillar_counts[s["pillar"]] = pillar_counts.get(s["pillar"], 0) + 1

        drop_idx = len(chosen) - 1
        for i in range(len(chosen) - 1, -1, -1):
            if pillar_counts[chosen[i]["pillar"]] > 1:
                drop_idx = i
                break
        chosen.pop(drop_idx)
        brief = serialize_brief(chosen, mode, edition, audience)
        words = count_words(brief)

    return brief, words


def send_webhook(webhook_url: str, brief_text: str) -> None:
    """Post the daily brief to a Slack or Microsoft Teams incoming webhook."""
    payload = json.dumps({"text": brief_text}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        print(f"[ok] Webhook dispatched (HTTP {resp.status})")


def send_email(recipients: str, brief_text: str) -> None:
    """Send the daily brief via SMTP using environment variables."""
    host = os.environ.get("SMTP_HOST", "")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "")
    password = os.environ.get("SMTP_PASS", "")
    if not host or not user or not password:
        raise RuntimeError("Set SMTP_HOST, SMTP_USER, and SMTP_PASS to send email.")

    msg = EmailMessage()
    msg["Subject"] = f"[Daily Brief] Corporate Banking Onboarding — {dt.date.today().strftime('%d %b %Y')}"
    msg["From"] = user
    msg["To"] = recipients
    msg.set_content(brief_text)

    with smtplib.SMTP(host, port, timeout=15) as server:
        server.starttls()
        server.login(user, password)
        server.send_message(msg)
    print(f"[ok] Email dispatched to {recipients}")


def serve_app(directory: Path, port: int = 8000) -> None:
    """Serve the web app locally and open it in the default browser."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    with socketserver.TCPServer(("", port), handler) as httpd:
        url = f"http://localhost:{port}/corporate_onboarding_brief_app.html"
        print(f"[ok] Serving app at {url} (Press Ctrl+C to stop)")
        webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[ok] Server stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate <=300-word corporate banking onboarding brief.")
    parser.add_argument("--word-cap", type=int, default=300, help="Maximum word count (default: 300)")
    parser.add_argument("--audience", default="Group ExCo & Senior Stakeholders", help="Target stakeholder audience")
    parser.add_argument("--out-dir", default=".", help="Output directory for JSON and text brief")
    parser.add_argument("--dry-run", action="store_true", help="Run with sample signals without calling Gemini API")
    parser.add_argument("--webhook-url", default=os.environ.get("WEBHOOK_URL", ""), help="Optional Slack/Teams webhook URL")
    parser.add_argument("--email-to", default=os.environ.get("EMAIL_TO", ""), help="Optional comma-separated email recipients")
    parser.add_argument("--serve", action="store_true", help="Launch local web server and open the app in your browser")
    parser.add_argument("--port", type=int, default=8000, help="Local server port (default: 8000)")
    args = parser.parse_args()

    if args.dry_run:
        signals = sample_dry_run_signals()
    else:
        articles = fetch_rss_items(DEFAULT_FEEDS)
        if not articles:
            print("[warn] No matching RSS items found; falling back to sample signals.", file=sys.stderr)
            signals = sample_dry_run_signals()
        else:
            signals = summarize_with_gemini(articles, args.audience)

    brief_text, word_count = enforce_word_cap(signals, word_cap=args.word_cap, audience=args.audience)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "daily_signals.json").write_text(json.dumps(signals, indent=2), encoding="utf-8")
    (out_dir / "daily_brief.txt").write_text(brief_text, encoding="utf-8")

    print(brief_text)
    print(f"\n[ok] Wrote daily_signals.json and daily_brief.txt ({word_count}/{args.word_cap} words)")

    if args.webhook_url:
        send_webhook(args.webhook_url, brief_text)
    if args.email_to:
        send_email(args.email_to, brief_text)
    if args.serve:
        serve_app(out_dir, port=args.port)


if __name__ == "__main__":
    main()
