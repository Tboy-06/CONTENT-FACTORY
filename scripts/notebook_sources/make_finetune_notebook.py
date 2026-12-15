"""Writes scripts/colab_finetune_spark_4b_gguf.ipynb. Edit this file, not the notebook:

    python scripts/notebook_sources/make_finetune_notebook.py scripts/colab_finetune_spark_4b_gguf.ipynb
"""
import json, sys

out = sys.argv[1]
cells = []


def md(s):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})


md(r"""
# CONTENT-FACTORY: train the brain (QLoRA → GGUF), on Kaggle or Colab

Trains `Qwen/Qwen2.5-3B-Instruct` with QLoRA on your examples, merges it and exports
`Spark-X2.5-4B-Q4_K_M.gguf`, the file the app loads from `C:\models`.

**On Kaggle (recommended).** It runs in the background for up to 12 hours, so the laptop can sleep or restart.
1. On the laptop: `python scripts/prepare_training_set.py --keep-eval` (refreshes `C:\cf_training\train.jsonl`, keeps the test set).
2. Upload `train.jsonl` and `eval_set.jsonl` (both in `C:\cf_training`) as one private Kaggle dataset and add it here
   (**Add Input**). With `eval_set.jsonl` the notebook also scores plain Qwen against the tuned model at the end.
3. Add your `kaggle_build_dataset` notebook as a second input (**Add Input → Your Work**): its `cloud_train.jsonl` holds the teacher's examples.
4. Accelerator **GPU T4 x2**, then **Save Version → Save & Run All**.
5. Download `Spark-X2.5-4B-Q4_K_M.gguf` from the **Output** tab.

**On Colab.** Upload `train.jsonl` when asked. For the cloud examples add the Colab secret `HF_TOKEN`.
Keep the tab open: Colab stops when the browser closes, and a large run can take several hours.

**After.** On the laptop, score the old model first (`python scripts/eval_model.py --label base`), put the new GGUF at
`C:\models\Spark-X2.5-4B-Q4_K_M.gguf`, then run `--label tuned` and `--compare base tuned`.

`SMOKE_TEST = True` checks the whole pipeline in about 20 minutes on 64 built-in examples, without your data.
""")

code(r"""
# Settings
SMOKE_TEST = False     # True: 64 built-in examples and a few steps, then the full export; checks the pipeline
TRAIN_HOURS = 8.0      # training stops by itself after this long; what it learned is still merged and exported
USE_BOTH_GPUS = True   # Kaggle T4 x2: train on both GPUs (about twice as fast); falls back to one GPU if that fails

# Cloud examples from scripts/kaggle_build_dataset.ipynb. On Kaggle, add that notebook as an input.
# Otherwise they are downloaded from Hugging Face with the secret HF_TOKEN.
HF_CLOUD_DATASET = ""  # "" means "<your Hugging Face name>/cf-training-cloud"
# The most examples of each kind to use, so the cloud rows do not drown out your own approved plans.
CLOUD_CAPS = {"shot_plan": 4000, "search_rescue": 1500, "documentary_cold_open": 1500, "copilot_chat": 3000}
OTHER_CLOUD_CAP = 1000  # each other kind (FineVideo scene and editing examples)

BASE_MODEL_ID = "Qwen/Qwen2.5-3B-Instruct"
# Longer examples are dropped, not cut: a cut-off answer teaches the model to stop mid-JSON.
MAX_SEQ_LEN = 2048
NUM_EPOCHS = 1
SEQS_PER_STEP = 8      # examples per optimizer step, whatever the number of GPUs
TARGET_GGUF = "Spark-X2.5-4B-Q4_K_M.gguf"
# After the export: score plain Qwen and the tuned model on eval_set.jsonl (if attached) with the
# same checks as scripts/eval_model.py. About 20-30 minutes; never affects the exported file.
QUICK_SCORE = True
REPO_URL = "https://github.com/Tboy-06/CONTENT-FACTORY.git"  # where eval_model.py's checks come from
REPO_BRANCH = "fix/review-bugs"
""")

md("## 1. Packages")

