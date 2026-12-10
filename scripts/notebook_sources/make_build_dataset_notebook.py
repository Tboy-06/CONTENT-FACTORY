"""Writes scripts/kaggle_build_dataset.ipynb. Edit this file, not the notebook:

    python scripts/notebook_sources/make_build_dataset_notebook.py scripts/kaggle_build_dataset.ipynb
"""
import json, sys

out = sys.argv[1]
cells = []


def md(s):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})


md(r"""
# CONTENT-FACTORY: build training data in the cloud (Kaggle)

Collects and converts training examples on Kaggle's free GPUs, so nothing is downloaded to the laptop.
The result is a **private** Hugging Face dataset that `colab_finetune_spark_4b_gguf.ipynb` trains from.

What the brain learns from it (see `scripts/cloud_dataset.py`):

| House | Examples | From |
|---|---|---|
| 1 Hooks | Real documentary cold opens | YouTube-Commons transcripts (CC-BY) |
| 2 Story | How real videos split into scenes, moods and storylines | FineVideo annotations |
| 3 Visuals | Full shot plans in the app's exact format; "the search found nothing, what else?" answers | Teacher model (Qwen2.5-14B, Apache-2.0) reading real documentary narration |
| 4 Cutting | What the editor did in each real scene | FineVideo annotations |
| 5 Copilot | Creators' chat requests answered with the app's real edit actions | Teacher model, on timelines made from its own shot plans |

**One-time setup**
1. kaggle.com → Create → New Notebook → File → Import Notebook → upload this file.
2. Right panel → Session options: **Accelerator: GPU T4 x2**, **Internet: on** (needs a phone-verified Kaggle account).
3. Add-ons → Secrets → add `HF_TOKEN`: a **write** token from huggingface.co/settings/tokens.
4. While signed in to Hugging Face, open huggingface.co/datasets/HuggingFaceFV/finevideo and accept its terms (otherwise that part is skipped).
5. Run all. It stops itself at `TIME_BUDGET_HOURS` and uploads what it has.

Running it again adds to the same dataset: earlier examples are kept, and topics that already
have a shot plan (or copilot chats) are skipped. To add only one kind, set `STAGES`, for example
`STAGES = {"copilot"}` to write copilot chats from the shot plans already in the dataset. The teacher model is split over both T4s (falling back to one if
that will not start) and answers many requests at once.

Then in the Colab notebook set `HF_CLOUD_DATASET` to the name printed at the end.
""")

code(r"""
# Settings
REPO_URL = "https://github.com/Tboy-06/CONTENT-FACTORY.git"
REPO_BRANCH = "fix/review-bugs"            # change to "main" once merged
HF_DATASET_NAME = "cf-training-cloud"      # created private under your Hugging Face account

TEACHER_MODEL = "Qwen/Qwen2.5-14B-Instruct-AWQ"   # Apache-2.0: its answers may be used for training
# If vLLM will not start, set TEACHER_BACKEND = "api" and add secret TEACHER_API_KEY for any
# OpenAI-compatible endpoint (for example OpenRouter), then set TEACHER_API_MODEL.
TEACHER_BACKEND = "vllm"
TEACHER_API_BASE = "https://openrouter.ai/api/v1"
TEACHER_API_MODEL = "qwen/qwen-2.5-72b-instruct"

N_DOCS = 3000          # documentary transcripts to collect (cold opens + plan notes); ~10 min
N_FINEVIDEO = 3000     # annotated videos to read (only the labels, never the video files)
N_PLANS = 4000         # shot plans the teacher writes (the time budget usually stops it first)
N_RESCUE = 3000        # "search found nothing" answers
N_COPILOT = 500        # copilot conversations (about 6 requests each, ~1.5 h for 500)
TIME_BUDGET_HOURS = 8.0
# Which parts to run. Copilot chats are made from shot plans, so on a fresh dataset keep "plans".
STAGES = {"transcripts", "finevideo", "plans", "rescue", "copilot"}

# True = tiny run (about 20-30 minutes) that checks every step end to end and uploads to
# "<name>-smoke". Set back to False for the real run.
SMOKE_TEST = False
""")

