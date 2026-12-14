# Overnight work log

Running list of changes made while working on my own, with the reason for each.
Newest at the bottom. Every item is committed and pushed to `fix/review-bugs`.

## 1. Cuts land on word boundaries (commit d26336a)
- **What:** shot changes are placed in the gaps between spoken words, preferring pauses,
  punctuation and turn words, avoiding cuts right after "of/the/to".
- **Why:** each sentence used to be split evenly between its shots, so 6 of 8 cuts on a real
  script landed inside a word. Now 0 of 8.

## 2. Real images found with real search queries
- **What:** every image shot gets a short `search_query` (names, places, years, objects),
  separate from the long cinematic prompt used only to generate pictures.
  - Named subjects try a real Wikimedia Commons photo first, generic ones try Pexels stock
    footage first; a picture is generated only if neither finds anything.
  - Shots sharing a subject, and re-rolls, take the next search result (`search_variant`),
    so the same photo isn't repeated.
  - A Wikimedia search that finds nothing retries with fewer words.
  - The planner is told to write `search_query`, and its example prompt now has a subject
    (it used to be only camera words, which models copied).
  - Fixed: the hero shot searched stock footage with the literal words "Cinematic 35mm
    anamorphic film shot".
- **Why:** searches used the cinematic prompt, which often had no subject left after removing
  camera words, so the app fell back to AI-generated pictures. On job 8's script, real photos
  found went from 0 to 7 of 8; job 9 went from junk queries to four different real photos.
- **Also:** the render cache key now includes the search fields, so a different search can't
  reuse an old cached shot.

## 3. Junk removed from the training data
- **What:** `scripts/prepare_training_set.py` now drops harvested rows that teach nothing
  about editing, with a count per reason:
  - children's-story prompts turned into "hooks" (3,141),
  - general questions paired with Copilot edit actions (1,136); real edit requests are kept,
  - Reddit writing prompts turned into beat sheets (3,037),
  - "editing rules" made of the harvester's 7 hard-coded sentences (242).
- **Result:** 3,758 training examples and 167 test examples, down from 11,000+.
  The raw `dataset.jsonl` is untouched; only `train.jsonl` and `eval_set.jsonl` are rebuilt.
- **Why:** the review found ~75% of the data wasn't about editing, and some of it actively
  taught wrong behaviour. A smaller clean set trains a better model, and faster
  (Colab estimate updated to 10–20 minutes).

