# SpeachLab — personal MVP

A playful web app for practicing spontaneous speaking, explanation, and knowledge recall.

## What works in this MVP
- Free Mode, Knowledge Mode, Random Mode
- Browser microphone recording + replay
- Real waveform analysis in-browser: duration, silence ratio, long pauses, energy variation
- OpenAI `gpt-transcribe` transcription
- Deterministic WPM and filler counting
- AI evaluation of structure, clarity, conciseness, coherence and reasoning
- Adaptive technical/factual correctness + completeness analysis
- Targeted next-attempt coaching and retry loop

## Run backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```
Create `.env` from `.env.example`, then either export variables or use your preferred env loader.

Windows PowerShell example:
```powershell
$env:OPENAI_API_KEY="YOUR_KEY"
$env:OPENAI_ANALYSIS_MODEL="gpt-5.4-mini"
uvicorn main:app --reload --port 8000
```

## Run frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 and allow microphone permission.

## Notes
- Keep the OpenAI API key only in the backend. Never put it in React/Vite env variables exposed to the browser.
- Current audio analysis uses real waveform measurements plus transcript-derived metrics. Vocal style/prosody can be upgraded later with a specialist model if needed.
- For now, technical correctness is model-evaluated. The next reliability upgrade is evidence retrieval for factual claims.
