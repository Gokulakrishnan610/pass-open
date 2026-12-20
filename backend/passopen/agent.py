"""Strands Agents: read messy police posts, and explain a verdict in plain words.

Model: Amazon Bedrock (Amazon Nova) on AWS. For offline development the same
agent can run on a local Ollama model (MODEL_PROVIDER=ollama).
"""

import json
import os
import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from strands import Agent, tool

from . import route

PROVIDER = os.environ.get("MODEL_PROVIDER", "bedrock")
BEDROCK_MODEL = os.environ.get("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:4b-instruct")


def model():
    if PROVIDER == "ollama":
        from strands.models.ollama import OllamaModel

        return OllamaModel(os.environ.get("OLLAMA_HOST", "http://localhost:11434"), model_id=OLLAMA_MODEL, temperature=0)
    from strands.models import BedrockModel

    return BedrockModel(model_id=BEDROCK_MODEL, temperature=0, max_tokens=800)


def model_label() -> str:
    return f"Ollama · {OLLAMA_MODEL}" if PROVIDER == "ollama" else f"Amazon Bedrock · {BEDROCK_MODEL}"


# ------------------------------------------------------------ post reader
class PostFacts(BaseModel):
    """Road facts extracted from one official post."""

    checkpoints: list[Literal["manali", "palchan", "solang", "dhundi", "south_portal", "north_portal", "sissu"]] = Field(
        description="Every checkpoint this rule applies to. 'Beyond X' means all checkpoints after X towards Sissu."
    )
    status: Literal["open", "restricted", "closed"] = Field(
        description="closed = no vehicles; restricted = only some vehicles (e.g. 4x4); open = normal traffic"
    )
    vehicles: Literal["all", "4x4", "none"] = Field(description="Which vehicles may pass")
    effective_from: str | None = Field(
        description="Time the rule starts, 24h HH:MM, or null if it applies immediately"
    )
    summary_en: str = Field(description="One short plain-English sentence for a tourist")


POST_PROMPT = f"""You read official road updates (Kullu/Lahaul police, district administration, BRO)
for the route {route.ROUTE_NAME}. Posts may be in Hindi, English or a mix.
Checkpoints in order from Manali: {", ".join(f"{c['id']} ({c['name']})" for c in route.CHECKPOINTS)}.
"Beyond Solang Nala" means dhundi, south_portal, north_portal and sissu.
"Atal Tunnel" means south_portal and north_portal. Lahaul side means north_portal and sissu.
Extract the facts exactly. Never invent a time that is not in the post."""


def read_post(text: str) -> dict:
    """Use a Strands agent to turn one post into structured facts."""
    try:
        agent = Agent(model=model(), system_prompt=POST_PROMPT, callback_handler=None)
        facts: PostFacts = agent(f"Official post:\n{text}", structured_output_model=PostFacts).structured_output
        out = facts.model_dump()
        out["parsed_by"] = model_label()
    except Exception as e:  # model offline or unavailable: keep the app usable
        out = fallback_read(text)
        out["parsed_by"] = f"rule-based fallback ({type(e).__name__})"
    if not out["checkpoints"]:
        out["checkpoints"] = ["dhundi", "south_portal", "north_portal", "sissu"]
    return out


def fallback_read(text: str) -> dict:
    t = text.lower()
    if "4x4" in t or "4×4" in t or "4 x 4" in t or "फोर बाय फोर" in t:
        status, vehicles = "restricted", "4x4"
    elif any(w in t for w in ["closed", "बंद", "restricted for all", "not allowed", "रोक"]):
        status, vehicles = "closed", "none"
    else:
        status, vehicles = "open", "all"
    cps = []
    if "beyond solang" in t or "सोलंग नाला से आगे" in t or "solang nala se aage" in t:
        cps = ["dhundi", "south_portal", "north_portal", "sissu"]
    elif "atal" in t or "अटल" in t:
        cps = ["south_portal", "north_portal"]
    m = re.search(r"(\d{1,2})[:.](\d{2})\s*(am|pm|बजे)?", t)
    eff = None
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and h < 12:
            h += 12
        eff = f"{h:02d}:{mi:02d}"
    return {"checkpoints": cps, "status": status, "vehicles": vehicles, "effective_from": eff,
            "summary_en": text.strip()[:140]}


# --------------------------------------------------------------- advisor
ADVISOR_PROMPT = """You are Pass Open?, a calm road-safety helper for families driving Manali -> Sissu in winter.
Always call the check_route tool before answering. Never change the times or the verdict it returns.
Start your reply with the tool's "headline" in the requested language, word for word.
Then add at most 2 short sentences in that language explaining why, using the tool's "reasons".
If the verdict is no_go, never say they can go: be kind but clear, and mention the safe alternative.
End with one line naming the sources."""


def advise(question: str, lang: str, check) -> str:
    """Answer a free-text question. `check(dest, four_by_four)` returns the verdict dict."""

    @tool
    def check_route(dest: str, four_by_four: bool = False) -> str:
        """Check whether a family can drive from Manali to a destination now, and the turn-back time.

        Args:
            dest: one of manali, palchan, solang, dhundi, south_portal, north_portal, sissu
            four_by_four: true if the vehicle is a 4x4
        """
        if dest not in route.IDS:
            dest = "sissu"
        v = check(dest, four_by_four)
        slim = {k: v[k] for k in ("verdict", "dest_name", "reasons", "sources")}
        slim["headline"] = v["headline"].get(lang, v["headline"]["en"])
        if v.get("alternative"):
            slim["safe_alternative"] = v["alternative"]["headline"].get(lang, v["alternative"]["headline"]["en"])
        return json.dumps(slim, ensure_ascii=False)

    language = {"en": "English", "hi": "Hindi", "ta": "Tamil"}.get(lang, "English")
    agent = Agent(model=model(), system_prompt=ADVISOR_PROMPT, tools=[check_route], callback_handler=None)
    result = agent(f"Language: {language}\nTraveller asks: {question}")
    return re.sub(r"<thinking>.*?</thinking>", "", str(result), flags=re.S).strip()


def today_at(hhmm: str, ref: datetime) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return ref.replace(hour=h, minute=m, second=0, microsecond=0)