code(r"""
import os, sys, json, time, random, subprocess
if SMOKE_TEST:
    N_DOCS, N_FINEVIDEO, N_PLANS, N_RESCUE, N_COPILOT = 30, 20, 12, 12, 6
    HF_DATASET_NAME += "-smoke"
    TIME_BUDGET_HOURS = 1.5
START = time.time()
def hours_left():
    return TIME_BUDGET_HOURS - (time.time() - START) / 3600

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "datasets", "huggingface_hub"], check=True)
if TEACHER_BACKEND == "vllm":
    # Not fatal: if vLLM cannot install, the teacher step is skipped and the rest still runs.
    if subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vllm"]).returncode != 0:
        print("vLLM did not install; shot plans will be skipped unless TEACHER_BACKEND = 'api'.")

if not os.path.isdir("CONTENT-FACTORY"):
    subprocess.run(["git", "clone", "--depth", "1", "-b", REPO_BRANCH, REPO_URL], check=True)
sys.path.insert(0, os.path.abspath("CONTENT-FACTORY/scripts"))
import cloud_dataset as cd

from kaggle_secrets import UserSecretsClient
secrets = UserSecretsClient()
HF_TOKEN = secrets.get_secret("HF_TOKEN")
os.environ["HF_TOKEN"] = HF_TOKEN
from huggingface_hub import HfApi
api = HfApi(token=HF_TOKEN)
HF_USER = api.whoami()["name"]
REPO_ID = f"{HF_USER}/{HF_DATASET_NAME}"

cold_opens, plan_sources, fine_rows, plan_rows, rescue_rows = [], [], [], [], []
copilot_rows, copilot_eval = [], []   # copilot chats; about 1 in 20 is kept apart as a test

# Earlier runs' examples stay in the dataset; their topics and searches are not asked again.
earlier_rows = []
try:
    from huggingface_hub import hf_hub_download
    _path = hf_hub_download(REPO_ID, "cloud_train.jsonl", repo_type="dataset", token=HF_TOKEN)
    with open(_path, encoding="utf-8") as f:
        earlier_rows = [json.loads(line) for line in f if line.strip()]
except Exception as e:
    print("No earlier examples to keep:", type(e).__name__)
earlier_eval = []
try:
    _path = hf_hub_download(REPO_ID, "copilot_eval.jsonl", repo_type="dataset", token=HF_TOKEN)
    with open(_path, encoding="utf-8") as f:
        earlier_eval = [json.loads(line) for line in f if line.strip()]
except Exception:
    pass
done_topics = {cd.plan_topic(r) for r in earlier_rows} - {""}
done_rescue = {r["messages"][1]["content"] for r in earlier_rows if r.get("source") == "search_rescue"}
print(f"Keeping {len(earlier_rows):,} examples from earlier runs ({len(done_topics):,} topics already planned)")

def save_and_upload(stage):
    # Write everything collected so far and upload it, so a later failure loses nothing.
    from collections import Counter
    rows = cd.dedupe(earlier_rows + cold_opens + fine_rows + plan_rows + rescue_rows + copilot_rows)
    tests = cd.dedupe(earlier_eval + copilot_eval)
    for name, part in (("cloud_train.jsonl", rows), ("copilot_eval.jsonl", tests)):
        with open(name, "w", encoding="utf-8") as f:
            for r in part:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if rows:
        api.create_repo(REPO_ID, repo_type="dataset", private=True, exist_ok=True)
        api.upload_file(path_or_fileobj="cloud_train.jsonl", path_in_repo="cloud_train.jsonl",
                        repo_id=REPO_ID, repo_type="dataset", commit_message=f"{stage}: {len(rows)} examples")
    if tests and copilot_eval:
        api.upload_file(path_or_fileobj="copilot_eval.jsonl", path_in_repo="copilot_eval.jsonl",
                        repo_id=REPO_ID, repo_type="dataset", commit_message=f"{stage}: {len(tests)} copilot tests")
    print(f"[saved after {stage}] {len(rows):,} examples -> {REPO_ID}  {dict(Counter(r['source'] for r in rows))}")
    return rows

print("Signed in to Hugging Face. Builder loaded from", REPO_BRANCH, "| smoke test" if SMOKE_TEST else "")
""")