## 4. Harvester stops collecting junk
- **What:** in `scripts/dataset_collector.py` the Hugging Face text streams (writing prompts,
  children's stories, Alpaca) are off unless `CF_HARVEST_HF_STREAMS=1`.
- **Why:** they produced most of the junk in item 3, which the prep script now throws away
  anyway; collecting it wasted time, API calls and disk.
- **Note:** the harvester currently running is an older, separate copy at
  `C:\cf_training\dataset_collector.py`. It keeps running unchanged; restart it from the repo
  copy to pick this up.

## 5. Local model can only answer in the right shape
- **What:** new `backend/engine/plan_schema.py` describes a plan: sentences with text, 1–3
  shots each, shot types from the list the renderer knows, a search query and visual prompt
  on every shot. llama-server turns it into a grammar, so the local model *cannot* write
  anything else. If a server rejects the schema, the request retries in plain JSON mode.
  Cloud answers are checked against the same rules and problems are logged.
- **Tested live** with the real local model on "Project Azorian": before, 1 sentence and no
  search queries; after, 4 valid sentences with a search query on every shot.
- **Bug fixed:** offline mode cut every request off at 120 seconds (95 per call), but a full
  plan takes about 150 seconds on this PC, so offline planning *always* fell back to the
  template script. The offline limit is now 330 seconds (`CF_OFFLINE_BRAIN_DEADLINE`).
- **Why:** the review's step 3 — give the small model a narrow job with a fixed answer shape
  instead of hoping it writes valid JSON.

## 6. Local fallback gets its own time when the cloud fails
- **What:** in auto mode, cloud engines (Gemini, OpenRouter, Pollinations) keep their 45s
  limit; if they all fail and the local model is running, it now gets its own 330s instead of
  whatever was left of the 45s.
- **Why:** the local model was effectively never able to finish a plan as a fallback, so a
  cloud outage meant the generic template script even with a working local model.

## 7. Real word timings for the offline Kokoro voice
- **What:** new `backend/engine/word_timing.py`. Kokoro returns only audio, so word times
  were spread evenly. Now the audio's real pauses are found and matched to the commas and
  full stops in the sentence, and each phrase's words share its time by syllable count
  (acronyms like "CIA" count as spelled out). Leading silence is skipped.
- **Measured on real Kokoro audio:** the words after each comma used to be placed over a
  second early (0.91s and 4.11s); now they land where speech actually resumes (1.94s and
  5.46s).
- **Why:** captions and the new word-boundary cuts (item 1) both depend on word times. With
  Edge-TTS they were right; with the offline voice they were guesses.

## 8. Better stock clip choice from Pexels
- **What:** `choose_pexels_file` picks clips at least as long as the shot first (a shorter
  clip ended early and left a gap), then the smallest file that still fills a 1080p frame in
  the right orientation, instead of whichever file Pexels listed first (sometimes 360p,
  sometimes a 4K download several times bigger than needed).
- **Checked live:** two different clips for the same query (pick 0 and 1), 1–2 MB each.

## 9. Model scorer checks shot types
- **What:** `scripts/eval_model.py` gains a `beat_types` check: every shot in an answer must
  be a kind the renderer can draw (from the same list as the schema in item 5).
- **Why:** a model that invents shot types produces videos with missing pictures; the
  scorer only checked JSON shape, count and timing before.

## 10. Shot cache can't fill the disk
- **What:** the shared cache of rendered shots (`C:\cf_training\temp\beat_cache`) is capped
  at 1 GB (`CF_BEAT_CACHE_MAX_MB`); the least recently used shots are deleted first, and a
  cache hit counts as a use.
- **Why:** C: is 94% full and the cache only ever grew. It is small today (15 MB), so this
  is prevention, in the spirit of AGENTS.md's "never accumulate temp video".

## 11. Backup script narrates real facts
- **What:** when no AI model answers, the template script used to say things like "The
  documented history behind X reveals a critical investigative timeline" for most of the
  video. Now the middle sentences are replaced with real sentences from Wikipedia (the hook
  and closing line stay):
  - the research step reads ~3,000 characters of the article instead of only the short
    summary paragraph (`researcher.py`);
  - `fact_sentences` removes parentheses, keeps "U.S."/"Dr." inside sentences, splits
    over-long sentences at "; " or ", and", and skips cut-off sentences and ones that begin
    with an unclear "They/He/She".
- **Checked live:** "Project Azorian" and "Great Molasses Flood" now narrate 6 real facts each
  (K-129, 1968, the North End tank, 35 mph wave...).
- **Bonus:** the narration now names real people, places and years, so the photo search from
  item 2 finds real pictures ("Boston's North End Purity", "Soviet Union K-129").
  Money and units ("US$800", "KM") are no longer used as search words.

## 12. "Photo search" on the Review screen
- **What:** each picture shot on the Review screen has a **Photo search** field under the
  visual prompt. Type a few words ("Glomar Explorer 1974") and press Re-roll: the shot
  searches real photos/footage for exactly that. Re-rolling without changing anything now
  moves to the *next* search result instead of showing the same picture again. Text-card
  shots (titles, dossiers, maps) don't show the field.
- **Also fixed:** the Review screen showed a shot's old `prompt` field, which plans made with
  the new schema don't have; it now shows `visual_prompt` first.
- **Checked:** in the browser on job 9; TypeScript check passes.
- **Why:** you can now steer the real-photo search directly, and every re-roll and search
  edit is recorded as training feedback (item from the earlier session).

## 13. Training data built in the cloud
- **What:** `scripts/kaggle_build_dataset.ipynb` runs on Kaggle's free GPUs and builds a
  private Hugging Face dataset of examples that teach how videos are made, not one format:
  - House 1: real documentary cold opens (YouTube-Commons transcripts, CC-BY, link kept);
  - House 2: how real videos split into scenes, moods and storylines (FineVideo labels);
  - House 3: full shot plans in the app's exact format, written by an open teacher model
    (Qwen2.5-14B, Apache-2.0) from real documentary narration and checked against the plan
    schema; plus "the photo search found nothing, what else?" answers, so the modules can
    ask the brain when stuck;
  - House 4: what the editor did in each real scene, and what to trim (FineVideo labels).
  The Colab notebook takes `HF_CLOUD_DATASET` and mixes up to 6,000 of these with `train.jsonl`.
- **Code:** converters are in `scripts/cloud_dataset.py` (tested offline in
  `tests/test_cloud_dataset.py`). The planner's instructions moved to `plan_schema.py` so the
  teacher gets exactly the rules the app uses.
- **First Kaggle run (10 Dec 2026):** read 2.2 million transcripts and saved 614 cold opens
  to the private dataset `Aremu06/cf-training-cloud`. FineVideo was skipped (its terms were not
  yet accepted). The teacher on one T4 was slow: about 64 plans every 40 minutes, and only
  55% passed the rules.
- **Faster second version:** the teacher now runs as a local server split over both T4s
  (falling back to one GPU if that will not start), answers about 48 requests at once, and its
  answers are locked to the plan schema, so it cannot return broken or incomplete JSON. Each run
  keeps the examples already in the dataset, skips topics that already have a plan, prints
  why plans were rejected, and uploads after every chunk.
- **Not yet checked:** FineVideo's label field names come from its documentation; the
  notebook prints them and skips that part if they differ.
- **Why:** nothing downloads to the nearly full laptop drives, it runs while the laptop is
  off, and the brain learns several skills of editing instead of only filling in a format.

## 14. One harvester copy, with its safety checks
- **What:** the background harvester ran from an old copy in `C:\cf_training` that still
  pulled unrelated text (children's stories, "summarize this in a tweet"), while the fixed copy
  in `scripts/` had lost two safety checks the old one had. The project copy now has both:
  it pauses while the Studio renders, and stops at 180 MB of `dataset.jsonl`
  (`CF_MAX_DATASET_MB` changes it).
- **How it runs now:** `C:\cf_training\dataset_collector.py` is a small launcher that runs
  `scripts/dataset_collector.py`, so the startup script (`launch_harvester.vbs`) keeps working
  and there is only one copy to update. The old copy is kept as `dataset_collector.dec2.py.bak`.
- **Better than before:** the render pause checks whether the rendering process is still
  alive instead of deleting the Studio's render lock after 15 minutes.
- **Tests:** `tests/test_harvester_guards.py` (uses a temp folder, never the real C:\cf_training).

## 15. Fewer teacher plans thrown away; training moves to Kaggle
- **Plans:** in the two-GPU run, 52% of the teacher's plans were thrown away because one photo
  shot had an empty search. That shot is now dropped and the plan kept (unless it was the opening
  hook or the sentence's only shot), and the teacher is asked for a format that requires the
  search. The next run kept 383 of its first 384 plans.
- **Training notebook:** `scripts/colab_finetune_spark_4b_gguf.ipynb` now runs on Kaggle as well
  as Colab. On Kaggle it runs in the background (up to 12 hours, the laptop can sleep), trains on
  both T4s (falling back to one), stops by itself after `TRAIN_HOURS` and still exports the GGUF,
  and reads the cloud examples straight from the `kaggle_build_dataset` notebook's output.
- **Which cloud examples:** a cap per kind (4,000 shot plans, 1,500 search rescues, 1,500 cold
  opens) instead of 6,000 at random, so the shot plans are not the ones left out.
- **Why not Colab:** about 10 million tokens is several hours on one T4. Colab stops when the
  browser closes and saved nothing until the end, so a restart lost the whole run.
- **Tests:** `tests/test_finetune_notebook.py` (cells parse; user rows kept; caps per kind;
  the raw dataset is refused; the smoke test needs no files; unsupported settings are skipped).
- **Smoke tests on Kaggle** (`SMOKE_TEST = True`, 64 built-in examples, about 10 minutes each):
  1. failed at once: transformers 5.27 (what the notebook installs) renamed `group_by_length`
     and `torch_dtype`. The old Colab notebook used both, so it was broken too. Fixed.
  2. passed end to end (train, merge, 1.80 GB Q4_K_M GGUF, quick score), but on one GPU: both
     processes loaded the model at once and clashed over the hub-kernel signature cache. Fixed by
     loading on one GPU after the other.
  3. trained on both GPUs: 895 tokens per second against 510 on one, so the full set
     (about 8 million tokens) takes roughly 2.5 hours.

## 16. Copilot chat: real examples, honest instructions, no junk few-shots
The copilot (HOUSE 5, turning chat requests into edit actions) had only 66 training examples,
and the inventory of the training data turned up three problems in how it is prompted:
- **Junk few-shot examples:** the vault fed the copilot "examples" from the raw harvest, such as
  a rectangle-area math answer turned into edit commands. These are the rows the training set
  already throws away. The vault now skips them too; the filter lives in
  `backend/engine/training_filters.py`, shared with `prepare_training_set.py`.
- **Wrong options:** the instructions offered a beat type the renderer does not have
  (`forensic_doc`), left out four real ones, three of the six grades, `hit.wav`, one motion card
  template and the `recut_genre` action the app does run. They are now built from the renderer's
  own lists (`backend/engine/copilot_prompt.py`, with `MOTION_TEMPLATES` in `plan_schema.py`).
- **Blind timeline:** the copilot saw beat types but not what the narrator says, so "the beat
  about the submarine" could not work. The timeline now lists each sentence once with its beats,
  showing only the fields each beat uses (it also fits the 2,048-token training length).
- **Answer format:** the local brain gets the copilot's answer schema, narrowed to the open job:
  timeline edits only with a timeline (and only on beats it has), video edits only with an
  uploaded video, shorts only with a video or a YouTube link. Before narrowing, the local brain
  answered "make beat 3 hit harder" with a video edit when no video was open; after, it turned
  Beat 3 into a red slam word card. Answers the app cannot carry out are logged, and chatter
  around the JSON no longer makes the whole answer fail. Each answer still takes about 3.5
  minutes on the laptop's CPU with the full instructions.
- **Teacher examples:** `kaggle_build_dataset` has a copilot stage (`STAGES = {"copilot"}` runs
  only that). From each of the teacher's shot plans it makes a timeline (sometimes an uploaded
  video), has the teacher write 6 requests a creator might type, and answers each under the app's
  exact instructions. Answers are kept only if the app can carry them out and they do what was
  asked: right beat number, no actions for questions or off-topic chat, nothing that needs a
  missing timeline or video. About 1 in 20 is kept apart in `copilot_eval.jsonl`; the training
  notebook adds those to its before/after score, and `eval_model.py` checks the actions match.
- **Notebook sources:** the generators of both notebooks now live in
  `scripts/notebook_sources/`; a test fails if a committed notebook differs from what they write.

## 17. Dataset version 5, and hooks that greet
Version 5 of `kaggle_build_dataset` ran for 7.6 hours and saved 7,319 examples: 1,973 cold
opens, 3,429 shot plans (2,876 of 2,880 teacher plans passed) and 1,917 search rescues. Two of
its three printed samples opened with a greeting ("Welcome to Sandwiches of History. Today...",
"Hey dolls, today we're opening..."), which would teach the hook writer the opposite of its
job. Openings like these are now refused when the cloud examples are made, and the training
notebook leaves out the ones already in the dataset (it prints how many).

## 18. The first full training run, and the new brain swapped in
- **Run:** `cf_train_brain` version 4 on Kaggle's two T4s trained for 2.5 hours on 9,556
  examples (3,660 of yours, 6,010 written by the teacher), 8.1 million tokens. It exported
  `Spark-X2.5-4B-Q4_K_M.gguf` (1.93 GB).
- **Kaggle's quick score** (167 test items, plain Qwen to trained): 0.594 to 0.923; valid JSON
  0.53 to 0.89, right fields 0.0 to 0.88, right copilot actions 0.0 to 0.83.
- **Against the old brain on the laptop** (40 items): 0.912 to 0.935, no failed answers (2
  before), 1.8 minutes per answer instead of 2.2. On the 22 items with a real reference answer
  (see item 19) it is 0.970 to 0.991.
- The new file replaced the old one at `C:\models\Spark-X2.5-4B-Q4_K_M.gguf`, so the server,
  pipeline and Settings page use it with no setting changed. The old file was deleted to free
  1.9 GB, once nothing used it.

## 19. Clean-up pass (12 to 13 Dec)
- **Security:** each backend start printed the Telegram bot token in the log (httpx logs request
  URLs and Telegram puts the token in the URL). `backend/log_redact.py` hides bot tokens,
  `?key=` values and Bearer tokens in the server and CLI logs.
- **Tests used the real folders:** every test run rendered into the real shot cache, left a test
  job and an export zip, and put an 8 KB fake clip into the real AI clip cache (35 had built
  up). `tests/conftest.py` now points `CF_STORAGE_ROOT` at a temp folder that is removed
  afterwards; the leftovers were deleted.
- **Silent sounds:** the planner and the brain's list offered `hit.wav` and `pop.wav`, which
  were never in `assets/sfx`, while `riser.wav` (which is) was missing. The list now matches the
  files, old names map to the nearest real sound (`sfx_file` in `plan_schema.py`), and the
  per-shot sound path no longer depends on the folder the server was started from.
- **Template data out of training:** two more kinds of harvested rows were filled from a fixed
  template, not from the video: 794 sound-and-cut "scene sheets" (shot types, grades and sounds
  in a rotation, including the non-existent `forensic_doc`) and 1,081 "visual rhythm" sheets (7
  hard-coded rules, about 23 cuts a minute for almost every video). Training leaves them out
  (`train.jsonl`: 1,967 rows) and the test set dropped the 71 items whose answer was such a
  template. `eval_model.py --compare` scores two runs on the items both answered. The brain's
  apparent drop in scene counts came only from those template items.
- **Honest numbers on the Training page:** besides the 13,399 rows harvested it shows the 3,239
  that training can use, per skill.
- **Harvester stuck for hours:** since 20:50 YouTube has answered subtitle downloads with HTTP 429
  after a request or two. The harvester paused 15 minutes, was refused again, and repeated that
  without adding anything, while the page said "Collecting". Now each pause that ends in more
  refusals doubles (15, 30, 60, 120 minutes), output goes to `C:\cf_training\harvester.log`
  when it runs without a console (newest 2 MB plus one older file), and the page says "Running,
  but nothing new for ...". These take effect when the harvester is restarted.
- **State saves:** a failed save of `harvest_state.json` left its temp file behind; saves now
  retry briefly when Windows has the file open and always remove the temp file.
- **Pasted scripts:** shots for a pasted script were picked by rotation (a stat counter for a
  sentence with no figure, `slow_zoom_in` which the renderer does not know). Now a quote gets a
  quote box, a figure a stat counter showing that figure, a sequence a stepper, a list of three a
  3-item list, anything else one slammed key word; camera moves and sounds follow the sentence.
- **Studio:** thumbnails are requested only when they exist (404s on every refresh before), an
  unknown address shows "Page not found" instead of a blank page, and the New video button
  stays on one line.

## 20. Review of items 18-19 (13 Dec)
A bug review of the 12-13 Dec changes found 8 problems; all are fixed, each with a test.
- **Pasted-script cards** (checked on real sentences): step cards showed a dash on every
  step; quote cards showed three key words as the quote; "Years later, the files were found
  and burned" became a 3-item list; "The report, released in 2019, said 40% ..." became a
  quote card reading "THE REPORT"; "K-129" counted as the statistic 129.
- **Smaller:** the harvester log stays open if rotating it fails, tracebacks in the server
  log are redacted like messages, and `eval_model.py --compare` says when two runs share no
  test items.
- The harvester was restarted on 13 Dec and runs the new code: it writes
  `C:\cf_training\harvester.log` and used the longer YouTube pause at 21:01.

## 21. Assistants can make videos with the studio (13-15 Dec)
- **What:** `backend/mcp_server.py` is an MCP server, so Antigravity, Claude Code or the Claude
  app can start a video (topic and optional script), follow it, change a shot's photo search,
  put a picture from the web or the computer into a shot, rewrite a line, change the narrator,
  render the full video from a reviewed sample, and export it. It calls the same web API as the
  studio's pages. It cannot post or delete. Setup: [mcp-server.md](mcp-server.md).
- **Package:** `mcp` 1.x. Version 2 needs starlette 1.x, which the studio's FastAPI 0.115 cannot
  use (installing it broke that pin; it was put back).
- **Found while testing it on real videos:**
  - pasted-script photo shots searched for the style's wording ("editorial language adapted
    dynamically subject") when a line named nothing, so they got unrelated stock footage. They now
    search the line's names and years, else the video's topic, a different result per shot;
  - a new voiceover (the studio's button, and the new "rewrite a line" tool) re-rolled every shot:
    text cards became photos, every photo moved to the next search result and uploaded pictures were
    dropped. Re-voicing now only re-cuts each shot to its new length;
  - after a new voiceover the video kept the old shot lengths, because the plan keeps two copies
    of each shot and the new timings reached only one (17.2 s of video against 18.1 s of voice).
    Both copies now get the new lengths (checked: 18.90 s of video, 18.89 s of voice);
  - stat cards for pasted scripts showed "800" for "800 million dollars"; they now show
    "$800 MILLION".
- **Checked live** on a new sample: changed a shot's search, put a Wikimedia photo of the Glomar
  Explorer into shot 6 and rewrote two lines through the MCP server. The cards stayed cards, the
  photo stayed, and the picture matched the voice.

## Verified end to end
Rendered four real shots with the new code (hero, archive photo, stock clip, 16:9 b-roll):
all at the right size and length, and the frames show the right subjects (the actual Glomar
Explorer, a Soviet submarine, night ocean footage).