code(r"""
import os, sys, subprocess

ON_KAGGLE = os.path.exists("/kaggle/working")
try:
    import google.colab  # noqa: F401
    ON_COLAB = True
except ImportError:
    ON_COLAB = False
OUT_DIR = "/kaggle/working" if ON_KAGGLE else os.getcwd()  # what you download
WORK_DIR = "/tmp/cf_work" if ON_KAGGLE else os.path.join(os.getcwd(), "cf_work")  # big temporary files
os.makedirs(WORK_DIR, exist_ok=True)

subprocess.check_call([
    sys.executable, "-m", "pip", "install", "-q", "--upgrade",
    "bitsandbytes", "peft", "accelerate", "datasets", "transformers",
    "sentencepiece", "protobuf", "gguf", "mistral_common",
])
import torch
N_GPUS = torch.cuda.device_count()
print(f"Running on {'Kaggle' if ON_KAGGLE else 'Colab' if ON_COLAB else 'this machine'} with {N_GPUS} GPU(s)")
subprocess.call(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
""")

md("## 2. Examples: yours, plus the best of the cloud ones")

code(r"""
import glob, json, random, re
from collections import Counter


def find_input(name):
    # Kaggle mounts inputs under /kaggle/input; on Colab the upload lands next to the notebook.
    hits = glob.glob(f"/kaggle/input/**/{name}", recursive=True) if ON_KAGGLE else []
    if os.path.exists(name):
        hits.append(name)
    return max(hits, key=os.path.getsize) if hits else None


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# Hooks that greet instead of opening on the story ("Welcome to...", "Hey dolls, today we're...").
# Same pattern as GREETING in scripts/cloud_dataset.py; older cloud rows were made before it existed.
GREETING = re.compile(
    r"^\W*(welcome( back)?\b|hey\b|hi\b|hello\b|howdy\b|what'?s up\b|good (morning|afternoon|evening)\b|"
    r"today,? (we|i)\b|today on\b|in (this|today'?s) (video|episode)\b|my name is\b|i'?m your host\b|"
    r"(so,? )?(guys|everyone|everybody|folks)\b|this is \w+ (and|here)\b)",
    re.IGNORECASE,
)


def opens_with_greeting(row):
    answer = row["messages"][-1]["content"]
    if row.get("source") == "documentary_cold_open":
        return bool(GREETING.match(answer))
    if row.get("source") == "shot_plan":
        try:
            return bool(GREETING.match(json.loads(answer)["sentences"][0]["text"]))
        except Exception:
            return False
    return False


def pick_cloud(rows, caps, other_cap, seed=3407):
    # At most caps[kind] examples of each kind; random, but the same choice every run.
    # Cold opens and shot plans that open with a greeting are left out.
    by_kind, greetings = {}, Counter()
    for r in rows:
        msgs = r.get("messages") or []
        if msgs and msgs[-1].get("role") == "assistant" and isinstance(msgs[-1].get("content"), str):
            if opens_with_greeting(r):
                greetings[r.get("source", "?")] += 1
                continue
            by_kind.setdefault(r.get("source", "?"), []).append(r)
    if greetings:
        print("Left out (open with a greeting):", dict(greetings))
    picked = []
    for kind in sorted(by_kind):
        items = by_kind[kind]
        random.Random(f"{seed}-{kind}").shuffle(items)
        picked.extend(items[: caps.get(kind, other_cap)])
    return picked


def hf_token():
    try:
        if ON_KAGGLE:
            from kaggle_secrets import UserSecretsClient
            return UserSecretsClient().get_secret("HF_TOKEN")
        if ON_COLAB:
            from google.colab import userdata
            return userdata.get("HF_TOKEN")
    except Exception:
        pass
    return os.environ.get("HF_TOKEN")


def download_cloud():
    token = hf_token()
    if not token:
        return None
    from huggingface_hub import HfApi, hf_hub_download
    try:
        repo = HF_CLOUD_DATASET or f"{HfApi(token=token).whoami()['name']}/cf-training-cloud"
        return hf_hub_download(repo, "cloud_train.jsonl", repo_type="dataset", token=token)
    except Exception as e:
        print("Could not download the cloud examples:", str(e)[:200])
        return None


def smoke_rows(n=64):
    plan = {"sentences": [{"text": f"Sentence {i}: the Glomar Explorer lifted part of a Soviet submarine.",
                           "beats": [{"type": "treated_image", "search_query": "Glomar Explorer 1974",
                                      "visual_prompt": "", "camera_movement": "push_in", "sfx": "whoosh.wav"}]}
                          for i in range(5)]}
    return [{"messages": [{"role": "system", "content": "You are the video director."},
                          {"role": "user", "content": f"Plan short number {i} about Project Azorian."},
                          {"role": "assistant", "content": json.dumps(plan)}]} for i in range(n)]


rows, kinds = [], Counter()
if SMOKE_TEST:
    rows = smoke_rows()
    kinds["smoke test"] = len(rows)
else:
    train_path = find_input("train.jsonl")
    if not train_path and ON_COLAB:
        from google.colab import files
        print("Run `python scripts/prepare_training_set.py --keep-eval` on the laptop first, then")
        print(r"select C:\cf_training\train.jsonl to upload:")
        for name in files.upload():
            if name != "train.jsonl":
                os.rename(name, "train.jsonl")
            break
        train_path = find_input("train.jsonl")
    if not train_path:
        raise SystemExit("train.jsonl not found. On Kaggle, upload it as a dataset and add it with Add Input.")
    for rec in read_jsonl(train_path):
        msgs = rec["messages"]
        # Guard against the raw dataset being uploaded by mistake.
        assert msgs[-1]["role"] == "assistant" and isinstance(msgs[-1]["content"], str), \
            "Upload train.jsonl (made by prepare_training_set.py), not dataset.jsonl"
        rows.append({"messages": msgs})
        kinds["yours: " + rec.get("house", "?")] += 1
    print("Your examples from", train_path)

    cloud_path = find_input("cloud_train.jsonl") or download_cloud()
    if cloud_path:
        cloud = read_jsonl(cloud_path)
        picked = pick_cloud(cloud, CLOUD_CAPS, OTHER_CLOUD_CAP)
        for rec in picked:
            rows.append({"messages": rec["messages"]})
            kinds["cloud: " + rec.get("source", "?")] += 1
        print(f"Cloud examples from {cloud_path}: using {len(picked):,} of {len(cloud):,}")
    else:
        print("No cloud examples found (add the kaggle_build_dataset notebook as an input); training on train.jsonl only.")

random.Random(3407).shuffle(rows)
ROWS_PATH = os.path.join(WORK_DIR, "all_rows.jsonl")
with open(ROWS_PATH, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"\n{len(rows):,} examples:")
for k, v in sorted(kinds.items()):
    print(f"  {v:6,}  {k}")
""")