md("## 1. Documentary transcripts → cold opens and plan notes")

code(r"""
from datasets import load_dataset
if "transcripts" not in STAGES:
    print("Transcripts: skipped (not in STAGES)")
else:

    from huggingface_hub import list_repo_files

    # The dataset card points at files that do not exist, so read its parquet files one by one
    # (one at a time also avoids errors when files have slightly different columns).
    yt_files = [f for f in list_repo_files("PleIAs/YouTube-Commons", repo_type="dataset") if f.endswith(".parquet")]
    random.seed(3407 + len(earlier_rows))   # a different slice of transcripts on each run
    random.shuffle(yt_files)
    print(f"{len(yt_files)} transcript files available")

    def yt_rows():
        for name in yt_files:
            try:
                part = load_dataset("parquet", data_files=f"hf://datasets/PleIAs/YouTube-Commons/{name}",
                                    split="train", streaming=True)
                for row in part:
                    yield row
            except Exception as e:
                print(f"  skipped {name}: {str(e)[:120]}")

    scanned = 0
    for row in yt_rows():
        scanned += 1
        if scanned % 50000 == 0:
            print(f"  scanned {scanned:,} transcripts, kept {len(plan_sources):,} documentaries")
        if len(plan_sources) >= N_DOCS or hours_left() < TIME_BUDGET_HOURS - 1.0:
            break
        if not cd.is_documentary(row):
            continue
        cold_opens += cd.transcript_examples(row)
        notes = cd.narration_excerpt(row)
        topic = cd.clean_title(row.get("title", ""))
        if topic and len(notes.split()) >= 120:
            plan_sources.append({"topic": topic, "notes": notes, "credit": row.get("video_link", "")})

    print(f"Cold opens: {len(cold_opens):,}   plan sources: {len(plan_sources):,}   (scanned {scanned:,})")
    save_and_upload("transcripts")
""")

md("## 2. FineVideo labels → scene structure and editing")

code(r"""
try:
    if "finevideo" not in STAGES:
        raise RuntimeError("not in STAGES")
    try:
        fv = load_dataset("HuggingFaceFV/finevideo", split="train", streaming=True, columns=["json"])
    except (TypeError, ValueError):
        print("This datasets version cannot skip the video column; this part will be slower.")
        fv = load_dataset("HuggingFaceFV/finevideo", split="train", streaming=True)
    for i, row in enumerate(fv):
        if i >= N_FINEVIDEO or hours_left() < TIME_BUDGET_HOURS - 2.0:
            break
        if i == 0:
            meta = cd.finevideo_meta(row)
            scene0 = (meta.get("scenes") or [{}])[0]
            print("Label fields:", sorted(meta)[:20])
            print("Scene fields:", sorted(scene0)[:20] if isinstance(scene0, dict) else scene0)
        fine_rows += cd.finevideo_examples(row)
        if i == 49 and not fine_rows:
            print("No examples from the first 50 videos: the label fields differ from what")
            print("cloud_dataset.finevideo_examples expects (see the field names above). Skipping.")
            break
    print(f"FineVideo examples: {len(fine_rows):,}")
except Exception as e:
    print("FineVideo skipped (not in STAGES, or accept its terms on Hugging Face with this account):", str(e)[:200])
if fine_rows:
    save_and_upload("finevideo")
""")

md("## 3. Teacher model writes shot plans in the app's format")

