# Runs inside the Colab kernel (colab exec -f). Installs the pinned OpenThai 2.2 Markdown
# model + vLLM and starts a loopback-only server. Prints a progress dot every 10 s so the
# CLI's no-output timeout does not fire.
import json
import subprocess
import time
import urllib.request

REPO = "iapp/OpenThai2.2-OCR-Markdown-20261127"
REV = "5218d5b17b49f07422d548703ccb77d2f06c76a3"
VLLM = "vllm==0.32.0"
t0 = time.time()


def run(cmd):
    print("$", cmd.split(" 2>&1")[0], flush=True)
    done = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    tail = (done.stdout + done.stderr).strip().splitlines()[-3:]
    print("\n".join(tail), flush=True)
    if done.returncode:
        raise SystemExit(f"setup step failed: {cmd}")
    return done.stdout


gpu = run("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").strip()
run("pip install -q -U 'huggingface_hub>=1.24,<2'")
run(f"hf download {REPO} --revision {REV} --local-dir /content/OT22 "
    "--exclude 'reference/*' --exclude 'assets/*' --exclude 'dflash2/*'")
run(f"pip install -q -e '/content/OT22[client]' '{VLLM}' pypdfium2")
version = run("python -c 'import vllm; print(vllm.__version__)'").strip().splitlines()[-1]
print("install seconds", round(time.time() - t0), flush=True)

subprocess.Popen(
    "nohup vllm serve /content/OT22 --served-model-name nemotron-parse --trust-remote-code "
    "--host 127.0.0.1 --port 8000 --max-model-len 16384 --limit-mm-per-prompt '{\"image\":1}' "
    "> /content/vllm.log 2>&1 &", shell=True)
deadline = time.time() + 900
while time.time() < deadline:
    try:
        if urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2).status == 200:
            break
    except Exception:
        pass
    time.sleep(10)
    print(".", end="", flush=True)
else:
    print(subprocess.run("tail -30 /content/vllm.log", shell=True, capture_output=True, text=True).stdout)
    raise SystemExit("vLLM did not become ready")
pins = dict(model=f"{REPO}@{REV[:7]}", revision=REV, runtime=f"vLLM {version} on Colab", gpu=gpu)
open("/content/pins.json", "w").write(json.dumps(pins))
print("\nREADY", json.dumps(pins), "after", round(time.time() - t0), "s", flush=True)
