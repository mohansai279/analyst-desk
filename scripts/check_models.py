"""Which guard/judge models does THIS key actually serve? One tiny call each. Run: check_models.bat"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from analyst_desk.llm import LLM
llm = LLM(budget_tokens=10**6)
for role, model in llm.models.items():
    if role == "embeddings": continue
    try:
        out = llm.chat(role, "", "Reply with the single word: ok")
        print(f"OK    {role:16s} {model:38s} -> {out.strip()[:30]!r}")
    except Exception as e:  # noqa: BLE001
        print(f"FAIL  {role:16s} {model:38s} -> {str(e)[:90]}")
