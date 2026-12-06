"""Copy a small, representative sample of the dataset into data/samples/ (step 13.9).

Usage (repo root): python scripts/make_samples.py .
"""
import gzip, json, shutil, sys
from pathlib import Path

root = Path(sys.argv[1]); snap = root / "results/db_snapshot"; out = root / "data/samples"
read = lambda t: [json.loads(l) for l in gzip.open(snap / f"{t}.jsonl.gz", "rt", encoding="utf-8")]
REPORTED = {"charts-n30-s42", "spatial-n30-s42", "staircase-s42"}
scenes = {s["id"]: s for s in read("scenes") if s["dataset_id"] in REPORTED}
questions = read("questions")
by_scene = {q["scene_id"]: q for q in questions}

def role(s): return (s["config_json"] or {}).get("role", "main")
picked, seen = [], set()
# 1. one clean main scene per subtype
for s in sorted(scenes.values(), key=lambda s: s["id"]):
    key = (s["family"], s["subtype"])
    if role(s) == "main" and s["factor_name"] is None and key not in seen and s["id"] in by_scene:
        seen.add(key); picked.append(("clean", s))
# 2. one full minimal-pair group (a bar chart with all its variants)
groups_with_variants = {s["group_id"] for s in scenes.values() if s["factor_name"]}
base = next(s for _, s in picked if s["subtype"] == "bar")
if base["group_id"] not in groups_with_variants:
    base = next(s for s in sorted(scenes.values(), key=lambda s: s["id"]) if s["subtype"] == "bar"
                and s["factor_name"] is None and s["group_id"] in groups_with_variants and role(s) == "main")
    picked.append(("minimal_pair", base))
for s in sorted(scenes.values(), key=lambda s: (s["factor_name"] or "")):
    if s["group_id"] == base["group_id"] and s["factor_name"]:
        picked.append(("minimal_pair", s))
# 3. a control, an unanswerable question, a staircase trial
for r in ("control", "unanswerable", "staircase"):
    picked.append((r, next(s for s in sorted(scenes.values(), key=lambda s: s["id"])
                           if role(s) == r and s["id"] in by_scene and s["family"] == "charts")))

if out.exists(): shutil.rmtree(out)
(out / "images").mkdir(parents=True)
rows = []
for kind, s in picked:
    q = by_scene[s["id"]]
    name = f"{s['image_sha256']}.png"
    shutil.copyfile(snap / "images" / name, out / "images" / name)
    rows.append({
        "sample": kind, "scene_id": s["id"], "dataset_id": s["dataset_id"], "family": s["family"],
        "subtype": s["subtype"], "difficulty": s["difficulty"], "role": q["role"],
        "group_id": s["group_id"], "visual_change": {s["factor_name"]: s["factor_level"]} if s["factor_name"] else None,
        "image": f"images/{name}", "seed": str(s["seed"]),
        "question_id": q["id"], "question_type": q["question_type"], "question": q["question_text"],
        "answer_format": q["answer_format"], "options": q["options_json"],
        "expected_answer": q["expected_answer_json"], "tolerance": q["tolerance"],
        "text_twin": q["text_twin"], "spec": s["spec_json"],
        "fidelity": {"status": s["fidelity_status"], "report": s["fidelity_report_json"]},
        "versions": {"generator": s["generator_version"], "renderer": s["renderer_version"],
                     "libraries": s["library_versions_json"]},
    })
with (out / "samples.jsonl").open("w", encoding="utf-8") as f:
    for r in rows: f.write(json.dumps(r, sort_keys=True) + "\n")
lines = ["# Sample outputs", "",
         "A small sample of the benchmark, copied from `results/db_snapshot/` (step 13.9).",
         "`samples.jsonl` holds one row per image: the question, the ground truth computed from the",
         "scene spec (never from the image), the text-twin, the spec itself, the fidelity check and",
         "the versions that produced it. Images are named by their SHA-256.", "",
         "| Sample | Family | Type | Difficulty | Visual change | Question | Expected answer |",
         "|---|---|---|---|---|---|---|"]
for r in rows:
    vc = ", ".join(f"{k}={v}" for k, v in (r["visual_change"] or {}).items()) or "none"
    lines.append(f"| [{r['sample']}]({r['image']}) | {r['family']} | {r['subtype']} | {r['difficulty']} | {vc} | {r['question']} | {json.dumps(r['expected_answer'])} |")
lines += ["", "The minimal-pair rows share one `group_id`: same data, same question and answer,",
          "one visual change each. Regenerate any row from its `seed` and `spec` (spec §13)."]
(out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(len(rows), "samples")
