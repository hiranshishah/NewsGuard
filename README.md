# 🛡️ NewsGuard

> **The Universal Misinformation Bridge**
> 
> *Takes unstructured, chaotic inputs (blurry WhatsApp screenshots, viral text strings, voice transcripts) and synthesizes them into highly structured, actionable fact-checks.*

---

## ⚡ Overview

NewsGuard is a production-ready, ultra-objective misinformation analysis application powered by **Gemini 2.5**. Designed for speed and absolute accuracy without relying on complex external third-party tools, NewsGuard accepts raw multimodal inputs (Text, Images, Audio) and strictly maps them to guaranteed JSON credibility scores to prevent the spread of societal panic.

## ✨ Features

* **Multimodal Validation:** Fact-check dubious news articles, voice record a fast-spreading rumor, or drop in a viral social media screenshot. 
* **Native Gemini Ingestion:** Fully bypasses intermediary translation or speech-to-text layers by relying natively on Gemini's multimodal reasoning.
* **Psychological Triage:** Detects more than just "false" or "true" by automatically extracting hidden psychological **Manipulation Tactics** (e.g., *Cherry-Picking*, *Fear Mongering*, *Decontextualization*).
* **Guaranteed JSON Schemas:** Leverages Python Pydantic class mappings to force the AI into generating a strict, infallible JSON payload.
* **Premium Dashboard:** Ships with a pristine, Vanilla HTML/CSS Glassmorphism UI that automatically scales and visualizes credibility metrics.

---

## 🚀 Quick Setup & Deployment

### 1. Local Testing
```bash
# Install Dependencies
pip install -r requirements.txt

# Configure Your Gemini Key
# Rename .env.example to .env and insert:
GOOGLE_API_KEY="AIzaSy...YourKey"

# Spin up the FastAPI Server
python main.py
```
*Navigate your browser to [http://localhost:8080](http://localhost:8080) to interact with the UI!*

### 2. Live Cloud Run Deployment
With a linked billing account and the Google Cloud CLI installed:
```bash
# 1. Store the Gemini Key securely in Secret Manager
echo -n "YOUR_API_KEY" | gcloud secrets create GEMINI_API_KEY --data-file=-

# 2. Package & Deploy!
gcloud run deploy newsguard \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-secrets="GOOGLE_API_KEY=GEMINI_API_KEY:latest" \
  --memory 1024Mi
```

---
*Built for speed, accuracy, and societal benefit.*
