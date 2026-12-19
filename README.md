# Sensor Roll-up

## Background
A city has **60 temperature sensors**. Every reading they send is appended to one CSV file.
Each night a script, [`rollup.py`](rollup.py), turns that file into an hourly summary.

The script is **correct**, and it was fine while the files were small. The files are now millions of rows, and
the script **loads everything into memory**, so the small server it runs on kills it.

Your job: **rewrite `rollup.py` so that it gives exactly the same output, but its memory use stays small
however big the file is.**

## What you get

| file | what it is |
|---|---|
| [`rollup.py`](rollup.py) | the current script. Read it carefully: it is the definition of the correct output |
| [`sensors.csv`](sensors.csv) | the 60 sensors: `sensor_id, site, unit` (`C` or `F`) |
| [`sample/readings_small.csv`](sample/readings_small.csv) | 5,000 readings, to try things quickly |
| [`make_data.py`](make_data.py) | makes a readings file of any size, e.g. `python make_data.py readings_big.csv --rows 3000000` |

A readings file has the columns `reading_id, sensor_id, ts, value`.

**Known facts about the readings file:**
- Rows are in the order they **arrived**. That is roughly, but not exactly, the order of `ts`.
- Sensors sometimes send a reading twice. The copy has the same `reading_id`, and it always arrives
  **within the next 1,000 lines** after the first one. A `reading_id` is never reused after that.
- Some rows are broken, and some come from sensors that are not in `sensors.csv`. The current script
  already shows what to do with them.
- `sensors.csv` is small and stays small.

Try it:
```bash
python rollup.py sample/readings_small.csv --out output/
python make_data.py readings_big.csv --rows 3000000
python rollup.py readings_big.csv --out output_big/        # watch the memory
```

---

## What to build

### Required interface (must match exactly)
We check every submission **automatically**:
- `rollup.py` sits at the **root** of your repo and runs as `python rollup.py <readings.csv> --out <folder>`.
- It reads `sensors.csv` from the folder the script is in, as it does now.
- It writes the same three files as now, with the same names, columns and number formats:
  `hourly.csv`, `top10.csv` and `summary.json`.
- For **any** readings file, the output must be the same as what the current script would produce
  if it had enough memory.

### Requirements
1. **Memory budget:** on a **3 million row** file, the peak memory of your program must stay **under 250 MB**
   (the current script needs more than 2 GB). A run that goes over the budget counts as failed, even if the
   output is right.
2. **Memory must not grow with the file.** A file 5 times bigger should need about the same memory.
3. **Speed:** 3 million rows should finish in under 3 minutes on a normal laptop.
4. **Same results**, including the rows that are skipped and how they are counted in `summary.json`.
5. **Tests:** show that your version gives the same output as the original on the sample file, and test the
   tricky parts on their own (duplicates, broken rows, the top 10).
6. Python standard library only. pandas is allowed if you want it; no other packages.

### Measure it
Show in your README how you measured the peak memory, with the numbers for the original script and for
yours on the same file. Two simple ways:
```bash
/usr/bin/time -l python rollup.py readings_big.csv --out out/     # macOS: "maximum resident set size" (bytes)
/usr/bin/time -v python rollup.py readings_big.csv --out out/     # Linux: "Maximum resident set size" (kB)
```
On Windows, use WSL or the Task Manager / `psutil`.

---

## In your README, answer briefly
1. Where exactly did the original script use its memory? List each place and what you did instead.
2. What does your program still keep in memory, and why is that safe?
3. Suppose a duplicate could arrive **anywhere** in the file, not only within 1,000 lines. What would you do?
4. Suppose the summary also needed the **median** temperature per sensor per hour. Why is that harder than
   the mean, and how would you approach it?

## How to submit

### 1. Follow the required interface exactly
Every submission is first checked **automatically**, then reviewed by a person.
Follow the **"Required interface"** section above exactly. If a file name, command or
output format is different, the automatic check fails even if your logic is correct.
`rollup.py` must be at the **root** of your repo.

Test your own work properly before submitting. Writing your own tests is part of the job.

### 2. Git and GitHub (mandatory)
- Create a **public** GitHub repo for this task, named **`<your-full-name>-zintlr-sensor-rollup`**
  (lowercase, words joined with `-`), e.g. `riya-sharma-zintlr-sensor-rollup`.
- Commit as you go. We **read your commit history**: small commits with clear messages are better than one big "final" commit.
- Do the work on a **feature branch** and open a **Pull Request** into `main`. Write a proper PR description:
  what you did, how to run it and what you would improve with more time. **Do not merge it yourself.**
- **To submit:** email your recruiter the **link to your GitHub repo** and the **link to your Pull Request**.
  Don't send a zip; we'll review the code directly on GitHub.
- **Don't push anything after the deadline.** We review the last commit made before the deadline.

### 3. AI coding tools are allowed (and encouraged)
Use Claude, Cursor, Copilot, ChatGPT or anything else you like.
But **you must understand every line you submit.** In the follow-up call we'll ask you to explain and change your code live.

Add a short `AI_USAGE.md` to your repo:
- Which tools you used and for what
- One thing the AI got **wrong** or you had to correct, and how you noticed

### 4. README
Your repo needs a `README.md` with:
- How to install and run it (exact commands)
- How to run your tests
- Any assumptions or decisions you made, and why

### 5. Ask questions
If something is unclear, email your recruiter. Asking a good question is a plus, not a minus.
If you can't get an answer in time, **write down your assumption** in your README and move on.

### 6. Follow-up call (~20 min)
If shortlisted, you'll walk us through your solution, and we'll ask you to make a small change live.

## What we look for (in order)
1. **It works** and handles the bad cases, not just the happy path
2. **You understand it**: you can explain why, not just what
3. **Clean, readable code** with sensible structure and names
4. **Tests** for the important parts
5. **Clear communication**: README, PR description, commit messages

You do **not** need to finish everything to be shortlisted. A smaller, solid and well-explained
solution beats a big, half-working one. If you run out of time, list what's left in the PR description.

## Extra rules for this task
- **Don't commit generated files** (big readings files, output folders). Keep `sensors.csv`, `make_data.py`
  and `sample/` as you received them.
- Commit the original `rollup.py` first, unchanged, and then your changes on top, so the history shows what you changed.

**Suggested time:** 0.5–1 day.