code(r"""
# The teacher runs as a local server, so many requests are answered at once (the old way wrote
# about one plan at a time). It is split over both T4s; if that will not start within
# 15 minutes, it tries once more without peer-to-peer GPU links, then falls back to one GPU.
import shutil, signal, requests
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

teach, server, TEACHER_CONCURRENCY = None, None, 4
PORT = 8000
STATE = {"schema": True, "schema_errors": 0, "strict": True, "strict_errors": 0, "errors": 0}

def _log_tail(path, n=25):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-n:])
    except OSError:
        return ""

def start_server(tp, minutes, eager=False, no_p2p=False):
    exe = shutil.which("vllm")
    cmd = ([exe, "serve", TEACHER_MODEL] if exe else
           [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", TEACHER_MODEL])
    cmd += ["--quantization", "awq", "--dtype", "half", "--tensor-parallel-size", str(tp),
            "--max-model-len", "6144", "--gpu-memory-utilization", "0.92",
            "--max-num-seqs", "48" if tp > 1 else "16", "--port", str(PORT)]
    if eager:
        cmd.append("--enforce-eager")
    env = dict(os.environ)
    if no_p2p:
        env["NCCL_P2P_DISABLE"] = "1"
    log_path = f"teacher_tp{tp}{'_eager' if eager else ''}.log"
    log = open(log_path, "w")
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        if p.poll() is not None:
            break
        try:
            if requests.get(f"http://localhost:{PORT}/health", timeout=5).status_code == 200:
                return p
        except requests.RequestException:
            pass
        time.sleep(10)
    print(f"Teacher on {tp} GPU(s) did not start. Last lines of {log_path}:")
    print(_log_tail(log_path))
    try:
        os.killpg(p.pid, signal.SIGKILL)   # also ends its GPU worker processes
    except (ProcessLookupError, PermissionError):
        pass
    time.sleep(15)
    return None

try:
  if not STAGES & {"plans", "rescue", "copilot"}:
    raise RuntimeError("no teacher work in STAGES")
  if TEACHER_BACKEND == "vllm":
    T0 = time.time()
    for tp, minutes, eager, no_p2p, conc in [(2, 15, False, False, 48), (2, 12, True, True, 48),
                                              (1, 12, False, False, 12), (1, 10, True, False, 12)]:
        server = start_server(tp, minutes, eager, no_p2p)
        if server:
            TEACHER_CONCURRENCY = conc
            print(f"Teacher ready on {tp} GPU(s) after {(time.time() - T0) / 60:.1f} min:", TEACHER_MODEL)
            break
    if server is None:
        raise RuntimeError("the teacher server would not start on either setup")
    BASE, MODEL_NAME, HEADERS = f"http://localhost:{PORT}/v1", TEACHER_MODEL, {}
  else:
    BASE, MODEL_NAME = TEACHER_API_BASE, TEACHER_API_MODEL
    HEADERS = {"Authorization": f"Bearer {secrets.get_secret('TEACHER_API_KEY')}"}
    print("Teacher ready (API):", TEACHER_API_MODEL)

  def _post(body):
    return requests.post(f"{BASE}/chat/completions", json=body, headers=HEADERS, timeout=1500)

  def ask(msgs, schema=None, max_tokens=3000, fallback=None):
    body = {"model": MODEL_NAME, "messages": msgs, "temperature": 0.6, "top_p": 0.9, "max_tokens": max_tokens}
    # Locks the answer to the app's plan format, so it is always complete, valid JSON. If the
    # server refuses a format, try the fallback format, then none.
    formats = [f for f in (schema, fallback) if f is not None] if STATE["schema"] else []
    if len(formats) == 2 and formats[0] is formats[1]:
        formats = formats[:1]
    try:
        r = None
        for k, fmt in enumerate(formats):
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": fmt}}
            r = _post(body)
            if r.status_code != 400:
                break
            if k == 0 and len(formats) == 2:
                STATE["strict_errors"] += 1
                if STATE["strict_errors"] == 1:
                    print("  The server refused the stricter format:", r.text[:300])
                if STATE["strict_errors"] == 5 and STATE["strict"]:
                    STATE["strict"] = False
                    print("  Using the plain plan format from now on.")
            else:
                STATE["schema_errors"] += 1
                if STATE["schema_errors"] == 20 and STATE["schema"]:
                    STATE["schema"] = False
                    print("  The teacher keeps refusing the locked format; asking without it from now on.")
        if r is None or r.status_code == 400:
            body.pop("response_format", None)
            r = _post(body)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""
    except Exception as e:
        STATE["errors"] += 1
        if STATE["errors"] <= 3:
            print("  teacher request failed:", str(e)[:200])
        return ""

  def teach(conversations, schema=None, max_tokens=3000, fallback=None):
    with ThreadPoolExecutor(TEACHER_CONCURRENCY) as pool:
        return list(pool.map(lambda m: ask(m, schema, max_tokens, fallback), conversations))

  test = teach([[{"role": "user", "content": "Reply with the single word OK."}]], max_tokens=5)
  print("Teacher test answer:", repr(test[0][:20]))
except Exception as e:
    teach = None
    print("Teacher model could not start, so shot plans are skipped this run:", str(e)[:500])
    print("The transcript and FineVideo examples are already saved.")
""")

