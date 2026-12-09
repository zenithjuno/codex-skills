# Runs inside the Colab kernel (colab exec -f): one JSON line on the detached parse.
import json
import subprocess
from pathlib import Path

lines = Path("/content/parse.log").read_text(errors="replace").splitlines()
pages = sum(1 for line in lines if line.startswith('{"doc"'))
errors = sum(1 for line in lines if line.startswith('{"doc"') and '"error": true' in line)
alive = subprocess.run(["pgrep", "-f", "worker.py"], capture_output=True).returncode == 0
packed, failed = "PACKED" in lines, "FAILED" in lines
if not (alive or packed or failed):
    failed = True  # the worker died without reaching its final line
print(json.dumps(dict(pages=pages, errors=errors, packed=packed, failed=failed, alive=alive,
                      tail=[line[-200:] for line in lines[-3:]])))
