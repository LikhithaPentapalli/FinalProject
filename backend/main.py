import json
import os
import re
import tempfile
import time
from typing import Any, Dict

import assemblyai as aai

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware

from google import genai
from google.genai import types, errors


# ============================================================
# APP
# ============================================================

app = FastAPI(title="YapLab MVP")


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# API CONFIGURATION
# ============================================================

ASSEMBLYAI_API_KEY = os.getenv("ASSEMBLYAI_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


if ASSEMBLYAI_API_KEY:
    aai.settings.api_key = ASSEMBLYAI_API_KEY


gemini_client = (
    genai.Client(api_key=GEMINI_API_KEY)
    if GEMINI_API_KEY
    else None
)


# ============================================================
# FILLER WORDS
# ============================================================

FILLERS = [
    "um",
    "uh",
    "erm",
    "hmm",
    "like",
    "actually",
    "basically",
    "literally",
    "you know",
    "i mean",
    "sort of",
    "kind of",
]


def count_fillers(text: str) -> Dict[str, int]:

    text = text.lower()

    counts = {}

    for filler in FILLERS:

        pattern = r"\b" + re.escape(filler) + r"\b"

        count = len(
            re.findall(
                pattern,
                text,
            )
        )

        if count:
            counts[filler] = count

    return counts


# ============================================================
# GEMINI OUTPUT SCHEMA
# ============================================================

def analysis_schema() -> Dict[str, Any]:

    score = {
        "type": "integer",
        "minimum": 0,
        "maximum": 100,
    }

    feedback = {
        "type": "object",
        "properties": {
            "score": score,
            "feedback": {
                "type": "string"
            },
        },
        "required": [
            "score",
            "feedback",
        ],
    }

    return {

        "type": "object",

        "properties": {

            "topic_type": {

                "type": "string",

                "enum": [
                    "technical_factual",
                    "general_factual",
                    "opinion",
                    "argumentative",
                    "storytelling",
                    "explanatory",
                    "mixed",
                    "personal",
                    "creative",
                ],
            },


            "expression": {

                "type": "object",

                "properties": {

                    "structure": feedback,

                    "clarity": feedback,

                    "conciseness": feedback,

                    "coherence": feedback,

                    "reasoning": feedback,
                },

                "required": [
                    "structure",
                    "clarity",
                    "conciseness",
                    "coherence",
                    "reasoning",
                ],
            },


            "knowledge": {

                "type": "object",

                "properties": {

                    "enabled": {
                        "type": "boolean"
                    },

                    "correctness_score": score,

                    "completeness_score": score,

                    "misconceptions": {

                        "type": "array",

                        "items": {
                            "type": "string"
                        },
                    },

                    "missing_concepts": {

                        "type": "array",

                        "items": {
                            "type": "string"
                        },
                    },

                    "correct_points": {

                        "type": "array",

                        "items": {
                            "type": "string"
                        },
                    },

                    "feedback": {
                        "type": "string"
                    },
                },

                "required": [
                    "enabled",
                    "correctness_score",
                    "completeness_score",
                    "misconceptions",
                    "missing_concepts",
                    "correct_points",
                    "feedback",
                ],
            },


            "coaching": {

                "type": "object",

                "properties": {

                    "primary_speaking_issue": {
                        "type": "string"
                    },

                    "primary_content_issue": {
                        "type": "string"
                    },

                    "primary_knowledge_issue": {
                        "type": "string"
                    },

                    "next_attempt_instruction": {
                        "type": "string"
                    },

                    "retry_goals": {

                        "type": "array",

                        "items": {
                            "type": "string"
                        },

                        "minItems": 2,
                        "maxItems": 4,
                    },
                },

                "required": [
                    "primary_speaking_issue",
                    "primary_content_issue",
                    "primary_knowledge_issue",
                    "next_attempt_instruction",
                    "retry_goals",
                ],
            },


            "summary": {
                "type": "string"
            },
        },


        "required": [
            "topic_type",
            "expression",
            "knowledge",
            "coaching",
            "summary",
        ],
    }


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():

    return {
        "message": "YapLab backend is running."
    }


# ============================================================
# HEALTH
# ============================================================

@app.get("/health")
def health():

    return {

        "ok": True,

        "assemblyai_configured":
            bool(ASSEMBLYAI_API_KEY),

        "gemini_configured":
            bool(GEMINI_API_KEY),
    }


# ============================================================
# GEMINI ANALYSIS WITH FALLBACKS
# ============================================================

def analyze_with_gemini(prompt: str):

    if not gemini_client:

        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured."
        )


    # Try the preferred model first.
    #
    # If Google temporarily returns 503/high demand,
    # automatically try the next model.

    models_to_try = [

        os.getenv(
            "GEMINI_ANALYSIS_MODEL",
            "gemini-3.6-flash"
        ),

        "gemini-3.5-flash",

        "gemini-3.5-flash-lite",
    ]


    # Remove duplicate names in case
    # GEMINI_ANALYSIS_MODEL equals a fallback.

    models_to_try = list(
        dict.fromkeys(models_to_try)
    )


    last_error = None


    for index, model_name in enumerate(
        models_to_try
    ):

        try:

            print(
                f"Trying Gemini model: {model_name}"
            )


            response = (
                gemini_client.models.generate_content(

                    model=model_name,

                    contents=prompt,

                    config=types.GenerateContentConfig(

                        response_mime_type=
                            "application/json",

                        response_schema=
                            analysis_schema(),
                    ),
                )
            )


            if response and response.text:

                print(
                    f"Gemini analysis successful "
                    f"using {model_name}"
                )

                return response


        except errors.ServerError as exc:

            last_error = exc

            print(
                f"{model_name} temporarily "
                f"unavailable: {exc}"
            )


            # Small pause before trying
            # the fallback model.

            if index < len(models_to_try) - 1:
                time.sleep(1)


        except errors.APIError as exc:

            last_error = exc

            print(
                f"Gemini API error on "
                f"{model_name}: {exc}"
            )

            # Errors such as invalid key / permission
            # generally won't be fixed by trying
            # another model.

            status_code = getattr(
                exc,
                "code",
                None
            )

            if status_code in [
                400,
                401,
                403,
            ]:

                raise HTTPException(
                    status_code=502,
                    detail=(
                        "Gemini API rejected the "
                        f"request: {exc}"
                    ),
                )


    raise HTTPException(

        status_code=503,

        detail=(
            "Gemini analysis is temporarily "
            "unavailable. "
            f"Last error: {last_error}"
        ),
    )