md("## 3. Train (QLoRA)")

code(r'''
TRAIN_SCRIPT = r"""
import inspect, json, os, sys, time

cfg = json.load(open(sys.argv[1]))
rank = int(os.environ.get("LOCAL_RANK", "0"))
world = int(os.environ.get("WORLD_SIZE", "1"))

import torch
import torch.distributed as dist

torch.cuda.set_device(rank)
if world > 1:
    dist.init_process_group(backend="nccl")  # the Trainer reuses this group
from datasets import Dataset
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, DataCollatorForSeq2Seq,
                          Trainer, TrainerCallback, TrainingArguments)


def say(*a):
    if rank == 0:
        print(*a, flush=True)


def supported(fn, wanted, what):
    # Library versions rename and drop settings; keep the ones this version has, and say which it lacks.
    params = inspect.signature(fn).parameters
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return wanted
    missing = [k for k in wanted if k not in params]
    if missing:
        say(f"This {what} version has no {missing}; going on without them.")
    return {k: v for k, v in wanted.items() if k in params}


import transformers, peft
say(f"torch {torch.__version__}, transformers {transformers.__version__}, peft {peft.__version__}")


tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"], use_fast=True)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token


def tokenize_rows(batch):
    # Loss only on the answer: system and user tokens get label -100.
    out = {"input_ids": [], "attention_mask": [], "labels": []}
    for msgs in batch["messages"]:
        prompt_ids = tokenizer.apply_chat_template(msgs[:-1], tokenize=True, add_generation_prompt=True)
        full_ids = tokenizer.apply_chat_template(msgs, tokenize=True, add_generation_prompt=False)
        if hasattr(prompt_ids, "keys"):  # newer versions return a dict
            prompt_ids, full_ids = prompt_ids["input_ids"], full_ids["input_ids"]
        if len(full_ids) > cfg["max_seq_len"] or full_ids[: len(prompt_ids)] != prompt_ids:
            full_ids, prompt_ids = [], []  # too long, or the prompt is not a prefix: skip it
        out["input_ids"].append(full_ids)
        out["attention_mask"].append([1] * len(full_ids))
        out["labels"].append([-100] * len(prompt_ids) + full_ids[len(prompt_ids):])
    return out


with open(cfg["rows_path"], encoding="utf-8") as f:
    all_msgs = [json.loads(line)["messages"] for line in f if line.strip()]
ds = Dataset.from_dict({"messages": all_msgs}).map(tokenize_rows, batched=True, remove_columns=["messages"])
before = len(ds)
ds = ds.filter(lambda r: len(r["input_ids"]) > 0)
n_tokens = sum(len(x) for x in ds["input_ids"])
say(f"Training on {len(ds):,} examples ({n_tokens:,} tokens) with {world} GPU(s); "
    f"dropped {before - len(ds):,} longer than {cfg['max_seq_len']} tokens")

# One GPU loads at a time: loading checks the hub kernels' signatures and writes a shared cache,
# and two processes writing it at once made the second one fail.
if world > 1 and rank != 0:
    dist.barrier()
model = AutoModelForCausalLM.from_pretrained(
    cfg["base_model"],
    quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                           bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True),
    device_map={"": rank},
)
if world > 1 and rank == 0:
    dist.barrier()
model.config.use_cache = False
# Non-reentrant checkpointing is what lets several GPUs train together.
ckpt_name = next((n for n in ("activation_checkpointing_kwargs", "gradient_checkpointing_kwargs")
                  if n in inspect.signature(prepare_model_for_kbit_training).parameters), None)
model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                        **({ckpt_name: {"use_reentrant": False}} if ckpt_name else {}))
model = get_peft_model(model, LoraConfig(
    r=16, lora_alpha=16, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
if rank == 0:
    model.print_trainable_parameters()

PER_GPU = 2
accum = max(1, cfg["seqs_per_step"] // (PER_GPU * world))
STATE = {"stopped_early": False, "t0": time.time()}


class Progress(TrainerCallback):
    # Stops every GPU at the same step once the time limit passes, and prints the pace.
    def on_train_begin(self, args, state, control, **kw):
        STATE["t0"] = time.time()

    def on_step_end(self, args, state, control, **kw):
        stop = torch.tensor([1.0 if time.time() > cfg["deadline"] else 0.0], device=f"cuda:{rank}")
        if world > 1:
            dist.all_reduce(stop, op=dist.ReduceOp.MAX)
        if stop.item() > 0 and not STATE["stopped_early"]:
            STATE["stopped_early"] = True
            control.should_training_stop = True
            say(f"Time limit reached at step {state.global_step:,} of {state.max_steps:,}; stopping and keeping what was learned.")
        step = state.global_step
        if step in (5, 25) or step % 100 == 0:
            spent = time.time() - STATE["t0"]
            per = spent / max(1, step)
            say(f"  step {step:,}/{state.max_steps:,}: {per:.1f} s per step, {spent / 3600:.2f} h so far, "
                f"about {per * (state.max_steps - step) / 3600:.2f} h to go")
        return control


wanted = dict(
    output_dir=cfg["ckpt_dir"],
    per_device_train_batch_size=PER_GPU,
    gradient_accumulation_steps=accum,
    warmup_steps=15,
    num_train_epochs=cfg["epochs"],
    max_steps=cfg["max_steps"],
    learning_rate=2e-4,
    fp16=True,
    logging_steps=25,
    optim="paged_adamw_8bit",
    lr_scheduler_type="cosine",
    save_strategy="no",
    report_to="none",
    seed=3407,
    disable_tqdm=True,
    ddp_find_unused_parameters=False if world > 1 else None,
)
# Similar lengths per batch: less padding, faster on a T4 (the setting's name changed between versions).
ta_params = inspect.signature(TrainingArguments.__init__).parameters
if "train_sampling_strategy" in ta_params:
    wanted["train_sampling_strategy"] = "group_by_length"
else:
    wanted["group_by_length"] = True
trainer = Trainer(
    model=model,
    train_dataset=ds,
    # Pads input_ids and pads labels with -100, so padding never counts toward the loss.
    data_collator=DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True, label_pad_token_id=-100),
    callbacks=[Progress()],
    args=TrainingArguments(**supported(TrainingArguments.__init__, wanted, "transformers")),
)
result = trainer.train()

if rank == 0:
    model.save_pretrained(cfg["adapter_dir"])
    tokenizer.save_pretrained(cfg["adapter_dir"])
    spent = time.time() - STATE["t0"]
    stats = {"gpus": world, "examples": len(ds), "tokens": n_tokens, "steps": trainer.state.global_step,
             "planned_steps": trainer.state.max_steps, "hours": round(spent / 3600, 2),
             "tokens_per_second": round(n_tokens * trainer.state.global_step / max(1, trainer.state.max_steps) / spent),
             "final_loss": round(result.training_loss, 4), "stopped_early": STATE["stopped_early"]}
    with open(os.path.join(cfg["adapter_dir"], "train_stats.json"), "w") as f:
        json.dump(stats, f, indent=1)
    say("Adapter saved:", json.dumps(stats))
if world > 1:
    dist.barrier()
    dist.destroy_process_group()
"""

import json, shutil, subprocess, time

SCRIPT_PATH = os.path.join(WORK_DIR, "train_lora.py")
CFG_PATH = os.path.join(WORK_DIR, "train_cfg.json")
ADAPTER_DIR = os.path.join(OUT_DIR, "cf_lora_adapter")
with open(SCRIPT_PATH, "w", encoding="utf-8") as f:
    f.write(TRAIN_SCRIPT)


def adapter_ready():
    return os.path.exists(os.path.join(ADAPTER_DIR, "adapter_config.json"))


def run(cmd, env=None):
    # Streams the training output into this cell's log.
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         env={**os.environ, **(env or {})})
    for line in p.stdout:
        print(line, end="", flush=True)
    return p.wait()


shutil.rmtree(ADAPTER_DIR, ignore_errors=True)
deadline = time.time() + (0.5 if SMOKE_TEST else TRAIN_HOURS) * 3600
cfg = {"base_model": BASE_MODEL_ID, "rows_path": ROWS_PATH, "max_seq_len": MAX_SEQ_LEN, "epochs": NUM_EPOCHS,
       "max_steps": 6 if SMOKE_TEST else -1, "seqs_per_step": SEQS_PER_STEP, "deadline": deadline,
       "adapter_dir": ADAPTER_DIR, "ckpt_dir": os.path.join(WORK_DIR, "ckpt")}
with open(CFG_PATH, "w") as f:
    json.dump(cfg, f)

if USE_BOTH_GPUS and N_GPUS >= 2:
    print("Training on 2 GPUs...")
    code = run([sys.executable, "-m", "torch.distributed.run", "--standalone", "--nproc_per_node=2",
                SCRIPT_PATH, CFG_PATH])
    if code != 0 or not adapter_ready():
        print(f"\nTraining on 2 GPUs failed (exit code {code}); trying 1 GPU.")
if not adapter_ready():
    cfg["deadline"] = max(deadline, time.time() + 3600)
    with open(CFG_PATH, "w") as f:
        json.dump(cfg, f)
    print("Training on 1 GPU...")
    code = run([sys.executable, SCRIPT_PATH, CFG_PATH], env={"CUDA_VISIBLE_DEVICES": "0"})
if not adapter_ready():
    raise SystemExit(f"Training failed (exit code {code}); see the output above.")
print("\nAdapter saved in", ADAPTER_DIR)
''')

