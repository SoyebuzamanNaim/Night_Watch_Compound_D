import asyncio,json,sys
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
sys.path.insert(0,str(Path.cwd()))
from scripts.provider_smoke import run_cached,load_secret_file,selected_cases
from app.settings import Settings
from app.compiler import INSTRUCTIONS_HASH, SCHEMA_HASH
from app.compiler.validation import REGISTRY_HASH
from datetime import datetime, timezone
async def main():
 report_path=Path("evidence/provider-final-groq.json")
 report=json.loads(report_path.read_text())
 assert report["instructions_hash"]==INSTRUCTIONS_HASH
 assert report["schema_hash"]==SCHEMA_HASH and report["registry_hash"]==REGISTRY_HASH
 assert report["settings_ms"]=={"gemini":2500,"groq":2500,"compiler_total":5200,"commit_reserve":800}
 args=SimpleNamespace(provider="groq",inject_primary=None,artifact_dir="evidence/provider-final-groq-artifacts",gemini_thinking_level=None,fixture="../prompt/sources/Night_Watch_Night_0.json",extended=True,only_cases=None,intercase_delay_ms=45000,queue_delay_ms=0,report=str(report_path))
 completed={a["case"] for a in report["attempts"] if a.get("cache")=="cold-L1-no-database"}
 pending=[c["name"] for c in selected_cases(args) if c["name"] not in completed]
 if not pending:
  print("No incomplete cold cases; no provider calls repeated")
  return 0
 args.only_cases=",".join(pending)
 report.setdefault("interruption_recovery",[]).append({"resumed":datetime.now(timezone.utc).isoformat(),"completed_cold_preserved":sorted(completed),"remaining_cold_cases":pending,"method":"Resume only remaining cases with original corpus/oracles/settings; completed cold and warm results preserved."})
 secrets=load_secret_file(".env")
 s=replace(Settings(),gemini_api_key=secrets.get("GEMINI_API_KEY",""),groq_api_key=secrets.get("GROQ_API_KEY",""),gemini_timeout_ms=2500,groq_timeout_ms=2500,groq_model="openai/gpt-oss-120b")
 return await run_cached(args,s,report)
sys.exit(asyncio.run(main()))