# ============================================================
# ANALYZE ENDPOINT
# ============================================================

@app.post("/analyze")
async def analyze(

    audio: UploadFile = File(...),

    topic: str = Form(...),

    mode: str = Form(...),

    audio_metrics: str = Form(...),
):


    # --------------------------------------------------------
    # API VALIDATION
    # --------------------------------------------------------

    if not ASSEMBLYAI_API_KEY:

        raise HTTPException(

            status_code=500,

            detail=(
                "ASSEMBLYAI_API_KEY "
                "is not configured."
            ),
        )


    if not gemini_client:

        raise HTTPException(

            status_code=500,

            detail=(
                "GEMINI_API_KEY "
                "is not configured."
            ),
        )


    # --------------------------------------------------------
    # PARSE REAL AUDIO METRICS FROM FRONTEND
    # --------------------------------------------------------

    try:

        metrics = json.loads(
            audio_metrics
        )


    except json.JSONDecodeError:

        raise HTTPException(

            status_code=400,

            detail=(
                "Invalid audio metrics JSON."
            ),
        )


    # --------------------------------------------------------
    # SAVE RECORDING TEMPORARILY
    # --------------------------------------------------------

    suffix = os.path.splitext(
        audio.filename or "recording.webm"
    )[1]


    if not suffix:
        suffix = ".webm"


    with tempfile.NamedTemporaryFile(
        delete=False,
        suffix=suffix,
    ) as tmp:

        audio_bytes = await audio.read()

        tmp.write(audio_bytes)

        temp_path = tmp.name


    try:

        # ====================================================
        # 1. ASSEMBLYAI TRANSCRIPTION
        # ====================================================

        config = aai.TranscriptionConfig(

            punctuate=True,

            format_text=True,
        )


        transcriber = aai.Transcriber()


        transcript_obj = (
            transcriber.transcribe(

                temp_path,

                config=config,
            )
        )


        if (
            transcript_obj.status
            == aai.TranscriptStatus.error
        ):

            raise HTTPException(

                status_code=502,

                detail=(
                    "AssemblyAI transcription "
                    f"failed: "
                    f"{transcript_obj.error}"
                ),
            )


        transcript = (
            transcript_obj.text or ""
        )


        if not transcript.strip():

            raise HTTPException(

                status_code=422,

                detail=(
                    "No speech could be detected "
                    "in the recording."
                ),
            )


        print(
            "AssemblyAI transcript:",
            transcript,
        )


        # ====================================================
        # 2. WORD TIMESTAMPS
        # ====================================================

        word_timestamps = []


        if transcript_obj.words:

            for word in transcript_obj.words:

                word_timestamps.append({

                    "text":
                        word.text,

                    # AssemblyAI timestamps
                    # are milliseconds.

                    "start":
                        round(
                            word.start / 1000,
                            2
                        ),

                    "end":
                        round(
                            word.end / 1000,
                            2
                        ),

                    "confidence":
                        round(
                            float(
                                word.confidence or 0
                            ),
                            3,
                        ),
                })


        # ====================================================
        # 3. WORD COUNT
        # ====================================================

        words = re.findall(

            r"\b[\w'-]+\b",

            transcript,
        )


        # ====================================================
        # 4. DURATION
        # ====================================================

        try:

            duration_seconds = float(

                metrics.get(
                    "duration_seconds",
                    0
                )
            )


        except (
            TypeError,
            ValueError,
        ):

            duration_seconds = 0


        duration_min = max(

            duration_seconds / 60,

            0.01,
        )


        # ====================================================
        # 5. FILLER ANALYSIS
        # ====================================================

        filler_counts = (
            count_fillers(
                transcript
            )
        )


        filler_total = sum(
            filler_counts.values()
        )


        # ====================================================
        # 6. DETERMINISTIC SPEECH METRICS
        # ====================================================

        deterministic = {

            "word_count":
                len(words),

            "wpm":
                round(
                    len(words)
                    / duration_min
                ),

            "fillers":
                filler_counts,

            "filler_total":
                filler_total,

            "fillers_per_minute":
                round(
                    filler_total
                    / duration_min,
                    1,
                ),

            "word_timestamps":
                word_timestamps,

            **metrics,
        }


        # ====================================================
        # 7. GEMINI ANALYSIS PROMPT
        # ====================================================

        prompt = f"""
You are the analysis engine for YapLab,
a personal spontaneous-speaking practice application.

The user's goal is to improve:

1. communication
2. explanation
3. spontaneous thinking
4. knowledge

This is NOT an interview coaching application.

MODE:
{mode}

TOPIC OR QUESTION:
{topic}

TRANSCRIPT:
{transcript}

OBJECTIVE SPEECH/AUDIO METRICS:
{json.dumps(
    deterministic,
    ensure_ascii=False
)}

IMPORTANT:

The objective metrics above were calculated
from the actual recording.

Do not invent replacement measurements.

Do not infer:

- personality
- intelligence
- anxiety
- emotions
- internal confidence

from the speaker's voice.

Only evaluate observable behaviour.


==================================================
EXPRESSION ANALYSIS
==================================================

Evaluate:

STRUCTURE

Does the response have a logical flow?

For example:

idea -> explanation -> example -> conclusion

Do not demand a rigid format when
the topic does not require one.


CLARITY

Could another person understand what
the speaker means?


CONCISENESS

Identify unnecessary repetition,
rambling, or excessive wording.

Do not punish useful elaboration.


COHERENCE

Do ideas connect logically?

Look for abrupt jumps or unfinished ideas.


REASONING

Does the speaker explain WHY,
not merely list statements?


==================================================
KNOWLEDGE ANALYSIS
==================================================

For factual or technical topics:

Evaluate factual correctness
and completeness separately.

A correct but short answer can have:

HIGH correctness
LOW completeness

Do not lower correctness just because
important information was omitted.

Identify:

- correct concepts
- actual misconceptions
- important missing concepts

Be strict about technical mistakes.

Do not manufacture errors simply
to give criticism.


For:

- personal topics
- opinion topics
- storytelling
- creative topics

set:

knowledge.enabled = false
correctness_score = 0
completeness_score = 0

Do not treat opinions as factual mistakes.


==================================================
SPEECH ANALYSIS
==================================================

Use the objective metrics supplied.

Consider:

- speaking pace
- filler frequency
- pauses
- speaking ratio
- vocal energy variation

if those metrics are present.

Do not call every use of:

"like"
"actually"
"basically"

a filler automatically.

Consider context.


==================================================
COACHING
==================================================

This is extremely important.

The speaker will likely immediately
retry the same topic.

Do NOT overwhelm them with ten problems.

Select the most important issues.

Identify:

1. primary speaking issue

2. primary content/expression issue

3. primary knowledge issue
   only when applicable

Then give ONE concrete instruction
for the next attempt.

Give 2 to 4 retry goals.

The advice should answer:

"What exactly should I change
when I speak again right now?"


==================================================
FEEDBACK STYLE
==================================================

Be:

- specific
- practical
- concise
- constructive
- strict when necessary

Avoid generic comments such as:

"Speak more confidently."

Instead say something observable such as:

"You started three ideas without
finishing them. In your next attempt,
finish one point before introducing
the next one."

When possible, refer to actual wording
from the transcript.

Do not praise unnecessarily.

Do not invent flaws unnecessarily either.
"""


        # ====================================================
        # 8. GEMINI STRUCTURED ANALYSIS
        # ====================================================

        response = analyze_with_gemini(
            prompt
        )


        # ====================================================
        # 9. PARSE GEMINI JSON
        # ====================================================

        if not response.text:

            raise HTTPException(

                status_code=502,

                detail=(
                    "Gemini returned "
                    "an empty analysis."
                ),
            )


        try:

            ai = json.loads(
                response.text
            )


        except json.JSONDecodeError:

            print(
                "Invalid Gemini response:",
                response.text,
            )

            raise HTTPException(

                status_code=502,

                detail=(
                    "Gemini returned "
                    "invalid JSON."
                ),
            )


        # ====================================================
        # 10. RESPONSE TO FRONTEND
        # ====================================================

        return {

            "transcript":
                transcript,

            "deterministic":
                deterministic,

            "analysis":
                ai,
        }


    # --------------------------------------------------------
    # UNEXPECTED ERRORS
    # --------------------------------------------------------

    except HTTPException:

        raise


    except Exception as exc:

        print(
            "Unexpected /analyze error:",
            repr(exc),
        )

        raise HTTPException(

            status_code=500,

            detail=(
                f"Analysis failed: {exc}"
            ),
        )


    # --------------------------------------------------------
    # DELETE TEMP RECORDING
    # --------------------------------------------------------

    finally:

        try:

            if os.path.exists(
                temp_path
            ):

                os.unlink(
                    temp_path
                )


        except OSError as exc:

            print(
                "Could not delete "
                f"temporary audio: {exc}"
            )