"""Empty seed: implement the documented report contract."""
import json
from pathlib import Path
def solution():
    observations=json.loads(Path(__file__).with_name("observations.json").read_text())
    return {"groups": {}, "comparisons": {}, "conclusion": "Seed: no analysis."}
