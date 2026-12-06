# Sample outputs

A small sample of the benchmark, copied from `results/db_snapshot/` (step 13.9).
`samples.jsonl` holds one row per image: the question, the ground truth computed from the
scene spec (never from the image), the text-twin, the spec itself, the fidelity check and
the versions that produced it. Images are named by their SHA-256.

| Sample | Family | Type | Difficulty | Visual change | Question | Expected answer |
|---|---|---|---|---|---|---|
| [clean](images/951c4988f9dd5d641ee793ba24ad7c63f948c97bdfcf333960cb560bb1dd7937.png) | charts | pie | easy | none | Which department has the largest share? | "Data" |
| [clean](images/45755846804311c56319173d7856725a433815afe30982736cbdceb84a9e6d74.png) | spatial | containment | medium | none | Is the blue triangle completely inside the cyan circle? | "no" |
| [clean](images/0ed1dd6bbecd35b4c8faa4d0d7df928c86ec93452a8c2b5778bb7e3843f550e4.png) | spatial | count_shape | medium | none | How many rectangles are in the image? | 5 |
| [clean](images/9cded1857e416343ae8da559cfc37fefc905997e8776537058b5a9f4377021d1.png) | charts | grouped_bar | easy | none | Which city has the lowest value for the 2025 series? | "Madrid" |
| [clean](images/c1f824710a50e478735dace761057458a6460b404c5eef861630bec0313404e8.png) | charts | bar | medium | none | Which city has the highest value? | "Atlanta" |
| [clean](images/6136f20bd0ec7353b4b466056bbe6b827379a3655431d00ebb9f1902402363dd.png) | charts | line | medium | none | How many months have a value above 80 for the Online series? | 5 |
| [minimal_pair](images/b09fa1acaa4ab2a5803a7d8ef9544c7def86be1d3ec97ab0215eb5a10aa93626.png) | charts | bar | medium | baseline=truncated | Which city has the highest value? | "Atlanta" |
| [minimal_pair](images/e2cc1a873d02a944b938d25d98262c956ee4947d5ea05f28fa7fc2d65f3c6505.png) | charts | bar | medium | degrade=downscale_jpeg | Which city has the highest value? | "Atlanta" |
| [minimal_pair](images/d35772ea8d3cfc325b2595cff3db2d052ecc9152b03a21ba22f596c924383128.png) | charts | bar | medium | gridlines=off | Which city has the highest value? | "Atlanta" |
| [minimal_pair](images/9afc1d82551c722628c5b2465227cfb6d2f1d4405e991c73d270c6bec0d8b97c.png) | charts | bar | medium | value_labels=hidden | Which city has the highest value? | "Atlanta" |
| [control](images/9104933dbfcf3fa1ea8e8e1a7d0b98e947e76210f35059145f517f86d2b6b4ac.png) | charts | bar | easy | none | Which product has the highest value? | "Watch" |
| [unanswerable](images/1c99ae5a20a7568149005fd1fd0df9d65018d04cd58bc9386f22081b1190572d.png) | charts | bar | easy | none | What is the value for Webcam? Answer in the units of the y-axis. | "NOT_ANSWERABLE" |
| [staircase](images/9898f3b503d441594a9c3812af46852dbf10c05bcd9fd18432c5988889818c63.png) | charts | bar | medium | none | Which product has the highest value? | "Charger" |

The minimal-pair rows share one `group_id`: same data, same question and answer,
one visual change each. Regenerate any row from its `seed` and `spec` (spec §13).
