#!/usr/bin/env python3
"""Fixed benchmark against the running server. Appends one row per prompt to bench.csv.
Usage: ./bench.py <label>      e.g. ./bench.py baseline-prebuilt-t6"""
import csv, json, os, subprocess, sys, time, urllib.request
label = sys.argv[1] if len(sys.argv) > 1 else "unlabelled"
here = os.path.dirname(os.path.abspath(__file__))
ip = subprocess.check_output(["tailscale", "ip", "-4"], text=True).strip()
url = f"http://{ip}:8080/v1/chat/completions"
PROMPTS = {
    "short":  ("What is the capital of France? Answer in one sentence.", 64),
    "reason": ("A train leaves at 3:40 pm and the trip takes 2 hours 35 minutes. When does it arrive? Explain briefly.", 200),
    "long":   ("Explain how a CPU cache works, in about 150 words.", 300),
}
def read(p):
    try: return open(p).read().strip()
    except OSError: return "?"
env = {"conf": read(os.path.join(here, "server.conf")),
       "profile": read("/sys/firmware/acpi/platform_profile"),
       "governor": read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")}
out = os.path.join(here, "bench.csv"); new = not os.path.exists(out)
with open(out, "a", newline="") as f:
    w = csv.writer(f)
    if new: w.writerow(["time","label","prompt","prompt_tokens","prompt_tok_s","gen_tokens","gen_tok_s","wall_s","profile","governor","conf"])
    for name, (text, n) in PROMPTS.items():
        body = json.dumps({"model":"gpt-oss-20b","messages":[{"role":"user","content":text}],
                           "max_tokens":n,"temperature":0,"seed":1,"cache_prompt":False}).encode()
        t = time.time()
        r = json.load(urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type":"application/json"}), timeout=1800))
        wall = time.time() - t; tm = r.get("timings", {})
        row = [time.strftime("%F %T"), label, name, tm.get("prompt_n"), round(tm.get("prompt_per_second",0),2),
               tm.get("predicted_n"), round(tm.get("predicted_per_second",0),2), round(wall,1),
               env["profile"], env["governor"], env["conf"]]
        w.writerow(row); f.flush()
        print(f"{name:7} prompt {row[4]:>7} tok/s | gen {row[6]:>6} tok/s | {row[5]} tokens | {row[7]}s")
