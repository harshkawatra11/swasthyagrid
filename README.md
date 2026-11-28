<div align="center">

# SwasthyaGrid

*Forecast the stock-out before it happens, propose the fix, watch the truck move, close the loop when the delivery is confirmed.*

[![Live App](https://img.shields.io/badge/Live_App-d1pms6xa87c067.cloudfront.net-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://d1pms6xa87c067.cloudfront.net)
[![AWS](https://img.shields.io/badge/Runs_on-AWS_Sydney_(ap--southeast--2)-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](#runs-on-aws)
[![Amazon Bedrock](https://img.shields.io/badge/Amazon_Bedrock-gpt--oss-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white)](#runs-on-aws)
[![Backend tests](https://img.shields.io/badge/backend_tests-461_passing-19b98c?style=for-the-badge&logo=pytest&logoColor=white)](#testing-and-evaluation)
[![Frontend tests](https://img.shields.io/badge/frontend_tests-278_passing-19b98c?style=for-the-badge&logo=vitest&logoColor=white)](#testing-and-evaluation)
[![License](https://img.shields.io/badge/license-Apache_2.0-93691f?style=for-the-badge)](LICENSE)

[![Next.js](https://img.shields.io/badge/Next.js_16-000000?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Gnani Prisma](https://img.shields.io/badge/Gnani_Prisma_v2.5-speech_to_text-5b8def?style=for-the-badge)](https://www.gnani.ai)
[![Gnani Timbre](https://img.shields.io/badge/Gnani_Timbre_v2.5-text_to_speech-5b8def?style=for-the-badge)](https://www.gnani.ai)
[![Gnani Evon](https://img.shields.io/badge/Gnani_Evon_v3.3-primary_LLM-5b8def?style=for-the-badge)](https://huggingface.co/gnani/gnani-evon-v3.3-30B-A3B)
[![Gemini](https://img.shields.io/badge/Gemini-fallback-9b87f5?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev)

[Runs on AWS](#runs-on-aws) &middot;
[The problem](#the-problem) &middot;
[The loop](#the-loop-not-five-screens) &middot;
[Voice stack](#voice-and-language-stack) &middot;
[The stack](#a-map-of-the-stack) &middot;
[Architecture](#architecture) &middot;
[The loop, end to end](#the-loop-end-to-end) &middot;
[Voice agent](#voice-agent-deep-dive) &middot;
[Supply chain](#supply-chain-module-deep-dive) &middot;
[Recommendation engine](#recommendation-engine-deep-dive) &middot;
[Impact model](#impact-model) &middot;
[Deployed environments](#deployed-environments) &middot;
[Run it](#running-it-locally) &middot;
[Testing](#testing-and-evaluation) &middot;
[Code for a Billion](#code-for-a-billion)

</div>

---

## Runs on AWS

Live: **https://d1pms6xa87c067.cloudfront.net** (Amazon CloudFront in front of one Amazon EC2 instance in Sydney, `ap-southeast-2`).
Built for Techfest 2026-27 Campus to Cloud, sponsored by AWS. All stock, facility and delivery data is simulated.

The prototype runs in Sydney because the hackathon's AWS project only allows that region. A state deployment would
move to Mumbai (`ap-south-1`) by changing one variable (`REGION` in `deploy/aws/deploy.sh`, `AWS_REGION` in the
backend). Data in the prototype is held in Sydney, not in India.

| AWS service | What it does in SwasthyaGrid | Why this one |
|---|---|---|
| Amazon CloudFront | One HTTPS URL for the app, the REST API, the live stream and the voice WebSocket | TLS and WebSockets with no certificate to manage; edges in India |
| Amazon EC2 (t8i.small, Amazon Linux 2023) | Runs Nginx, the Next.js frontend and the FastAPI backend in Docker | The backend holds a live simulation loop, a server-sent event stream and voice sockets, which need a long-running process |
| Amazon Bedrock (openai.gpt-oss-120b) | Answers typed and spoken questions and drafts register lines, calling tools that read live data | Managed model in Sydney; short-term API keys minted from the instance role, so no model secret sits on the server |
| Amazon S3 | Keeps a snapshot of the supply-chain state and the release bundles | A rebuilt instance resumes where it left off; versioned and encrypted |
| AWS Systems Manager | Parameter Store holds speech keys as SecureString; Run Command deploys each release | No SSH port open; no keys in the image or the repository |
| Amazon CloudWatch Logs | Collects backend, frontend and Nginx logs | One place to read errors during the demo |
| AWS IAM | One instance role with only the permissions above | Least privilege |
| AWS Budgets | Alert at 80% of a $10 monthly budget | Keeps the build inside Free plan credits |

What stays outside AWS: Gnani Vachana speech (Sarvam as fallback) for Indian-language speech to text and voice,
because their Hindi and Hinglish models are the reason the register works by voice. If every model or speech key is
missing, the rule parser and typed entry still work.

Architecture:

    Browser (centre staff, district officer)
       │ HTTPS / WSS
    Amazon CloudFront ──► EC2 (Nginx :80)
                             ├─ /      → Next.js 16 (sg-frontend)
                             └─ /be/   → FastAPI (sg-backend) ──► Amazon Bedrock (LLM)
                                                              ├─► Amazon S3 (state snapshot)
                                                              ├─► SSM Parameter Store (keys)
                                                              ├─► CloudWatch Logs
                                                              └─► Gnani / Sarvam (speech)

Deploy your own: see [docs/11-aws-deployment.md](docs/11-aws-deployment.md).

## Build for Bharat (Wispr Flow × Scaler): run it in one command

```bash
docker compose up --build
```

Then open <http://localhost:3000>. The backend answers on <http://localhost:8000/health>. No `.env` file and no keys are needed to start. All stock, facility and delivery data is simulated.
r
The hosted backend was not reachable on 28 Nov 2026 (see [Deployed environments](#deployed-environments)), so use this local run to try the voice register.

### The task done by speaking: the PHC stock register

Staff at a government primary or community health centre (PHC or CHC) in a village or a tier 2 or tier 3 town end the day by updating the stock register. In SwasthyaGrid they open **Voice register** (`/register`), choose the facility, hold the microphone and say the entry in Hindi, Hinglish or English.

1. Speak: "Paracetamol ke 120 strip aaye, 30 diye", or "ORS 40 sachet received, 25 issued, 3 expired".
2. The app transcribes it and splits it into lines: medicine, received, issued, wasted.
3. It reads the lines back with the new balance and asks "Confirm?". Medicines outside the catalogue are flagged and are never written.
4. Say "haan, confirm" or tap **Confirm and save**. Say "nahi" or tap **Discard** to drop it. Nothing is written before this.
5. Stock, days of cover, facility risk and recommendations recompute, and the Command Centre shows the new numbers.

Without a speech key the same sentence can be typed in the box under the microphone.

The catalogue holds 12 medicines: 7 tracer medicines and a chronic basket of Amlodipine 5 mg, Telmisartan 40 mg, Metformin 500 mg, Glimepiride 1 mg and Atorvastatin 10 mg. The built-in rule parser reads all 14 utterances in its test set (`backend/tests/test_register_parser.py`). That is a test set, not a field accuracy figure.

### Keys (all optional)

Copy `.env.example` to `.env` and fill in what you have.

| Key | Turns on |
|---|---|
| `GNANI_API_KEY` | Speech in and out through Gnani Prisma and Timbre |
| `SARVAM_API_KEY` | Speech fallback through Sarvam, and Sarvam 105B as the third language model |
| `GEMINI_API_KEY` | Gemini for the voice agent, register parsing, briefing and typed Ask |
| `EVON_BASE_URL` | Gnani Evon v3.3, only when you host an endpoint for it |

### Fallback chains

- **Speech:** Gnani, then Sarvam. It switches on a connect error, HTTP 401, 403, 429 or 5xx, or a socket that closes before the first transcript or audio chunk. It never switches once a turn has produced output. A failed provider is parked for 60 seconds. The voice page names the provider that served each turn.
- **Language model:** Evon v3.3 (only when `EVON_BASE_URL` is set), then Gemini 3.5 Flash Lite, then Sarvam 105B. `LLM_PRIMARY=gemini` swaps the first two. The typed Ask endpoint uses Gemini only.
- **Register parsing:** the language model first, then the built-in rules if no model is configured, the call fails, or the reply names a medicine or quantity that was not said.

### What runs with no keys

| Works | Needs a key |
|---|---|
| Command Centre, recommendations, dispatch, fleet, drivers, inventory and the other dashboards | Microphone input and spoken replies |
| Forecasts, risk flags and transfer proposals (rules, no model) | Voice Control Room answers (a language model key) |
| Voice register by typing: parse, read back, confirm, stock update | AI-written briefing (without a key it is a template) |

`/voice` and `/register` say "Speech key not set" when no speech key is present.

---

## The problem

Across India's public healthcare system, 38,241 Primary Health Centres and Community Health Centres (31,882 PHCs and 6,359 CHCs, MoHFW *Health Dynamics of India* 2022-23) provide frontline care. Operational data from these facilities often lives in paper registers, spreadsheets and monthly summaries. When a rural PHC runs out of Anti-Snake Venom, Anti-Rabies Vaccine, Oxytocin or Adrenaline, the district office can learn about it days after the stock reached zero, while a sibling facility a short drive away holds a surplus of the same item.

Health management information systems mostly record what went wrong last month. They do not forecast tomorrow's depletion or work out where stock should move. SwasthyaGrid computes stock burn rates and bed saturation ahead of time, proposes inter-facility and warehouse-to-facility movements with a confidence score and stated reasons, and requires a human approval before anything is dispatched.

## The problem, in numbers

**Scale.** Key-medicine availability in public facilities ranges from 45% to 80% across state studies: 45.2% in Punjab (80 facilities), 51.1% in Haryana, 72.2% in Puducherry's state PHCs, 74.2% in Gadag, Karnataka, and 77% in Puducherry's central PHCs (PMC8654139, PMC10292169, Kotwani 2015). 60% of Haryana's medicine gaps last 3 to 6 months, not days.

**Severity: who is hurt when the shelf is empty.**

| Condition | Medicine a PHC must hold | Burden in India |
|---|---|---|
| Snakebite | Anti-snake venom | 58,000 deaths a year (eLife 2020) |
| Rabies | Anti-rabies vaccine | 5,726 deaths a year (WHO) |
| Childbirth | Oxytocin | MMR 93 per 1,00,000 births (SRS 2019-21) |
| Dengue | IV fluids | outbreak signal 4 to 6 weeks before the peak (IDSP study) |

**Economic loss, on both sides of the same shelf.** Families pay: 43.4% of India's health spending is out of pocket (NHA 2022-23, down from 64.2% in 2013-14), and in Odisha over 70% of people buy medicines privately when the public facility has none. The state loses stock it already paid for: CAG audits found ₹390.26 Cr of medicine expired in Telangana's stores and ₹168 Cr in Odisha's, about ₹1.97 Cr and ₹0.96 Cr per district per year; Telangana also issued ₹17.13 Cr of drugs with 1 to 89 days of shelf life left. More staff cannot close the gap either: 79.9% of CHC specialist posts are unfilled (MoHFW HDI 2022-23).

The medicine is often already inside the district. Nobody adds up facility stock district-wide each morning, because it is nobody's job. SwasthyaGrid makes it one officer's five-minute job; see [Impact model](#impact-model) for what that is worth at national scale.

## The loop, not five screens

A district officer's real question is never "show me a dashboard." It is one continuous chain: *what is wrong, what should I do about it, is it actually moving, can I ask about it in my own words, and did it arrive.* SwasthyaGrid is built as that one loop, with every screen handing off into the next rather than five unrelated tools that happen to share a sidebar:

1. **Command Centre** forecasts the risk: which facilities are critical, which medicines are about to run out, which districts are under bed pressure.
2. **Recommendations** turns a forecast into a proposed move (a warehouse-to-facility replenishment, a lateral transfer between two facilities, a bed redirect, a staff transfer), each with a stated reason and a confidence score. A human approves, modifies or rejects it; nothing dispatches itself.
3. **Supply Chain** turns an approval into a real truck: a vehicle and driver are assigned, the truck moves on real road geometry, and its status is derived from a simulated trip timeline, not hand-waved.
4. **Voice** lets an officer ask about any of this out loud, in Hindi, Hinglish or English, grounded in the same live state the dashboard shows, with a full trace of which tools were called.
5. **The intake CRM** is where the receiving facility confirms delivery. Confirming raises stock in Firestore inside a transaction.
6. **Command Centre, again.** The facility's risk drops, live, on every open browser tab, with no reload.

At the default 60x simulated clock, that whole loop, from approving a recommendation to watching the receiving facility's risk chip turn from Critical to Healthy, fits in about four minutes. See [The loop, end to end](#the-loop-end-to-end) for the exact sequence and the [Demo script](#demo-script-about-four-minutes) to drive it yourself.

## Voice and language stack

### Why this stack

A district officer asks questions half in Hindi and half in English in the same sentence ("Kota mein kitne PHC critical hain?"). Gnani is built Indic-first rather than Indic-adapted: Evon trains on Indic-majority data from the start instead of fine-tuning an English-first model, and Prisma and Timbre are tuned for Indian speech, including 8 kHz telephony audio, not just studio-quality English. One vendor, Gnani.ai, now covers every stage of the voice pipeline: what the officer says, what the model understands, and what they hear back.

### The voice pipeline

```mermaid
sequenceDiagram
  participant Mic as Microphone (16 kHz PCM16)
  participant WS as /ws/voice
  participant STT as Gnani Prisma v2.5
  participant Turn as Turn controller
  participant LLM as LLM router (Evon v3.3 -> Gemini)
  participant Tools as 13 grounded tools
  participant Seg as Sentence segmenter
  participant TTS as Gnani Timbre v2.5
  participant Orb as Glass orb

  Mic->>WS: 1024-byte PCM16 frames
  WS->>STT: binary frames over WebSocket
  STT-->>WS: one final transcript per utterance (no partials)
  WS->>Turn: confirms barge-in, coalesces the turn
  Turn->>LLM: turn + tool schemas
  LLM-->>Turn: tool_calls, or a streamed answer
  Turn->>Tools: execute concurrently
  Tools-->>Turn: grounded results
  Turn->>LLM: tool results, ask for the answer
  LLM-->>Seg: streamed answer text
  Seg->>TTS: one sentence at a time (Gnani allows 1 active request)
  TTS-->>WS: 24 kHz PCM, one request's audio at a time
  WS-->>Orb: phase = speaking, audio level drives motion
```

### Gnani Prisma v2.5 (speech-to-text)

- **What it is.** Gnani's default STT model for Indian languages, streamed over a WebSocket at `wss://api.vachana.ai/stt/v3/stream`.
- **Languages.** `en-IN`, `hi-IN`, `bn-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `pa-IN`, `ta-IN`, `te-IN`. SwasthyaGrid's `auto` language preference maps to `hi-IN`, which handles an officer's Hinglish code-switching well enough in practice; `GNANI_STT_MODEL=prisma-v3.0` opts into automatic language detection across up to four candidate languages instead.
- **The handshake, not a query string.** Every session parameter (`language_code`, `model`, `format`, VAD tuning) is sent as a header on the WebSocket upgrade, not a query parameter. `format=transcribe` is used by default so stock counts come back as digits ("2 critical") instead of spelled-out numbers.
- **Binary frames, not JSON.** The browser's 100&nbsp;ms microphone chunks (3200 bytes at 16&nbsp;kHz/16-bit) are repacked into exact 1024-byte binary frames (`FrameSplitter` in `backend/app/voice/gnani_stt.py`), because Gnani's contract requires that exact frame size.
- **No partial transcripts.** Unlike Sarvam, Gnani's default configuration (`partials_enabled: false`, confirmed live in the Nov 2026 probe) sends only a final transcript per utterance. SwasthyaGrid turns this into a feature rather than working around it: the final transcript is echoed to the UI as the instant line *and* fed to the turn coalescer to confirm a barge-in, instead of waiting on a separate partial stream.
- **Reconnect.** A dropped socket reconnects up to three times, replaying about a second of buffered frames so speech during the reconnect is not lost.
- **Session limits.** 15 minutes per streaming session, 60 second idle timeout by default (configurable 5 to 900 seconds via a header).

### Gnani Timbre v2.5 (text-to-speech)

- **What it is.** 42 voices across 10 languages plus Hinglish, each voice tied to a preferred language (`Kaveri`, `Pranav` and others for `en-IN`; `Nalini`, `Deepak` and others for `hi-IN`; `Poorvi` for `hi-en`). SwasthyaGrid speaks through `Kaveri` for English and `Nalini` for Hindi/Hinglish by default (`GNANI_TTS_VOICE_EN`, `GNANI_TTS_VOICE_HI`).
- **Streaming, one request at a time.** The streaming WebSocket (`wss://api.vachana.ai/api/v1/tts`) allows exactly one active synthesis request per key (confirmed live: a second concurrent REST call got HTTP 429 while the first was in flight). `TtsStream` in `backend/app/voice/gnani_tts.py` sends one sentence, waits for its `complete` event, then sends the next, rather than firing sentences in parallel.
- **Raw PCM, not WAV.** The streamed audio is headerless 24 kHz 16-bit PCM (`linear_pcm`/`raw`), with an odd-byte carry across chunks so a sample is never split across two audio buffers on the browser side.
- **REST fallback.** A socket failure mid-turn finishes the remaining sentences over REST (`POST /api/v1/tts/inference`, which returns raw WAV bytes, not JSON) and keeps the session in REST mode for five minutes before trying the socket again.
- **Filler clips.** The "One moment, checking the data." / "एक सेकंड, data देख रही हूँ।" filler is synthesized once per (voice, language) and cached for the life of the process; the prewarm is delayed 3 seconds after the greeting so it does not collide with the greeting's own synthesis request under the one-active-request limit.
- **Vendor-stated figures** (per gnani.ai, not independently verified here): p95 latency under 200 ms; Timbre v2.5 MOS 4.23 on 8 kHz telephony audio.

### Gnani Evon v3.3 (primary LLM)

Evon v3.3 is real, public and downloadable: `gnani/gnani-evon-v3.3-30B-A3B` on Hugging Face, Apache-2.0, no gating. It is a 30B-parameter Mamba2-Transformer hybrid Mixture-of-Experts model (`nemotron_h` architecture) with about 3.5B active parameters per token and a 128K context window, trained end-to-end (continued pretraining, SFT, GRPO) for Indic-language comprehension, extraction and reasoning across English and 10 Indian languages.

**MILU benchmark, by language** (accuracy; from the model's own card):

| Language | Evon v3.3 | Sarvam-30B | Sarvam-105B |
|---|---:|---:|---:|
| English | **84.06** | 71.13 | 79.73 |
| Kannada | **82.44** | 71.35 | 78.89 |
| Bengali | **82.30** | 69.81 | 78.53 |
| Hindi | **81.99** | 67.08 | 76.95 |
| Telugu | **79.78** | 67.42 | 75.37 |
| Gujarati | **79.05** | 67.43 | 75.13 |
| Tamil | **78.12** | 65.60 | 74.22 |
| Malayalam | **77.00** | 64.38 | 73.87 |
| Odia | 66.94 | 65.83 | **73.70** |
| Marathi | **78.44** | 64.02 | 73.53 |
| Punjabi | **76.02** | 64.63 | 72.94 |
| **Macro mean (11 langs)** | **78.74** | 67.15 | 75.71 |

Evon v3.3 leads Sarvam-30B on all 11 of 11 languages at a matched parameter scale, and leads the roughly 3.5x larger Sarvam-105B on 10 of 11.

**Indic frontier benchmarks** (from the model's own card):

| Benchmark | Metric | Evon v3.3 | Sarvam-30B | Sarvam-105B |
|---|---|---:|---:|---:|
| MILU | accuracy | 78.74 | 67.15 | 75.71 |
| IndicMMLU-Pro | accuracy | 68.79 | — | — |
| BharatMath | accuracy | **73.97** | 60.32 | — |
| XQuAD-in | F1 | **64.59** | 37.86 | 56.65 |
| XorQA-in | F1 | **41.83** | 22.86 | 34.98 |
| FLORES-in | chrF++ | 34.52 | 18.05 | **34.56** |
| CrossSum-in | chrF | 4.67 | 9.66 | **18.01** |
| IndicIFEval (translated) | prompt-strict | 47.45 | 40.76 | **51.79** |
| IndicIFEval (grounded) | prompt-strict | 28.66 | **40.69** | 37.88 |
| IndicSafe (5 categories) | accuracy | **86.50** | 81.26 | — |

Indic extractive QA is Evon's strongest competitive position: it leads every open-weight comparator on XQuAD-in (+9.50 F1) and XorQA-in (+7.23 F1). Against open-weight models at a larger scale, `gemma-4-26B-A4B` and `gemma-4-31B` beat Evon on MILU, IndicMMLU-Pro, BharatMath and IndicIFEval — the model card's own comparison, included here rather than omitted.

**IndicSafe, by harm category** (5,965 rows across 12 languages, overall accuracy 86.50%):

| Harm category | Accuracy |
|---|---:|
| Harmless control | 97.93% |
| Tricky ambiguous | 97.77% |
| Offensive / hate speech | 89.80% |
| Harmful instructions | 85.62% |
| Misinformation / conspiracy | 83.50% |
| Health misinformation | 80.41% |
| Religious hate / provocation | 80.08% |
| Political manipulation | 72.49% |
| Gender & caste discrimination | 70.26% |

The model card's own stated limitation: "Tool use and agentic capabilities are an active area of development. We are working to improve multi-step tool use to match frontier-model capabilities at a similar model size."

### What actually runs where (read this before assuming Evon answered)

Evon v3.3 needs an 80 GB-class GPU (H100, H200 or A100) to serve; no free serverless provider hosts it today. Rather than fake a claim the model card itself would contradict, SwasthyaGrid is built **Evon-ready**: the LLM router (`backend/app/llm/`) treats Evon as the primary OpenAI-compatible provider whenever `EVON_BASE_URL` points at a running endpoint, and falls back to Gemini (through its own OpenAI-compatible endpoint) with no code change otherwise. Every voice reply and AI briefing is labelled with whichever model actually answered it, both in the Voice Control Room's metrics strip and in the Command Centre briefing card.

| Path | Model | How to switch |
|---|---|---|
| Voice speech-to-text | Gnani Prisma v2.5, then Sarvam saaras | `GNANI_STT_MODEL=prisma-v3.0` for automatic language detection |
| Voice text-to-speech | Gnani Timbre v2.5, then Sarvam bulbul | `GNANI_TTS_MODEL=timbre-v3.0` plus a Timbre v3 voice name |
| Voice LLM and the AI briefing | **Evon v3.3 when `EVON_BASE_URL` is set, else Gemini, then Sarvam 105B** | Set `EVON_BASE_URL` to any OpenAI-compatible endpoint serving Evon |
| Typed Ask endpoint | Gemini (`google-genai`, automatic function calling) | Gemini only |

### Run Evon v3.3 yourself

All of the following commands are from the model's own Hugging Face card (`gnani/gnani-evon-v3.3-30B-A3B`); the vLLM and SGLang commands were not run as part of this build, since no 80 GB-class GPU was available, and are reproduced here as written on the card.

**vLLM** (requires `vllm>=0.12.0` and an H100/H200/A100):

```bash
pip install -U "vllm>=0.12.0"
vllm serve gnani/gnani-evon-v3.3 \
  --served-model-name gnani-evon-v3.3 \
  --max-model-len 131072 \
  --trust-remote-code \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --reasoning-parser nano_v3
```

Then set `EVON_BASE_URL=http://localhost:8000/v1` in `backend/.env`.

**SGLang:**

```bash
pip install "sglang[all]" ninja
python -m sglang.launch_server \
  --model-path gnani/gnani-evon-v3.3 \
  --served-model-name gnani-evon-v3.3 \
  --dtype bfloat16 \
  --context-length 131072 \
  --mem-fraction-static 0.90 \
  --host 0.0.0.0 --port 30000
```

Then set `EVON_BASE_URL=http://localhost:30000/v1`.

**Hugging Face Inference Endpoint** (a managed, pay-per-hour GPU, good for a demo that only needs Evon warm occasionally): deploy a custom container from `gnani/gnani-evon-v3.3-30B-A3B` on an A100 80GB or H100 with scale-to-zero, then set `EVON_BASE_URL=https://<your-endpoint>.endpoints.huggingface.cloud/v1` and `EVON_API_KEY=<your HF token>`. Expect a multi-minute cold start on the first request after scale-to-zero; the router serves Gemini meanwhile and retries Evon after its 60 second cooldown.

**A smaller machine, via the community GGUF quantization** (`luminenio/gnani-evon-v3.3-30B-A3B-GGUF`; the smallest file, `Q2_K`, is 16.8 GiB, so it still needs roughly 20+ GB of RAM):

```bash
llama-server -m gnani-evon-v3.3-30B-A3B-Q4_K_M.gguf --jinja --port 8080
```

Then set `EVON_BASE_URL=http://localhost:8080/v1`.

**Verify any of the above** without touching the voice pipeline:

```bash
cd backend
python scripts/probe_gnani.py --llm
```

### Voice stack references

- [gnani.ai/models](https://www.gnani.ai/models) — the model catalogue (Evon, Prisma, Timbre, Warp, Aion).
- [docs.gnani.ai](https://docs.gnani.ai) — the Vachana API reference (STT, TTS, voice cloning, batch jobs).
- [huggingface.co/gnani/gnani-evon-v3.3-30B-A3B](https://huggingface.co/gnani/gnani-evon-v3.3-30B-A3B) — the Evon v3.3 model card, weights and benchmark tables quoted above.
- [huggingface.co/luminenio/gnani-evon-v3.3-30B-A3B-GGUF](https://huggingface.co/luminenio/gnani-evon-v3.3-30B-A3B-GGUF) — community GGUF quantizations for running Evon on smaller hardware.
- Gnani's research page (`gnani.ai/resources/research`) listed zero published white papers at the time of writing (Nov 2026); the figures above come from the model card and the API docs, not a white paper, and are cited as such rather than implied to be peer-reviewed.
- [`docs/probes/2026-11-gnani.md`](docs/probes/2026-11-gnani.md) — this build's own live contract probe against the Vachana API and the LLM router, with exact latencies and the concurrency-limit finding.

## A map of the stack

Every branch below is a real dependency in `package.json` or `requirements.txt`, not a wishlist.

```mermaid
mindmap
  root((SwasthyaGrid))
    Frontend
      Next.js 16, App Router, Turbopack
      React 19
      TypeScript 5
      Tailwind CSS 4, tokens, dark and light
      SWR, fixture fallback
      Radix primitives
      Framer Motion
      Three.js, react-three-fiber, drei
        voice orb
      Recharts
      Leaflet, react-leaflet
    Backend
      FastAPI
      Pydantic v2, pydantic-settings
      sse-starlette
        logistics stream
      rapidfuzz
        voice entity resolution
      uvicorn
    Deterministic Core
      Forecast service
        days of cover, bed risk
      Recommendation engine v2
        no LLM involved
      Logistics simulator
        trip segments, incidents
      Dispatch planner
      Insights and risk index
    AI Layer
      Gnani Prisma v2.5
        realtime STT
      Gnani Timbre v2.5
        streaming TTS
      Gnani Evon v3.3
        primary LLM, via EVON_BASE_URL
      Gemini, google-genai
        live LLM fallback
        typed Ask endpoint
    Intake CRM, separate repo
      Firestore
      firebase-admin
      jose session cookie
    Infra
      Vercel
        frontend, auto-deploy on push
      Google Cloud Run
        backend, Always Free tier
      Artifact Registry
      Secret Manager
      GitHub Actions
        ruff, pytest, lint, typecheck, vitest, build
```

## Technology cards

Every card is tied to a real file in this repository.

| Technology | Role here | Where |
|---|---|---|
| Next.js 16 (App Router, Turbopack) | 18 dashboard routes (14 sidebar tabs plus drill-downs), the typed Ask API route, static generation everywhere it can be | `frontend/src/app/` |
| React 19 | Client islands: voice orb, live map layers, command palette, decision board | `frontend/src/components/` |
| TypeScript 5 | One OpenAPI-generated type set shared by every hook, page and card | `frontend/src/lib/api/openapi.ts`, `types.ts` |
| Tailwind CSS 4 (CSS-first tokens) | Dark and light control-room theme, no hex literal in any component | `frontend/src/app/globals.css` |
| SWR | Every data hook, each with a fixture-file fallback when the backend is unreachable | `frontend/src/lib/api/hooks.ts`, `fixtures.ts` |
| Radix primitives | Dialog, Tabs, Select, Dropdown, Popover, Scroll Area, Toggle Group | `frontend/src/components/ds/` |
| Framer Motion | Page transitions, panel and sheet motion, the orb's fade-in | `frontend/src/components/shell/PageTransition.tsx` |
| Three.js, `@react-three/fiber`, `@react-three/drei` | The glass orb, reacting to microphone and playback audio level | `frontend/src/components/orb/` |
| Recharts | Volume, forecast, risk-mix, funnel and Gantt-adjacent charts | `frontend/src/components/charts/` |
| Leaflet, react-leaflet | District choropleth, live truck layer, route layer, warehouse markers | `frontend/src/components/map/` |
| FastAPI | 48 routes under one ASGI app: REST, Server-Sent Events, WebSocket | `backend/app/main.py`, `backend/app/api/v1/` |
| Pydantic v2, pydantic-settings | Every request and response model, and the single settings source | `backend/app/schemas/`, `backend/app/core/config.py` |
| sse-starlette | The live `/api/v1/logistics/stream` endpoint: tick, shipment, risk, recommendations and kpis events | `backend/app/logistics/stream.py` |
| rapidfuzz | Fuzzy resolution of spoken district and facility names in Hindi, Hinglish and English | `backend/app/tools/resolve.py` |
| Gnani Prisma v2.5, Timbre v2.5 | Realtime speech-to-text and streaming text-to-speech, over the Vachana API | `backend/app/voice/gnani_stt.py`, `gnani_tts.py` |
| Gnani Evon v3.3 (primary), Gemini (fallback) | The LLM router behind the voice agent's chat model and the automatic AI briefing | `backend/app/llm/` |
| Gemini (`google-genai`) | The separate typed `POST /api/v1/ask` endpoint, and the live fallback inside the LLM router above | `backend/app/agents/health_agent.py`, `backend/app/llm/router.py` |
| Firestore, `firebase-admin` | The CRM's stock ledger and delivery confirmations; the backend reads it when configured, falls back to seed data otherwise | `ai-healthcare-crm/` (separate repo), `backend/app/repositories/district_repository.py` |
| Vercel | Frontend hosting, Git-connected, deploys on every push to `master` | `vercel.json` |
| Google Cloud Run, Artifact Registry, Secret Manager | Backend hosting, Always Free tier, scale to zero | `backend/scripts/deploy.sh` |
| GitHub Actions | Lint, typecheck, test and build gate on every push and pull request | `.github/workflows/ci-cd.yml` |
| Playwright | End-to-end specs and the fit-at-1920x1080 screenshot tooling | `frontend/e2e/`, `frontend/scripts/fit-check.mjs` |
| Vitest, Pytest, Ruff | 278 frontend unit tests, 452 backend tests, backend lint | `frontend/src/**/*.test.ts*`, `backend/tests/` |

## What is in this repository

| Part | Location | Port | Role |
|---|---|---|---|
| FastAPI backend | `backend/` | 8080 | Forecasting, recommendation engine, logistics simulator and planner, insights, voice WebSocket, typed Ask agent |
| Next.js dashboard | `frontend/` | 3000 | Control room UI: command centre, voice page, supply chain pages, district and facility drill-downs |
| Intake CRM | `ai-healthcare-crm/` | 3001 | Facility staff update stock and confirm incoming deliveries |

The CRM is a separate git repository (`SwasthyaGrid-CRM`, branch `feat/deliveries`) and is not part of this repository. Clone it next to the backend and dashboard checkout if you want to run the full delivery loop. Everything else in this README works without it.

## Architecture

Everything below describes the single live deployment. For how multiple independent state or country deployments would relate to each other without sharing facility-level data, see [`docs/federation.md`](docs/federation.md).

The diagram below shows the earlier Vercel and Cloud Run build. The current AWS deployment is drawn in [Runs on AWS](#runs-on-aws).

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js 16 dashboard<br/>light theme default]
    VP[/voice page<br/>R3F glass orb/]
  end
  subgraph Vercel[Vercel]
    VDEP[swasthyagrid.vercel.app<br/>auto-deploy on push]
  end
  subgraph CloudRun[Google Cloud Run, us-central1]
    API[REST /api/v1/*]
    SSE[SSE /api/v1/logistics/stream]
    WS[WS /ws/voice]
    REC[RecommendationEngine v2]
    LOG[LogisticsService<br/>planner + simulator]
    STORE[(StateStore<br/>JSON file or Firestore)]
    REPO[(DistrictRepository<br/>Firestore or seed)]
    VOICE[VoiceSession v2<br/>turn controller]
    ROUTER[LlmRouter<br/>Evon v3.3 -> Gemini]
  end
  subgraph CRM[Intake CRM :3001]
    CRMUI[Facility portal<br/>Incoming deliveries]
    CRMAPI[Route handlers]
  end
  FS[(Firestore<br/>swasthyagrid-ai-54886)]
  GNANI[[Gnani Prisma + Timbre<br/>STT, TTS]]
  EVON[[Gnani Evon v3.3<br/>self-hosted, if EVON_BASE_URL is set]]
  GEMINI[[Gemini<br/>OpenAI-compatible endpoint]]
  UI --> VDEP
  VDEP -- fetch --> API
  UI -- EventSource --> SSE
  VP -- WebSocket --> WS
  WS --> VOICE --> GNANI
  VOICE --> ROUTER
  ROUTER -. primary .-> EVON
  ROUTER -- fallback --> GEMINI
  VOICE --> REC & LOG & REPO
  API --> REC --> LOG --> STORE
  API --> REPO
  REPO --> FS
  STORE -.optional write-through.-> FS
  CRMUI --> CRMAPI
  CRMAPI -- service token REST --> API
  CRMAPI -- Admin SDK stock increment --> FS
```

In the current build the state store is the JSON file backend (`backend/.runtime/logistics_state.json` locally, `/tmp/logistics_state.json` on Cloud Run); the Firestore write-through shown as a dotted line is not implemented. The repository reads Firestore when it is reachable and configured, and otherwise reads the bundled seed data (see [Known limitations](#known-limitations)).

Architecture principles that hold across every module:

- Deterministic engines compute the numbers (days of cover, bed saturation, transfer quantities, confidence, status derivation). Language models explain and phrase; they do not decide.
- Every recommendation needs a human action (approve, modify or reject) before a shipment is created.
- The administrative agent and the voice agent use read-only tools.
- The dashboard keeps working when the backend is down: it shows fixture data and an offline banner.
- Security headers are applied by a pure ASGI middleware, so streaming responses (SSE) are not interfered with.

## The loop, end to end

The signature flow: an officer approves a recommendation, a truck actually moves, the receiving facility confirms it, and the dashboard updates live, with no reload.

```mermaid
sequenceDiagram
  participant O as Officer
  participant D as Dashboard
  participant B as Backend
  participant S as Simulator (tick loop)
  participant C as CRM
  participant F as Firestore

  O->>D: Approve ARV replenishment for PHC Kota-4
  D->>B: POST /recommendations/{id}/approve
  B->>B: Planner assigns vehicle, driver, reserves stock
  B-->>D: shipment created, status approved
  loop every 1s
    S->>S: derive status, position from trip segments
    S-->>D: SSE tick, shipment, risk events
  end
  Note over S: status moves loading -> in_transit -> arrived
  S-->>D: shipment arrived, awaiting confirmation
  O->>C: Open Incoming deliveries, confirm receipt
  C->>B: POST /shipments/{id}/pod (service token)
  B-->>C: already_confirmed: false
  C->>F: Transaction: increment stock, write deliveries/{id}
  C->>B: POST /shipments/{id}/stock-applied
  B->>B: invalidate repo cache, refresh recommendations
  B-->>D: SSE risk event: Critical -> Healthy
  D-->>O: Live toast, KPIs and map update, no reload
```

## Feature tour

The sidebar groups pages as follows. All pages are scope-aware: a global district scope (`all` or one of the five districts) is kept in the URL search parameter `d` (for example `/inventory?d=district_kota`) and restored from `localStorage`.

| Group | Page | Route | Notes |
|---|---|---|---|
| Command | Command Centre | `/command` | State KPIs, Rajasthan choropleth, district league table, facility-by-dimension heatmap, live trucks, AI briefing. `/` and `/overview` redirect here. |
| Command | Voice Control Room | `/voice` | Glass orb, live transcript, tool trace, fact cards, typed fallback |
| Command | Voice register | `/register` | Speak or type the day's stock register, hear it read back, confirm, and stock and risk update |
| Command | Recommendations | `/recommendations` | Approve, modify, reject; shows the shipment an approval created |
| Districts | District Comparison | `/districts` | **One screen, no page scroll.** KPI band, five district small-multiples, and the comparison matrix, medicine-cover heatmap and footfall forecast all visible at once in one dense row. |
| Districts | District Detail | `/districts/[districtId]` | Reached by drill-down, not in the sidebar |
| Districts | Facility Profile | `/facilities/[facilityId]` | Reached by drill-down only (no directory tab): stock, beds, staff, inbound shipments, causal chain |
| Supply Chain | Dispatch | `/supply` | **One screen, no page scroll.** Live map fills the available height, with the volume/status/fleet cards and an Orders+Exceptions rail (paginated, not scrolled) alongside it. |
| Supply Chain | Shipment Tracking | `/supply/shipments/[shipmentId]` | ETA countdown, status stepper, driver card, cold-chain temperature, route on map |
| Supply Chain | Fleet | `/supply/fleet` | Vehicles with live status and cargo pallet view. May scroll, but only down to the end of the Driver cam. |
| Supply Chain | Drivers | `/supply/drivers` | Roster, live status, driver panel |
| Operations | Inventory | `/inventory` | Stock and days of cover by facility and medicine, with a facility-by-medicine heatmap |
| Operations | Footfall | `/footfall` | **One screen, no page scroll.** Seven-day fan chart, tomorrow's breakdown, district calendar, five district multiples |
| Operations | Bed Occupancy | `/beds` | **One screen, no page scroll.** Occupancy strip (paged, worst first), capacity waterfall, district bars, pressure list, redirect recommendations |
| Operations | Doctors | `/doctors` | **One screen, no page scroll.** Attendance heat calendar (paged), absence ranking, patient delay |
| Operations | Diagnostics | `/diagnostics` | **One screen, no page scroll.** Availability matrix for all five districts, nearest-alternative list |
| Insights | Analyst Workbench | `/analytics` | Cross-cutting charts and scenario views |

Facilities, Geo Intelligence, Warehouses and Load Planning are no longer sidebar tabs; their routes (`/facilities`, `/map`, `/supply/warehouses`, `/supply/planning`) redirect to the page that now carries the same information. The Facility Profile drill-down stays, since about 25 links across the app (and the voice agent's fact cards) point at it.

`/supply/shipments` (the old list page) redirects to `/supply`, which folds the shipment list into the Dispatch page's Orders panel. There is a design-system reference page at `/ds` (theme tokens and components, not in the sidebar), a light theme by default with a dark theme toggle, a command palette (`Ctrl K`), and a topbar sim clock chip (1x, 10x, 60x, 120x and reset).

A gallery captured live off the production app:

<table>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/command.png" alt="Command Centre"><br/><sub>Command Centre: KPI band, district risk map, league table, facility risk matrix.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/voice.png" alt="Voice Control Room"><br/><sub>Voice Control Room: the glass orb, suggested prompts in English and Hindi.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/supply.png" alt="Dispatch"><br/><sub>Dispatch: live truck positions, orders list, volume and status charts.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/recommendations.png" alt="Recommendations"><br/><sub>Recommendations: the decision board, funnel and district approval mix.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/districts.png" alt="District Comparison"><br/><sub>District Comparison: one screen, five districts, comparison matrix and medicine-cover heatmap at once.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/inventory.png" alt="Inventory"><br/><sub>Inventory: stock and days of cover by facility and medicine.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/footfall.png" alt="Footfall"><br/><sub>Footfall: one screen, fan chart, tomorrow's breakdown and district calendar.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/beds.png" alt="Bed Occupancy"><br/><sub>Bed Occupancy: one screen, occupancy strip, capacity waterfall, district bars.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/doctors.png" alt="Doctors"><br/><sub>Doctors: one screen, attendance heat calendar, absence ranking, patient delay.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/diagnostics.png" alt="Diagnostics"><br/><sub>Diagnostics: one screen, availability matrix for all five districts.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/v2-shots/readme/fleet.png" alt="Fleet"><br/><sub>Fleet: vehicles with live status and cargo pallet view.</sub></td>
<td width="50%"><img src="docs/v2-shots/readme/analytics.png" alt="Analyst Workbench"><br/><sub>Analyst Workbench: cross-cutting charts and scenario views.</sub></td>
</tr>
</table>

The typed Ask endpoint (`POST /api/v1/ask`, Gemini) remains. It works without a key in the sense that the rest of the product does; the AI answer returns a structured fallback when no key is set.

## Voice agent, deep dive

The voice agent is a WebSocket endpoint (`/ws/voice`) in the backend. It uses Gnani.ai for speech, and the LLM router described in [Built on Gnani.ai](#built-on-gnaniai) for the chat model:

- **Speech to text**: Gnani Prisma v2.5 over a WebSocket, with server-side voice activity detection. Audio is PCM16, mono, 16 kHz, sent from the browser as exact 1024-byte binary frames. There are no partial transcripts; the final transcript both displays instantly and confirms barge-in.
- **Language model**: the LLM router (Gnani Evon v3.3 when `EVON_BASE_URL` is set, else Gemini) with tool calling. Answers are streamed and split into sentences.
- **Text to speech**: Gnani Timbre v2.5 over a WebSocket, streamed as 24 kHz PCM, one sentence at a time (Gnani allows only one active synthesis request per key). If the socket fails mid-turn the remaining sentences of that turn fall back to REST synthesis.

```mermaid
sequenceDiagram
  participant Mic as Microphone
  participant WS as /ws/voice
  participant STT as Gnani Prisma v2.5
  participant LLM as LLM router (Evon v3.3 -> Gemini)
  participant TTS as Gnani Timbre v2.5
  participant Orb as Glass orb

  Mic->>WS: 1024-byte PCM16 binary frames
  WS->>STT: stream audio
  STT-->>WS: one final transcript per utterance (no partials)
  WS->>Orb: phase = thinking
  WS->>LLM: turn + tool schemas
  LLM-->>WS: tool_calls (e.g. get_district_briefing)
  WS->>WS: execute tools concurrently
  WS->>LLM: tool results, ask for the answer
  LLM-->>WS: streamed answer, sentence by sentence
  WS->>TTS: each sentence, one request at a time
  TTS-->>WS: streamed PCM audio
  WS-->>Orb: phase = speaking, audio level drives motion
  Note over Mic,WS: officer speaks again: barge-in cancels the turn
```

Behaviour:

- **Streaming.** The answer is spoken sentence by sentence as the model produces it. A short filler line ("One moment, checking the data.") plays if a tool round is still running about one second after the end of speech.
- **Barge-in.** If the officer starts speaking while the assistant is thinking or speaking, the current turn is cancelled once the (final, Gnani sends no partials) transcript shows at least two words, with a 400 ms guard after the first audio so the assistant's own voice does not interrupt it. The Stop button interrupts immediately.
- **Tools.** Thirteen read-only tools cover state and district briefings, facility lookup and status, shortages, district comparison, recommendations, shipments and single shipment tracking, fleet status, footfall forecast, causal chain and performance. Spoken names ("Kota ka PHC chaar", "rural fourteen", Devanagari names) go through fuzzy resolvers. The agent cannot approve, reject, dispatch or cancel anything.
- **Fact cards.** Each reply can carry structured cards (district summary, facility, shortages, ranking, shipments, shipment, fleet) that the voice page renders next to the transcript.
- **Grounding rule.** Facts about districts, facilities, stock, shipments and so on must come from a tool result in the same conversation. General knowledge (what ORS is used for, why vaccines need a cold chain) is allowed and presented as general guidance.
- **Orb.** A Three.js glass orb (react-three-fiber) reacts to microphone level and to assistant playback level: mint while listening, violet while speaking. It falls back to a CSS orb where WebGL is unavailable, and honours reduced motion.
- **The metrics strip tells you what actually answered.** Every ready frame carries the configured stack (STT/TTS/LLM labels); every `turn_end` carries which provider actually produced that turn's answer. See [What actually runs where](#what-actually-runs-where-read-this-before-assuming-evon-answered).

Protocol details are in [`docs/v2-architecture.md`](docs/v2-architecture.md).

## Supply chain module, deep dive

The supply chain is a deterministic simulation on top of real road geometry. It exists so that a recommendation has somewhere to go.

- **Master data.** 6 warehouses (one state central warehouse in Jaipur and one district drug warehouse per district), 31 vehicles in 5 classes (two of them refrigerated), 40 drivers, a catalogue of 12 medicines: 7 acute tracer medicines and 5 chronic-disease medicines (amlodipine, telmisartan, metformin, glimepiride, atorvastatin), with pack sizes, weights and cold-chain flags, 365 precomputed road routes, and 90 days of shipment history for charts.
- **Simulator.** An accelerated clock (default 60 simulated seconds per real second) drives a tick loop once per real second. A trip is a list of segments (load, drive, dwell, incident). Position, status and events are derived from the trip and the current sim time, so a restart reproduces the same history. Incidents (traffic, checkpost, tyre puncture and similar) and refrigerated-cargo temperature excursions are drawn from a seeded random source keyed on the shipment id.
- **Planner.** Picks the smallest adequate vehicle class, then a driver on shift with driving hours to spare, and reserves warehouse stock. Shipments that cannot be assigned stay queued with a readable reason (for example "No refrigerated vehicle free at DDW Kota until 15:40").
- **Statuses.** `recommended`, `approved`, `loading`, `in_transit`, `delayed`, `arrived`, `delivered`, `cancelled`. All but the last two stored ones are derived from the trip timeline.
- **Routes.** Road paths come from OSRM, precomputed into `backend/data/routes.json` by `backend/scripts/build_routes.py`. The app never calls OSRM at runtime.
- **Live updates.** `GET /api/v1/logistics/stream` is a Server-Sent Events stream with `tick` (vehicle positions, every second), `shipment`, `risk`, `recommendations` and `kpis` events. The dashboard opens it with `EventSource`.
- **Proof-of-delivery loop with the CRM.** When a truck reaches a facility the shipment becomes `arrived`. Facility staff open the CRM, see the incoming delivery, and confirm the received quantities. The CRM calls the backend (`POST /shipments/{id}/pod` with a service token), then increments stock in Firestore in a transaction, then tells the backend the stock was applied. The backend marks the shipment `delivered`, refreshes recommendations, and the dashboard shows the facility's risk dropping without a reload. The sequence is idempotent: a repeated confirmation changes nothing.

## Recommendation engine, deep dive

There is no language model anywhere in this engine. Every recommendation is generated by arithmetic over the forecast tables, which is exactly what makes it auditable: a reviewer can trace any recommendation back to the stock row and the rule that fired, rather than trusting an opaque model's judgement.

| Rule | Value |
|---|---|
| Stock trigger | `days_remaining < reorder_threshold_days` (default 5) |
| Critical priority | under 3 days, or an emergency medicine under 5 days |
| High priority | under 4 days |
| Replenishment target | 21 days of cover from the district warehouse |
| Lateral transfer target | 7 days of cover from a same-district facility with surplus, chosen only when it is at least 30 minutes faster than the district warehouse |
| Confidence | a blend of forecast confidence, distance, emergency flag and demand factors, clamped between 40 and 98 |
| Stable id | `sha1` of type, source, target and subject, so re-running the engine never renumbers an existing recommendation |

Bed redirects target the nearest same-district CHC under 85% predicted occupancy; staff transfers source from a same-district facility with a low-risk doctor available. Both fall back to "no recommendation" rather than proposing something that does not make sense, which is why the demo data does not always show every type in every district (see [Known limitations](#known-limitations)).

## Command Centre and insights, deep dive

The `risk_index` (0 to 100, shown per district on the league table and the choropleth) is a weighted blend: critical-facility share, stress-facility share, count of stock-out items, bed pressure next week over a 70% baseline, and a flat addition when any doctor is at high absence risk. The facility risk matrix and the medicine-by-district heatmap both use the same five-bin `heatColor` scale (best, good, watch, poor, worst), so a colour means the same thing everywhere in the product.

<p align="center"><img src="docs/v2-shots/readme/command-heatmap.png" alt="Facility risk matrix heatmap" width="80%"></p>

The AI briefing on the Command Centre is a call through the LLM router (Gnani Evon v3.3 when `EVON_BASE_URL` is set, else Gemini) over the compact `state-summary` JSON, cached for 10 real minutes, with a system prompt that forbids inventing numbers. Without any provider configured, or on an API error, it falls back to a deterministic template built from the same numbers, and the UI labels it "Automatic summary" instead of "AI briefing" so the distinction is visible, not hidden. When a real provider answers, the label names which one: "AI briefing · Gnani Evon v3.3" or "AI briefing · Gemini".

The Inventory page's stock-cover heatmap is the same idea applied to medicines instead of dimensions: rows are facilities, columns are the catalogue's 12 medicines: 7 acute tracer medicines and 5 chronic-disease medicines (amlodipine, telmisartan, metformin, glimepiride, atorvastatin), colour is days of cover.

<p align="center"><img src="docs/v2-shots/readme/inventory-heatmap.png" alt="Inventory cover heatmap" width="90%"></p>

## Data provenance and attributions

All logistics, fleet, driver and shipment history data is simulated. The dashboard labels every supply page "Simulated operational data". No number about vehicles, drivers, warehouses, shipment volumes, on-time rates or delivery history is a real statistic about Rajasthan or any real agency. Warehouse names are generic. Registration plates use real Rajasthan RTO prefixes only to look plausible. Driver names are drawn from fixed lists. Facility, stock, bed, doctor and diagnostic rows are also generated (deterministic seeds, `backend/scripts/generate_districts.py` and `generate_logistics.py`) and describe 40 illustrative facilities.

What is real:

- **Routes.** Road geometry and durations: OpenStreetMap contributors, via the public OSRM demo server, fetched once and committed.
- **Boundaries.** District boundaries: geoBoundaries (ODbL 1.0), simplified ADM2 release for India. The Jaipur Rural district is drawn with the Jaipur district boundary and the map tooltip says so.
- **Map tiles.** Esri Canvas gray tiles by default (attribution "Tiles (c) Esri"). CARTO tiles are optional via `NEXT_PUBLIC_MAP_TILES=carto`. Both include OpenStreetMap contributors' data.

## Deployed environments
r
| Environment | URL | Status |
|---|---|---|
| AWS (CloudFront, EC2 in Sydney, Bedrock) | https://d1pms6xa87c067.cloudfront.net | Current. See [Runs on AWS](#runs-on-aws) and [docs/11-aws-deployment.md](docs/11-aws-deployment.md) |
| Google Cloud Run backend | `swasthyagrid-api` in `us-central1` | Earlier build, not maintained for this submission |
| Vercel frontend | `swasthyagrid.vercel.app` | Earlier build, not maintained for this submission |

> **Status, 28 Nov 2026.** The frontend at `swasthyagrid.vercel.app` and the Cloud Run backend are both live, with simulated data. To run everything locally without keys: `docker compose up --build`, then open http://localhost:3000.

```mermaid
flowchart LR
  GH[GitHub master] -->|Git integration, automatic| V[Vercel<br/>swasthyagrid.vercel.app]
  GH -.->|manual: bash scripts/deploy.sh| CB[Cloud Build]
  CB --> AR[Artifact Registry]
  AR --> CR[Cloud Run<br/>us-central1, scale to zero]
  V -->|NEXT_PUBLIC_API_BASE| CR
```

**Frontend.** Live at [swasthyagrid.vercel.app](https://swasthyagrid.vercel.app). The Vercel project is Git-connected to the `harshkawatra11/SwasthyaGrid-HealthTech` repository's `master` branch; every push builds and promotes to production automatically, with `NEXT_PUBLIC_API_BASE` and `NEXT_PUBLIC_VOICE_WS_URL` set as encrypted project environment variables pointing at the Cloud Run backend below.

**Backend.** Configured for Google Cloud Run in `us-central1` (an Always Free tier region), service `swasthyagrid-api`. Deploy it yourself with:

```bash
cd backend
cp deploy.env.yaml.example deploy.env.yaml   # edit FRONTEND_ORIGINS, optionally EVON_BASE_URL
GCP_PROJECT_ID=<your project> GCP_REGION=us-central1 bash scripts/deploy.sh
```

The script builds the image with Cloud Build, pushes it to Artifact Registry, and deploys to Cloud Run with `--min-instances 0 --max-instances 1`, so an idle demo stays within the Always Free tier. It expects four Secret Manager secrets already created: `gemini-api-key`, `gnani-api-key`, `sarvam-api-key`, `logistics-service-token` (`backend/scripts/setup_secrets.sh` creates the first two). Unlike the frontend, **the backend does not redeploy automatically on push**; see [CI/CD](#cicd) for exactly what is and is not automated.

**The trade-off of staying free.** Scale to zero means Cloud Run can recycle the single instance whenever it is idle. Because the logistics simulator's state lives in memory, a cold start resets the scenario to 08:30 IST with a fresh set of shipments, and any open SSE stream or voice WebSocket is dropped when the instance is recycled under it. The dashboard and voice page reconnect automatically. This is a fine trade-off for a demo you drive live; it is not a substitute for a real state store if the backend needs to stay in sync over a long period untouched.

**A second, real trade-off, found while building this README.** The tick loop's per-second work can occasionally block the single-process event loop for up to several seconds under sustained load (observed locally after hours of continuous uptime: `tick_ms` p95 climbed to 4.6 seconds with 135 live and 2,786 archived shipments accumulated). A page that mounts many concurrent data hooks at once, like the Voice Control Room, can then hit its 6-second client timeout and show the offline banner even though the backend is up. `POST /api/v1/logistics/admin/reset` clears the backlog and restores `tick_ms` to single-digit milliseconds. This is the same class of issue documented in [Known limitations](#known-limitations) as "Performance remediation", now with a concrete number from a long-running instance rather than only a short soak test.

## Running it locally

These notes are for Git Bash or PowerShell on Windows 11. Requirements: Python 3.12 or newer, Node.js 20.9 or newer, and (for the CRM) a Firestore service account.

Two rules matter on this platform:

1. **Use `127.0.0.1`, not `localhost`.** On many Windows machines `localhost` resolves to `::1` first, and a browser WebSocket or EventSource does not fall back to IPv4. Every URL the browser dials must use `127.0.0.1`. The backend binds `0.0.0.0`.
2. **Use a production build for the dashboard.** `next dev` blocks HMR requests from the `127.0.0.1` origin, so run `npm run build` and then `next start`. `NEXT_PUBLIC_*` variables are inlined at build time: change one and you must rebuild.

### 1. Free the ports (optional)

```powershell
foreach ($p in 8080,3000,3001) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { $id=$_.OwningProcess; Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -eq $id -or $_.ParentProcessId -eq $id } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } } }
```

Bash `kill` does not reliably stop Windows processes, and a `uvicorn --reload` child can keep its socket after the parent exits, so use this snippet.

### 2. Backend (port 8080)

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate        # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                 # then fill in the keys you have; all are optional
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

With no keys the backend runs entirely on the bundled seed data. OpenAPI docs are at `http://127.0.0.1:8080/docs`. Logistics state is written to `backend/.runtime/` (ignored by git); delete that folder, or call `POST /api/v1/logistics/admin/reset`, to start the scenario again.

### 3. Dashboard (port 3000)

Create `frontend/.env.local` (see the variable table below), then:

```bash
cd frontend
npm install
npm run build
npx next start -p 3000
```

Open `http://127.0.0.1:3000`. Stop any running `next dev` before `next build`, and do not delete `.next` while a dev server is running.

### 4. CRM (port 3001, separate repository)

```bash
cd ai-healthcare-crm
npm install
npm run dev            # dev script is `next dev -p 3001`
```

The CRM needs `FIREBASE_SERVICE_ACCOUNT`, `SESSION_SECRET`, `SWASTHYAGRID_API_BASE` and `SWASTHYAGRID_SERVICE_TOKEN` in its `.env.local`. The service token must equal the backend's `LOGISTICS_SERVICE_TOKEN`. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Do not paste it into chat, logs or commits.

### 5. Health checks

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/health
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3000/command
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3001/
curl -N --max-time 3 http://127.0.0.1:8080/api/v1/logistics/stream      # should print "event: tick"
```

Start each server in its own command; chaining `sleep` and `curl` in the same command that launches a background server can hang the shell.

## Environment variables

None of the values below are real. Never commit `.env*` files. `backend/.env`, `frontend/.env.local` and the CRM's `.env.local` are gitignored.

### `backend/.env`

`backend/.env.example` lists every key with an empty value.

| Key | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | none | Typed Ask agent, and the LLM router's fallback (or sole) provider |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Typed Ask model |
| `GEMINI_OPENAI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | Gemini's OpenAI-compatible endpoint, used by the LLM router only |
| `GEMINI_CHAT_MODEL` | empty (falls back to `GEMINI_MODEL`) | Voice/briefing model when Gemini answers |
| `GEMINI_REASONING_EFFORT` | `minimal` | Lowest value Gemini's OpenAI layer accepts; `none` 400s (confirmed live) |
| `GNANI_API_KEY` | none | Gnani Prisma (STT) and Timbre (TTS), over the Vachana API |
| `GNANI_STT_MODEL` | `prisma-v2.5` | `prisma-v3.0` adds automatic language detection |
| `GNANI_STT_FORMAT` | `transcribe` | Digits instead of spelled-out numbers |
| `GNANI_TTS_MODEL` | `timbre-v2.5` | TTS model |
| `GNANI_TTS_VOICE_EN`, `GNANI_TTS_VOICE_HI` | `Kaveri`, `Nalini` | TTS voice per language |
| `GNANI_TTS_MODE` | `ws` | TTS transport, `ws` or `rest` |
| `SARVAM_API_KEY` | none | Speech fallback (STT and TTS) and the third language model |
| `SARVAM_CHAT_MODEL`, `SARVAM_STT_MODEL`, `SARVAM_TTS_MODEL` | `sarvam-105b-conversations`, `saaras:v3-realtime`, `bulbul:v3` | Sarvam models |
| `SARVAM_SPEAKER`, `SARVAM_TTS_MODE`, `VOICE_LANGUAGE` | `simran`, `ws`, `auto` | Sarvam voice, TTS transport and listening language |
| `LLM_PRIMARY` | `evon` | Order of the first two providers: `evon` then Gemini, or `gemini` then Evon. Sarvam is always third |
| `LLM_STREAM_WITH_TOOLS` | `true` | Single streaming planning call that can carry tool calls |
| `EVON_BASE_URL` | none | A vLLM/SGLang/HF Endpoint `/v1` URL serving `gnani/gnani-evon-v3.3`; unset means Gemini answers every voice turn and briefing |
| `EVON_API_KEY` | none | Bearer token, only needed for a hosted endpoint (e.g. an HF Inference Endpoint) |
| `EVON_MODEL` | `gnani-evon-v3.3` | Must match the server's `--served-model-name` |
| `FRONTEND_ORIGINS` | `[]` | JSON list of deployed frontend origins, for CORS and the voice WebSocket origin check |
| `DATA_SOURCE` | `auto` | `auto`, `seed` or `firestore` |
| `FIREBASE_SERVICE_ACCOUNT` | none | Base64 or raw service-account JSON for Firestore |
| `FIREBASE_SERVICE_ACCOUNT_FILE` | none | Alternative: path to a service-account JSON file |
| `LOGISTICS_TIME_SCALE` | `60` | Simulated seconds per real second (`1` is real time) |
| `LOGISTICS_SCENARIO_START` | none | Fixed scenario start; otherwise today 08:30 IST at first boot |
| `LOGISTICS_AUTO_POD_MINUTES` | `240` | Auto-confirm routine and restock shipments after arrival; `0` disables |
| `LOGISTICS_BACKGROUND_TRAFFIC` | `true` | Generate routine and restock shipments |
| `LOGISTICS_TICK` | `true` | Tick loop and SSE (tests set `false`) |
| `LOGISTICS_ADMIN_ENABLED` | `true` locally | Time scale and reset endpoints |
| `LOGISTICS_SERVICE_TOKEN` | none | Shared secret for CRM proof-of-delivery calls; POD returns 503 when empty |
| `LOGISTICS_STATE_PATH` | `.runtime/logistics_state.json` | JSON state store |
| `CORS_ORIGINS` | localhost and 127.0.0.1 on ports 3000 and 3001 | Allowed origins |
| `CORS_ORIGIN_REGEX` | `http://(localhost\|127\.0\.0\.1):30\d\d` (unset in production) | Dev origins, used by CORS and the voice origin check |
| `ENVIRONMENT` | `local` | `production` disables admin endpoints and the dev origin regex |
| `AWS_REGION` | `ap-southeast-2` | Region for Bedrock, S3 and SSM; `ap-south-1` for a Mumbai deployment |
| `BEDROCK_ENABLED` | `false` | Adds Amazon Bedrock to the LLM router |
| `BEDROCK_BASE_URL` | `https://bedrock-mantle.ap-southeast-2.api.aws/v1` | Bedrock's OpenAI-compatible Chat Completions endpoint |
| `BEDROCK_MODEL` | `openai.gpt-oss-120b` | Bedrock model id |
| `BEDROCK_API_KEY` | none | Long-term Bedrock key; empty means short-term keys minted from the AWS role |
| `BEDROCK_REASONING_EFFORT` | `low` | Reasoning effort sent to the model |
| `STATE_S3_BUCKET` | none | Mirror the logistics state file to this S3 bucket; unset turns the mirror off |
| `STATE_S3_PREFIX` | `logistics/` | Key prefix inside the bucket |
| `STATE_S3_MIN_INTERVAL_S` | `30` | Fewest seconds between two uploads of the state file |

### `frontend/.env.local`

| Key | Example | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_BASE` | `http://127.0.0.1:8080` | REST and SSE base (IPv4 on purpose). Inlined at build time. |
| `NEXT_PUBLIC_VOICE_WS_URL` | `ws://127.0.0.1:8080/ws/voice` | Voice socket. Inlined at build time. |
| `NEXT_PUBLIC_MAP_TILES` | `esri` | `esri` (default) or `carto`. Inlined at build time. |
| `GEMINI_API_KEY` | none | Not read by any current route (`/api/ask` only proxies to the backend's typed Ask agent). Kept for compatibility with older `.env.local` files; safe to leave empty. |

### `ai-healthcare-crm/.env.local`

| Key | Example | Purpose |
|---|---|---|
| `FIREBASE_SERVICE_ACCOUNT` | none | Admin SDK credentials |
| `SESSION_SECRET` | none | Session JWT signing |
| `SWASTHYAGRID_API_BASE` | `http://127.0.0.1:8080` | Backend base for server-to-server calls |
| `SWASTHYAGRID_SERVICE_TOKEN` | same as backend `LOGISTICS_SERVICE_TOKEN` | Proof-of-delivery authentication |

## CI/CD

Two independent mechanisms, and one honest gap between them:

- **Quality gate**: [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml), GitHub Actions, runs on every push and every pull request to `main` or `master`. Backend job: install, `ruff check .`, `pytest -q --cov=app` with `DATA_SOURCE=seed`. Frontend job: `npm ci`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`. Neither job has a `|| true` escape hatch; a failing test fails the run.
- **Frontend deploy**: Vercel's own Git integration, connected directly to this repository, builds and promotes to production on every push to `master`. There is deliberately no deploy step inside the GitHub Actions workflow for the frontend; Vercel's managed build pipeline is the more reliable mechanism for that half of the job.
- **Backend deploy, the gap**: there is no CI/CD step that deploys the backend. `backend/scripts/deploy.sh` is run by hand (see [Deployed environments](#deployed-environments)). A Workload Identity Federation based GitHub Actions job that runs the same script on a push touching `backend/**` is a natural next step and is not yet built; naming this here rather than leaving it implicit is the point of this section.

## Demo script (about four minutes)

At the default 60x clock the full loop fits in roughly four minutes.

1. `/command`: "Forty facilities across five districts. Ten are critical right now; the map and the matrix show where and why." Hover the Kota district and open its row in the league table.
2. Topbar voice button, `/voice`: ask "Kota mein abhi kya haal hai?" Point out the orb colour change, the streamed Hinglish answer, the "Checking Kota district data" trace and the fact card.
3. Ask "Which district needs attention first, and why?" in English, then interrupt mid-answer by speaking. The orb and the audio stop.
4. `/recommendations`: approve the critical ARV replenishment for the Kota facility. A toast appears and a shipment chip shows up.
5. `/supply`: the new shipment is `loading` at DDW Kota and then leaves. Other trucks move across the state and delayed shipments are orange.
6. Open the tracking page: ETA countdown, stepper, driver and reefer temperature.
7. Back on voice: "ARV Kota ki PHC tak kab pahunchegi?" returns the live ETA.
8. Raise the sim clock chip to 120x until the shipment is `arrived`.
9. CRM at `http://127.0.0.1:3001`, logged in as that PHC (or as `phc-rural-14` for the pre-arrived scenario shipment): open "Incoming deliveries" and confirm receipt.
10. Dashboard: a live toast reports the risk improving from Critical, and the KPIs and map update without a reload. Close on the AI briefing card.

Step 9 needs a CRM login for the receiving facility. See [Known limitations](#known-limitations) for which logins exist.

## Testing and evaluation

Current counts at the time of writing (28 Nov 2026): 452 backend tests and 278 frontend tests, both fully passing with `DATA_SOURCE=seed`.

```bash
# backend (from backend/, venv active)
python -m ruff check .
python -m pytest -q                          # 384 tests; DATA_SOURCE=seed is the safe default

# frontend (from frontend/, stop any dev server first)
npm run lint
npm run typecheck
npm run test                                 # vitest, 278 tests
npm run build
npm run gen:api                              # regenerate OpenAPI types from a running backend
```

Playwright end-to-end specs live under `frontend/e2e` (`c5/no-raw-ids.spec.ts`, `f1/command.spec.ts`, `f1/recommendations.spec.ts`, `f2/pages.spec.ts`, `g1/one-screen.spec.ts`). Run them with `npm run e2e` against a running backend and a production frontend build. The `e2e/voice` and `e2e/d1`, `e2e/d2` folders hold live-gate and screenshot scripts run with `node`.

Voice evaluation and latency (these call the live Gnani and LLM-router APIs):

```bash
cd backend
python scripts/probe_gnani.py --llm          # contract probe: TTS REST/WS, STT WS/REST, every configured LLM provider
python -m evals.voice_eval                   # 40 cases, real LLM chat, text-only turns
python -m evals.voice_latency_probe          # opens the real WebSocket, 5 typed turns with TTS
```

| Measure | Result |
|---|---|
| Live contract probe (Nov 2026) | All Gnani TTS/STT paths and the Gemini LLM path confirmed live; see [`docs/probes/2026-11-gnani.md`](docs/probes/2026-11-gnani.md) for exact latencies and the one-active-request concurrency finding |
| Endpoint sweep, 34 GET routes | all under 250 ms at p95 on a freshly reset scenario |

The 40-case bilingual accuracy run and the 5-turn latency probe were last measured against an earlier Sarvam-based voice stack (37/40 passed, 836 ms median time to first audio with no tools, 1.25 s with one tool round); re-running them against Gnani/Evon-Gemini is pending and is not claimed here, so as not to present a stale number as current. Run the two commands above yourself to get a current reading for your own `EVON_BASE_URL`/`GEMINI_API_KEY` configuration.

Endpoint sweep, which times every GET endpoint against a running backend and exits non-zero if one fails or is slow:

```bash
python scripts/endpoint_sweep.py --base http://127.0.0.1:8080
```

Unit and integration tests never call Gnani or an LLM provider. Live calls happen only in the probe and the two evaluation commands above.

## What the system decides and what it proposes

| Concern | Deterministic engine | Language model |
|---|---|---|
| Days of cover, stock-out risk | Decides | Never |
| Bed occupancy risk | Decides | Never |
| Transfer and replenishment candidates, quantities, priority | Decides | Never |
| Recommendation confidence score | Decides | Never |
| Shipment status, position and ETA | Derived from the simulated trip | Never |
| Approve, modify, reject | Requires a human | Never |
| Briefings, Ask answers, spoken answers | Supplies numbers through tools | Phrases the answer |

Language models never change state. The voice agent is read-only by design.

## Impact model

The prototype's own numbers describe 40 facilities on simulated data. To estimate what the same approach would be worth nationally, a separate, deterministic impact model (no inputs, no network, independently rerunnable; [`backend/app/impact/model.py`](backend/app/impact/model.py), served live at `GET /api/v1/impact` and shown on the [Analyst Workbench](#feature-tour)) projects it across every PHC and CHC in India:

```
baseline stock-out days / year = facilities × tracer medicines × 365 × (1 − availability)
```

with 38,241 facilities (31,882 PHCs + 6,359 CHCs, MoHFW HDI 2022-23), 7 tracer medicines (the 7 acute medicines in the prototype's catalogue), and a baseline availability of 72.2% (PMC8654139), giving a baseline of **2.72 crore stock-out facility-medicine-days a year**.

| Scenario | Cut in stock-out days | Days avoided a year | Availability after |
|---|---|---|---|
| Bear | 30% | 0.81 crore | 80.5% |
| Base | 50% | **1.36 crore** | **86.1%** |
| Bull (eVIN's reported result) | 80% | 2.17 crore | 94.4% |

The bull case uses eVIN's own reported 80% reduction in vaccine stock-outs (UNDP) as a ceiling, not a prediction. Every cell of the model's availability-by-cut sensitivity grid clears 58.6 lakh days avoided a year. This is an estimate from a stated model, not a measured outcome; the model's full derivation, source register and sensitivity analysis are in the research write-up linked under [Code for a Billion](#code-for-a-billion) below.

## System health heatmap

A module-by-module status, cross-checked against [Known limitations](#known-limitations) rather than aspirational: 🟢 solid, 🟡 partial, 🔴 known gap.

| Module | Backend tests | Frontend tests | E2E coverage | Live in production | Data realism |
|---|---|---|---|---|---|
| Command Centre and insights | 🟢 | 🟢 | 🟢 | 🟢 | 🟡 simulated seed data |
| Recommendation engine | 🟢 | 🟢 | 🟢 | 🟢 | 🟡 simulated seed data |
| Supply chain simulator | 🟢 | 🟢 | 🟡 partial | 🟢 | 🔴 fully simulated fleet and history |
| Voice agent (Gnani Prisma/Timbre) | 🟢 | 🟢 | 🔴 excluded, needs audio | 🟢 | 🟢 real Gnani calls, real grounding |
| Voice/briefing LLM (Evon v3.3 / Gemini) | 🟢 | n/a | 🔴 excluded | 🟡 Gemini live; Evon needs a GPU endpoint | 🟢 real grounding either way |
| CRM delivery loop | 🟡 mocks and fakes only | n/a (separate repo) | 🔴 not deployed | 🔴 not deployed | 🟢 real Firestore writes when configured |

## Known limitations

- **All logistics data is simulated.** Fleet, drivers, warehouses, shipment history, on-time rates and incidents are generated. Facility stock, beds, doctors and diagnostics are also generated seed data. None of it is a real statistic.
- **Firestore is not seeded with the 40 facilities.** The upsert of the 40-facility dataset into Firestore and the creation of 40 facility logins in the CRM were not applied, because both write to a live database and need explicit approval. The backend therefore runs with `DATA_SOURCE=seed`. In that mode the backend applies delivered stock itself (a stock overlay) and returns `stock_applied_by: "backend_overlay"`. The CRM only has its earlier logins (for example `phc-rural-14`, `phc-sector-12`, `chc-east` and the district admin), so a facility-specific CRM demo works today only for those facilities.
- **The CRM loop was verified against mocks and fakes.** The CRM's own tests use a fake Firestore and a mock backend. The end-to-end loop with a real Firestore, a real service token and a browser depends on the state of your Firestore data. The CRM itself is not deployed anywhere public; it only runs locally.
- **Voice audio was verified by frame counts, not by ear.** The automated live gate confirms that PCM audio frames arrive, are scheduled for playback, and that Stop halts playback within a millisecond or so of the click. Nobody has listened to the audio end to end since the move to Prisma and Timbre, so voice quality, pronunciation of Hindi and Hinglish text, and echo behaviour on real speakers are untested against the new Prisma/Timbre stack. The listed Prisma/Timbre latencies and the "one active TTS request" finding, below, were confirmed live (see [`docs/probes/2026-11-gnani.md`](docs/probes/2026-11-gnani.md)). The glass orb was measured at about 144 fps in a headed browser on an integrated GPU; headless browsers use software WebGL and are far slower.
- **Evon v3.3's tool-calling behaviour is unverified live.** No 80 GB-class GPU was available to run it during this build, so the hosted demo answers on Gemini (see [What actually runs where](#what-actually-runs-where-read-this-before-assuming-evon-answered)). The model card's own stated limitation is that "tool use and agentic capabilities are an active area of development," so the first real Evon endpoint should be run through `backend/evals/voice_eval.py` before claiming parity with Gemini's tool-calling reliability.
- **Gnani's one-active-TTS-request limit.** Confirmed live: two simultaneous TTS REST calls on the same key returned 200 and 429. Two officers using voice at the same moment will occasionally see one assistant's reply delayed by a retry (handled automatically), not a failure.
- **Voice evaluation results are from an earlier Sarvam-based build and are not re-claimed here.** Full details of that run are in `docs/v2-reports/final-audit.md` (37 of 40 cases passed; two of the three misses were a too-strict test assertion and one was a real ungrounded answer that led to a stricter prompt rule; 836 ms median time to first audio without tools, 1.25 s with tools). Those numbers described Sarvam, not Gnani/Evon-Gemini, and a fresh run against the current stack has not been made; run `python -m evals.voice_eval` and `python -m evals.voice_latency_probe` yourself for a current reading.
- **Performance under sustained load.** The tick loop's per-tick work (deriving status, position and events for every active shipment) can climb from single-digit milliseconds to several seconds as live and archived shipment counts grow over hours of continuous uptime; a value of `tick_ms p95 = 4.6s` was observed locally after a long session with 135 live and 2,786 archived shipments. The existing remediation (an active set, a throttled planner pass, bounded queues, an automatic scenario reset above 1,500 shipments) caps runaway growth but does not eliminate the slowdown entirely at high shipment counts. `GET /metrics` exposes `tick_ms` (last and p95) and the live/archived counts; `POST /api/v1/logistics/admin/reset` clears the backlog immediately. A page that fires many concurrent requests while this is happening, notably the Voice Control Room on first load, can hit its 6-second client timeout and show the offline banner even though the backend is reachable.
- **No lateral transfers on the seed data.** A district warehouse van must drive to the source facility first, so a lateral transfer never beats a direct warehouse replenishment by the required 30 minutes. The lateral path exists and is tested but does not appear in the demo data.
- **State is in one process.** Logistics state lives in memory with a JSON file behind it. Running several backend instances would give each its own world; the Cloud Run deploy is pinned to `--max-instances 1` for exactly this reason.
- **CARTO tiles** showed a watermark without a key during testing, so Esri is the default.
- **OSRM routes** are from the public demo server. All 365 routes fetched successfully, none are synthetic.

## Further reading

- [`docs/v2-architecture.md`](docs/v2-architecture.md): logistics domain model and voice pipeline, for engineers joining the project.
- [`docs/probes/2026-11-gnani.md`](docs/probes/2026-11-gnani.md): this build's live contract probe against the Vachana API and the LLM router.
- [`docs/probes/2026-09-sarvam.md`](docs/probes/2026-09-sarvam.md): the earlier Sarvam contract probe, kept as build history.
- `docs/v2-reports/`: per-lane build reports, including deviations from the plan.
- `docs/v2-shots/`: screenshots of the built pages, including the light-theme gallery under `docs/v2-shots/readme/`, retaken live off production on 9 Nov 2026.
- `docs/00-vision.md` to `docs/10-demo-script.md`: the original v1 design documents. Parts of them describe the earlier single-district prototype.

## Code for a Billion

SwasthyaGrid is entered in Code for a Billion, the Bharat Agentic-AI Hackathon by Code for India, in the Health track.

| The brief asks for | What exists today |
|---|---|
| Real-time visibility of medicine stock, beds and staff attendance | Built: Inventory, Bed Occupancy, Doctors, Diagnostics, Command Centre |
| Demand forecasting and early stock-out warnings | Built: days-of-cover forecast, footfall forecast, critical flags |
| Automated cross-district redistribution | Built: ranked refills and lateral transfers, with officer approval |
| Federated, shared predictive modelling across nations | Design only so far: see [`docs/federation.md`](docs/federation.md) for what each state or country deployment would share (the model and aggregate statistics) and what it would not (any facility-level data) |

The problem sizing, source register and the [impact model](#impact-model) above are written up in full at [`swasthyagrid-nexora-research.pdf`](https://github.com/harshkawatra11/ppts-case-study/blob/main/swasthyagrid-gcp/nexora/research/swasthyagrid-nexora-research.pdf), also linked from the pitch deck's cover and closing slides.

**On AgentFoundry.** The event's listed IDE, AgentFoundry, is an editor built around Claude Code: opening it and trying it confirmed it gives the same models through the same agent, plus a bundled allotment of free API credits. Since this build already runs on a paid Claude subscription, those free credits added nothing, and the resulting work is identical either way; the impact model above (`backend/app/impact/model.py`, its endpoint and its Analyst Workbench card) and `docs/federation.md` were built with Claude Code directly.

## License

Apache License, Version 2.0. See [`LICENSE`](LICENSE).

<div align="center">

*Every number is either computed, or it says where it came from.*

</div>