md("## 4. Merge and export the GGUF")

code(r"""
import gc, shutil, tarfile, urllib.request, zipfile

import torch
import transformers
from packaging.version import Version
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

FP16 = {("dtype" if Version(transformers.__version__) >= Version("4.56") else "torch_dtype"): torch.float16}

MERGED_DIR = os.path.join(WORK_DIR, "merged_hf_model")
print("Merging the adapter into the full model...")
base = AutoModelForCausalLM.from_pretrained(BASE_MODEL_ID, **FP16, device_map="cuda:0",
                                            low_cpu_mem_usage=True)
merged = PeftModel.from_pretrained(base, ADAPTER_DIR).merge_and_unload()
merged.save_pretrained(MERGED_DIR, safe_serialization=True, max_shard_size="2GB")
AutoTokenizer.from_pretrained(ADAPTER_DIR).save_pretrained(MERGED_DIR)
del merged, base
gc.collect()
torch.cuda.empty_cache()

LLAMA_DIR = os.path.join(WORK_DIR, "llama.cpp")
if not os.path.exists(LLAMA_DIR):
    subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp.git", LLAMA_DIR])
F16_GGUF = os.path.join(WORK_DIR, "spark_f16.gguf")
OUT_GGUF = os.path.join(OUT_DIR, TARGET_GGUF)
print("Converting to GGUF...")
subprocess.check_call([sys.executable, os.path.join(LLAMA_DIR, "convert_hf_to_gguf.py"), MERGED_DIR,
                       "--outfile", F16_GGUF, "--outtype", "f16"])


def prebuilt_quantizer():
    # The ready-made Linux build from llama.cpp's releases.
    req = urllib.request.Request("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10",
                                 headers={"User-Agent": "content-factory-training"})
    for rel in json.loads(urllib.request.urlopen(req, timeout=20).read()):
        for asset in rel.get("assets", []):
            name = asset.get("name", "")
            if name.startswith("llama-b") and "bin-ubuntu-x64" in name and name.endswith((".tar.gz", ".zip")):
                archive = os.path.join(WORK_DIR, name)
                urllib.request.urlretrieve(asset["browser_download_url"], archive)
                dest = os.path.join(WORK_DIR, "llama_bin")
                if name.endswith(".zip"):
                    zipfile.ZipFile(archive).extractall(dest)
                else:
                    with tarfile.open(archive, "r:gz") as tf:
                        tf.extractall(dest)
                for root, _, names in os.walk(dest):
                    if "llama-quantize" in names:
                        return os.path.join(root, "llama-quantize")
                return None
    return None


def built_quantizer():
    # Builds just the quantizer from the llama.cpp source (a few minutes, CPU only).
    build = os.path.join(LLAMA_DIR, "build")
    subprocess.check_call(["cmake", "-S", LLAMA_DIR, "-B", build, "-DGGML_CUDA=OFF", "-DLLAMA_CURL=OFF",
                           "-DCMAKE_BUILD_TYPE=Release"])
    subprocess.check_call(["cmake", "--build", build, "--target", "llama-quantize", "-j", str(os.cpu_count() or 2)])
    hits = glob.glob(os.path.join(build, "**", "llama-quantize"), recursive=True)
    return hits[0] if hits else None


quantized = False
for how, find in (("ready-made", prebuilt_quantizer), ("built from source", built_quantizer)):
    try:
        quant = find()
        if not quant:
            continue
        os.chmod(quant, 0o755)
        env = {**os.environ, "LD_LIBRARY_PATH": os.path.dirname(quant) + ":" + os.environ.get("LD_LIBRARY_PATH", "")}
        subprocess.check_call([quant, F16_GGUF, OUT_GGUF, "Q4_K_M"], env=env)
        quantized = True
        print(f"Quantized to Q4_K_M with the {how} quantizer")
        break
    except Exception as e:
        print(f"The {how} quantizer did not work: {str(e)[:200]}")
if not quantized:
    # Still a working model, just larger (about 3.3 GB) and a little slower.
    print("WARNING: falling back to Q8_0. The file keeps the name the app expects.")
    subprocess.check_call([sys.executable, os.path.join(LLAMA_DIR, "convert_hf_to_gguf.py"), MERGED_DIR,
                           "--outfile", OUT_GGUF, "--outtype", "q8_0"])
os.remove(F16_GGUF)
shutil.rmtree(MERGED_DIR, ignore_errors=True)

size_gb = os.path.getsize(OUT_GGUF) / 1024 ** 3
stats_path = os.path.join(ADAPTER_DIR, "train_stats.json")
if os.path.exists(stats_path):
    print("Training:", open(stats_path).read())
if SMOKE_TEST:
    os.remove(OUT_GGUF)
    print(f"\nSmoke test passed: trained, merged and exported a {size_gb:.2f} GB GGUF (deleted; it learned nothing).")
else:
    print(f"\nDone: {OUT_GGUF} ({size_gb:.2f} GB)")
    print(r"Put it at C:\models\Spark-X2.5-4B-Q4_K_M.gguf on the laptop (score the old one first with eval_model.py --label base).")
""")