code(r"""
random.seed(3407)
random.shuffle(plan_sources)
sources = [s for s in plan_sources if s["topic"] not in done_topics][:N_PLANS] if teach and "plans" in STAGES else []
# The strict format also requires a photo search on every photo shot; the plain one is the
# fallback if the server cannot follow it.
STRICT_SCHEMA, PLAIN_SCHEMA = cd.strict_plan_json_schema(), cd.plan_json_schema()
CHUNK = TEACHER_CONCURRENCY * 4      # about 10-20 minutes of work between uploads
reasons = Counter()
for start in range(0, len(sources), CHUNK):
    if hours_left() < 0.75:
        print("Time budget reached; stopping plans.")
        break
    batch = sources[start:start + CHUNK]
    t = time.time()
    answers = teach([cd.plan_teacher_messages(s["topic"], s["notes"]) for s in batch],
                    STRICT_SCHEMA if STATE["strict"] else PLAIN_SCHEMA, fallback=PLAIN_SCHEMA)
    for s, a in zip(batch, answers):
        if not a:
            reasons["no_answer"] += 1
            continue
        plan, why = cd.check_teacher_plan(a)
        if plan is None:
            reasons[why] += 1
            continue
        row = cd.plan_example(s["topic"], s["notes"], a)
        row["credit"] = s["credit"]
        plan_rows.append(row)
        reasons["passed"] += 1
    mins = (time.time() - t) / 60
    print(f"  plans {start + len(batch):,}/{len(sources):,} asked, {len(plan_rows):,} passed "
          f"({len(batch) / max(mins, 0.01):.1f} per minute)  {dict(reasons)}")
    save_and_upload("plans so far")
""")

code(r"""
all_plans = [r for r in earlier_rows if r.get("source") == "shot_plan"] + plan_rows
tasks = [t for row in all_plans for t in cd.rescue_tasks(row)
         if cd.rescue_user_prompt(t["sentence"], t["query"]) not in done_rescue]
random.shuffle(tasks)
tasks = tasks[:N_RESCUE] if teach and "rescue" in STAGES else []
CHUNK = TEACHER_CONCURRENCY * 8
for start in range(0, len(tasks), CHUNK):
    if hours_left() < 0.4:
        print("Time budget reached; stopping search rescue.")
        break
    batch = tasks[start:start + CHUNK]
    answers = teach([cd.rescue_teacher_messages(t["sentence"], t["query"]) for t in batch],
                    cd.RESCUE_JSON_SCHEMA, max_tokens=200)
    rescue_rows += [r for r in (cd.rescue_example(t["sentence"], t["query"], a)
                                for t, a in zip(batch, answers)) if r]
    print(f"  search rescue {start + len(batch):,}/{len(tasks):,} asked, {len(rescue_rows):,} kept")
print(f"Search rescue examples: {len(rescue_rows):,}")
""")

