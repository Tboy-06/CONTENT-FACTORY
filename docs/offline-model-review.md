# Offline model review: what was good, what was wrong, what to do next

December 2026. Based on your conversations with Gemini (Antigravity), the master plan
(`D:\CONTENT_FACTORY_MASTER.md`), the training data in `C:\cf_training\dataset.jsonl`, and the
current code.

## The goal

A budget editor that does ordinary editing properly, without you having to fix everything:
write the script, place the voiceover, know where and when to cut, find the right images and
put them in the right places. It doesn't need to be a senior editor, just consistent and sensible.

## Who actually makes each decision today

This matters more than anything else in this review. Several of the "editing" decisions are
not made by any model at all.

| Editing decision | Who decides today | Problem |
|---|---|---|
| Script (what is said) | Cloud model first (Gemini, then OpenRouter); Spark only when offline | Fine |
| Voiceover | Edge-TTS online, Kokoro offline | Fine. Edge-TTS also returns the exact time of every word |
| **Where cuts land** | **Code splits each sentence's time evenly between its beats** (`audio_subs.py:776`) | Ignores the word timings it already has, so cuts can land mid-word |
| **How long each shot lasts** | **A fixed curve by position**: early shots 2s, middle 1.4s, late 0.9s (`planner.py:723`) | Same rhythm for every video, whatever is being said |
| Which image | The model writes one long "cinematic 35mm…" prompt, used both to *search* Wikimedia/Pexels and to *generate* with Pollinations | A cinematic prompt is a poor search query, so archive searches find little and the app falls back to generated pictures |
| Music and sound effects | Code rules | Fine as a base |

So even a perfectly trained model can't fix the "random" cuts today: the code overwrites its
timing. **The fastest improvement is in code, not training.**

## Your conversations with Gemini: what was right

- **Reflexion plus the vault.** Logging mistakes and corrections into `director_vault/mistakes/`
  and feeding them into the next prompt is the right design. It learns instantly, with no training.
- **Replacing the 1 GB Ollama install with the small `llama-server.exe`,** sleeping it when idle
  and unloading it before FFmpeg renders. Right call for a 16 GB laptop with no GPU.
- **Removing the movie-review and general Q&A datasets** (`imdb`, `rotten_tomatoes`, `dolly-15k`).
  Gemini was right that they teach nothing about editing.
- **"An LLM is only the screenwriter."** Correct: the look of the video comes from the renderer,
  voice, music and footage, not the text model. The later work on Kokoro, captions, transitions
  and mastering followed from this.
- **Gemini's warning that 2 million rows would use gigabytes with little gain beyond about
  50,000 good examples.** Correct, but the target was then set to 2 million anyway.
- **Cloud first, offline as backup.** Sensible for a free setup: the free cloud models are far
  stronger than any model this laptop can run.
- **The storyboard approval gate** from the master plan. It's now also the best source of
  training data (see below).

## What was wrong or never happened

1. **"Spark has a 1-million-token context window"** is false. Spark is a fine-tune of
   Qwen2.5-3B, which supports about 32,000 tokens, and the app runs it at 8,192 (`brain.py:171`).
   The "in-context memory pipeline" plan built on this claim can't work as described.
2. **`brain_2m.db`, the "SQLite index of millions of examples feeding Spark's prompt",** does
   not exist. The vault search reads the `director_vault` notes plus only the last ~350 rows of
   `dataset.jsonl` (`vault_graph.py:344`).
3. **The name "Spark-X2.5-4B" is misleading.** It is a 3B model (Qwen2.5-3B-Instruct) trained
   with our notebook, not a 4B model.
4. **The harvester replaced the bad datasets with other non-editing ones.** Of 13,520 rows:

   | Rows | What they really are | Useful for editing? |
   |---|---|---|
   | 3,357 | From real YouTube videos (captions + metadata) | Partly: the editing parts are templates (see 5) |
   | 3,276 | Children's bedtime stories turned into "hooks" | No |
   | 2,059 | Copies of about 31 logged mistakes | A little, but massively over-repeated |
   | 1,176 | General questions ("Give three tips for staying healthy") paired with Copilot editing actions | **Harmful**: teaches it to answer unrelated questions with edit commands |
   | 63 | Reddit writing prompts turned into beat sheets | Weak |
   | ~3,600 | Mixed, older formats | Mixed |

5. **The "editing rules learned from CapCut and Premiere tutorials" are hard-coded.** 242 rows
   claim to summarise real editing tutorials, but together they contain only **7 different rules**,
   written into `dataset_collector.py` (line 1502). The model learned the harvester's
   templates, not the tutorials.
6. **"All 3 brains are learning."** Only the vault and Reflexion learn as you work. Spark learns
   only when it's retrained on Colab. The cloud models never learn from you; they only see what the
   vault puts in their prompt.
7. **Word-level alignment.** The plan said Faster-Whisper would align words; in practice Kokoro's
   word times are estimated by dividing the sentence evenly (`audio_subs.py:135`), and the cut
   placement doesn't use word times at all, even Edge-TTS's exact ones.
8. **Training settings.** The Colab run covered about 22% of the data (300 steps), and a quarter
   of the answers were saved as text the app can't read as JSON. *Fixed on 9 December
   (commit `9f9fd1d`).*

## A better plan, in order

### 1. Fix cutting in code (free, immediate, no training)
- Place cuts on word boundaries and pauses, using the word times Edge-TTS already returns
  (and Whisper timings for Kokoro instead of the even split).
- Split each sentence at natural phrase breaks (commas, "but", "and then") rather than into equal parts.
- Let shot length follow the speech: a long pause holds the shot, a fast list cuts on each item.
- Keep the act curve only as a soft preference, not a hard override.

This alone gives "knows when to cut" for every engine, cloud or offline.

### 2. Split "find an image" from "generate an image"
Have the plan give each beat two fields:
- **`search_query`**: short and concrete, e.g. `Glomar Explorer 1974`, for Wikimedia, Pexels and archives;
- **`generate_prompt`**: the cinematic description, used only when the search finds nothing suitable.

Factual topics then get real photos first, which also makes videos look less AI-generated.

### 3. Give the small model a narrow job
The offline model should only decide what needs judgement:
- the script sentences;
- for each beat: shot type, `search_query`, the emphasis word, and a one-line reason.

Timing, durations, JSON shape and sound placement are measured or enforced by code. Run
llama-server with a JSON schema so it cannot output a broken plan. A 3B model does this
reliably; it does not do "everything" reliably.

### 4. Rebuild the training data around real editing
- **Remove:** the children's stories, the general-question/Copilot pairs, the duplicate
  mistake logs and the template "rules".
- **Add, best first:**
  1. your Review approvals, edits and rejections (recording since commit `f02cc6c`);
  2. real cuts from good videos: cut times lined up with the words being spoken, shot type and reason;
  3. plans written by a strong cloud model using the app's real prompts, kept only if they pass the scorer.
- **Aim for 5,000 to 10,000 good examples.** Stop the 2-million target.

### 5. Measure understanding, not just format
Keep `scripts/eval_model.py` for format. Add a real-cut score: give the model a real video's
narration and check how close its cuts land to where the real editor cut. That tells you whether
training helped.

### 6. Keep what works
The vault and Reflexion, the review recorder, llama-server with the RAM guard, the approval gate,
and cloud-first routing.

## Notes
- YouTube's terms don't allow automated downloading. Learning editing patterns for your own use
  is low risk; don't redistribute the data, and check the rules if you ever sell the model.
- Free cloud quotas limit how fast steps 4.2 and 4.3 can run. Steps 1–3 cost nothing.