md("## 5. Quick score: plain Qwen vs the tuned model")

code(r"""
import time


def generate_answers(model, tok, conversations, batch=16, max_new_tokens=1536):
    # Greedy answers, shortest prompts batched together.
    out = [""] * len(conversations)
    order = sorted(range(len(conversations)), key=lambda i: len(json.dumps(conversations[i])))
    for s in range(0, len(order), batch):
        idx = order[s:s + batch]
        prompts = [tok.apply_chat_template(conversations[i], tokenize=False, add_generation_prompt=True) for i in idx]
        enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        with torch.no_grad():
            gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        for k, i in enumerate(idx):
            out[i] = tok.decode(gen[k, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    return out


def quick_score(items):
    repo = os.path.join(WORK_DIR, "repo")
    if not os.path.exists(repo):
        subprocess.check_call(["git", "clone", "--depth", "1", "-b", REPO_BRANCH, REPO_URL, repo])
    sys.path[:0] = [repo, os.path.join(repo, "scripts")]
    import eval_model as em  # the laptop's checks, so the numbers mean the same thing

    tok = AutoTokenizer.from_pretrained(ADAPTER_DIR)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    report = {}
    for label in ("plain", "tuned"):
        t0 = time.time()
        model = AutoModelForCausalLM.from_pretrained(BASE_MODEL_ID, **FP16, device_map="cuda:0")
        if label == "tuned":
            model = PeftModel.from_pretrained(model, ADAPTER_DIR).merge_and_unload()
        model.eval()
        answers = generate_answers(model, tok, [it["messages"][:-1] for it in items])
        results = []
        for it, ans in zip(items, answers):
            checks = em.score(it["messages"][-1]["content"], ans)
            results.append({"house": it.get("house", "?"), "checks": checks,
                            "score": round(sum(checks.values()) / len(checks), 3), "answer": ans})
        report[label] = {"summary": em.summarise(results), "results": results}
        em.print_summary(f"{label} ({(time.time() - t0) / 60:.0f} min)", report[label]["summary"])
        del model
        gc.collect()
        torch.cuda.empty_cache()

    a, b = report["plain"]["summary"], report["tuned"]["summary"]
    print(f"\n{'':36} {'plain':>8} {'tuned':>8}")
    names = [("score", a["score"], b["score"])]
    names += [(k, a["checks"].get(k), b["checks"].get(k)) for k in sorted(set(a["checks"]) | set(b["checks"]))]
    names += [(k, a["houses"].get(k), b["houses"].get(k)) for k in sorted(set(a["houses"]) | set(b["houses"]))]
    for name, x, y in names:
        print(f"{name:36} {str(x):>8} {str(y):>8}")
    with open(os.path.join(OUT_DIR, "quick_score.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    tuned = report["tuned"]["results"]
    for r in tuned[:2]:
        print("-" * 60, "\n", r["house"], "score", r["score"], "\n", r["answer"][:700])


if QUICK_SCORE:
    eval_items = smoke_rows(8) if SMOKE_TEST else (read_jsonl(find_input("eval_set.jsonl"))
                                                   if find_input("eval_set.jsonl") else None)
    if eval_items and not SMOKE_TEST and find_input("copilot_eval.jsonl"):
        # Copilot chats the builder kept apart (never trained on), scored as HOUSE_5.
        eval_items += read_jsonl(find_input("copilot_eval.jsonl"))[:60]
    if not eval_items:
        print("No eval_set.jsonl attached, so no quick score. On the laptop: python scripts/eval_model.py --label tuned")
    else:
        try:
            quick_score(eval_items)
        except Exception as e:
            print("Quick score failed (the exported model is not affected):", repr(e)[:400])
""")

md("## 6. Download (Colab)")

code(r"""
if ON_COLAB and not SMOKE_TEST:
    from google.colab import files
    files.download(OUT_GGUF)
elif ON_KAGGLE and not SMOKE_TEST:
    print("Download", TARGET_GGUF, "from this notebook's Output tab.")
""")


nb = {"cells": cells,
      "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}, "accelerator": "GPU"},
      "nbformat": 4, "nbformat_minor": 5}
with open(out, "w", encoding="utf-8") as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)
print("wrote", out, len(cells), "cells")