md("## 3b. Teacher answers copilot chat requests with the app's edit actions")

code(r"""
# Each conversation starts from a timeline made from one of the teacher's shot plans (sometimes an
# uploaded video instead, or both). The teacher writes 6 requests a creator might type, then answers
# each under the app's exact copilot instructions. Answers the app could not carry out, or that do
# not do what was asked (wrong beat, acting on a question), are dropped.
done_copilot = {r.get("topic") for r in earlier_rows if r.get("source") == "copilot_chat"}
all_plans = [r for r in earlier_rows if r.get("source") == "shot_plan"] + plan_rows
random.Random(11).shuffle(all_plans)
scenarios = []
if teach and "copilot" in STAGES:
    for row in all_plans:
        if len(scenarios) >= N_COPILOT:
            break
        sc = cd.copilot_scenario(row, seed=3407)
        if sc and sc["topic"] not in done_copilot:
            scenarios.append(sc)
print(f"Copilot conversations to write: {len(scenarios):,} (from {len(all_plans):,} shot plans)")
REQUEST_SCHEMA = cd.copilot_request_schema(6)
CHUNK = max(4, TEACHER_CONCURRENCY // 2)   # conversations per round, about 6 requests each
copilot_reasons = Counter()
for start in range(0, len(scenarios), CHUNK):
    if hours_left() < 0.3:
        print("Time budget reached; stopping copilot chats.")
        break
    batch = scenarios[start:start + CHUNK]
    t = time.time()
    replies = teach([cd.copilot_request_messages(sc) for sc in batch], REQUEST_SCHEMA, max_tokens=900)
    jobs = [(sc, req) for sc, rep in zip(batch, replies) for req in cd.copilot_requests(sc, rep)]
    answers = teach([cd.copilot_answer_messages(sc, req["text"]) for sc, req in jobs],
                    cd.cp.ANSWER_SCHEMA, max_tokens=700)
    for (sc, req), a in zip(jobs, answers):
        answer, why = cd.check_copilot_answer(sc, req, a) if a else (None, "no_answer")
        copilot_reasons[why] += 1
        if answer is not None:
            row = cd.copilot_example(sc, req, a)
            (copilot_eval if cd.is_copilot_eval(row) else copilot_rows).append(row)
    mins = (time.time() - t) / 60
    print(f"  copilot {start + len(batch):,}/{len(scenarios):,} conversations, {len(jobs):,} requests this round, "
          f"{len(copilot_rows):,} kept + {len(copilot_eval):,} test ({len(jobs) / max(mins, 0.01):.0f} per minute)  "
          f"{dict(copilot_reasons)}")
    save_and_upload("copilot so far")
if server:
    os.killpg(server.pid, signal.SIGTERM)
""")

md("## 4. Save to a private Hugging Face dataset")

code(r"""
from collections import Counter
all_rows = save_and_upload("done")
print("By House:", dict(Counter(r["house"] for r in all_rows)))
print(f"\nDone: {len(all_rows):,} examples in the private dataset {REPO_ID}")
print(f'In the Colab notebook set:  HF_CLOUD_DATASET = "{REPO_ID}"')

print("\nThree random examples to eyeball (and one copilot chat, if any):")
picks = random.sample(all_rows, min(3, len(all_rows)))
picks += [r for r in random.sample(copilot_rows, min(1, len(copilot_rows)))]
for r in picks:
    print("-" * 60)
    print("USER:", r["messages"][1]["content"][:400])
    if r.get("source") == "copilot_chat":
        print("TIMELINE:", r["messages"][0]["content"].split("Timeline:")[-1][:500])
    print("ANSWER:", r["messages"][2]["content"][:600])
""")


nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 5}
with open(out, "w", encoding="utf-8") as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)
print("wrote", out, len(cells), "cells")
