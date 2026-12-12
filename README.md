# Agent-assisted experimental troubleshooting: Hall effect measurements

**Devon (Dihuan) Wang · UC Berkeley · Physics & Data Science**

A case study of how I used Codex as a scientific collaborator in a semiconductor Hall effect laboratory experiment. The objective was to diagnose an ambiguous measurement failure, not to make a cleaner plot or force the data to agree with a theory.

## The experimental question

During a temperature sweep, the magnetic field was intended to cycle through negative, zero, and positive values. The exported field column instead remained between **28.54 and 28.59 gauss** across 165 records.

I proposed two competing explanations:

- The magnet was switching correctly, but the acquisition program was failing to save the correct field values.
- The magnet was not switching as intended, or the experiment had another measurement or timing problem.

My idea was to use the recorded transverse voltages as a second diagnostic. If the expected field sequence was present, the field-dependent part of the Hall signal should change sign between negative and positive field settings, even if the recorded field column were wrong. This is a conditional test: contact misalignment, current fluctuations, changing temperature, incorrect row ordering, or a weak Hall signal can obscure that behavior.

## Human–agent collaboration

| I directed the investigation | Codex executed and helped scrutinize the analysis |
| --- | --- |
| Identified the conflict between the intended field sequence and the saved field values. | Inspected the instrument export and identified candidate transverse voltage and current-reversal channels. |
| Proposed grouping successive records into the intended −B, 0, +B sequence and looking for differences. | Wrote and ran Python analysis to assign groups, compare raw and current-normalized voltage signals, and generate diagnostic plots. |
| Asked whether the evidence supported a logging error and whether the experiment should be repeated. | Compared the groups at matched temperatures, quantified the exploratory contrasts, and explained how the test could be inconclusive. |
| Decided that the ambiguous trials should not be used as valid measurements and sought to plan additional experimental runs. | Helped formulate follow-up checks, including independent verification of field switching before another full sweep. |

Grouping by record order was my hypothesis about the acquisition sequence, not a verified label supplied by the instrument.

## Analysis and result

1. Preserve the original row order; assign records to intended field groups with `row_index % 3` (55 records per group).
2. Infer candidate transverse channels from the exported AC and BD voltage pairs. Under the current-reversal/wiring assumption, estimate transverse resistance as `(V₊ − V₋)/(I₊ − I₋)` and scale it to a common reference current of 0.3001 mA.
3. Compare the groups visually, then use linear interpolation to match 53 common temperatures. Exclude record 46 only from temperature matching because its temperature was inconsistent with neighboring records.
4. Estimate the intended +B minus −B contrast with an exploratory moving-block bootstrap (10,000 resamples; blocks of five temperature points).

![Historical diagnostic figure showing overlapping transverse-voltage groups, before and after current normalization](hall_voltage.png)

*Original experimental diagnostic plot, generated during the Codex-assisted analysis. The labels denote intended field states; they do not establish the actual state of the magnet.*

| Current-normalized channel | Mean +B − (−B) difference | Exploratory 95% block-bootstrap interval |
| --- | ---: | ---: |
| BD | −4.8 μV | −15.2 to +4.0 μV |
| AC | +4.4 μV | −26.6 to +37.5 μV |

The two intervals include zero, and the three groups overlap closely. The expected field-correlated separation was not apparent. This means **the available measurements did not support my hypothesis that only the field logging was faulty**. It does not establish that the magnet stayed constant. Independent field-probe readings, magnet-current logs, and verification of the acquisition sequence would be needed to distinguish competing explanations.

A separate [diagnostic ratio plot](hall_coefficient_proxy.png) divides the candidate transverse resistance by the recorded field. It is not a validated Hall coefficient: actual field, channel wiring, and sample thickness were not established. It is derived from the same questionable measurements and therefore supplies no independent evidence. The bootstrap intervals are exploratory statistical summaries, not full experimental uncertainty estimates.

## Reproduce the workflow

The [analysis script](analyze.py) is a portable refactoring of the original Codex-generated analysis: it accepts an input file, makes the row exclusion explicit, and writes figures and a JSON summary to an output directory. The original experimental CSV and course manual are intentionally not included. The historical figure and rounded statistics above are from the actual laboratory run.

For a reproducible demonstration without distributing course or shared lab data, [make_demo.py](make_demo.py) generates two **synthetic** datasets, both with a constant recorded field. In one, the voltage has no field-correlated component; in the other, it has a deliberately detectable +/− signal. These are controlled examples added for this portfolio, not measurements or evidence from the original experiment.

Requires Python 3.10+.

```bash
python -m pip install -r requirements.txt
python make_demo.py
python analyze.py --input synthetic_overlap.tsv --output-dir demo_overlap
python analyze.py --input synthetic_separation.tsv --output-dir demo_separation
python -m unittest -v test_analysis.py
```

Compare `hall_voltage.png` and `stats.json` in the two output directories. The synthetic separation case should have a nonzero field-group contrast; the overlap case should not exhibit a consistent field-correlated contrast.

To run the workflow against an authorized original-format export:

```bash
python analyze.py --input "/path/to/trial 1.csv" --exclude-record 46 --output-dir reproduced
```

The input must contain the documented tab-separated temperature, field, current, and voltage columns. The script locates the header even after instrument-export metadata; the source file is never modified. The default grouping assumes the first complete row represents intended −B, followed by 0 and +B.

## What I learned

The most useful role for an AI agent in this experiment was to make a scientific hypothesis testable, keep intermediate evidence visible, and expose what the data could and could not establish. A convincing-looking output is not a substitute for an independent measurement. I want to build scientific tools that preserve this distinction: researchers can steer the workflow, examine its assumptions and intermediate results, and decide how to continue based on evidence.

**AI disclosure:** Codex assisted with implementing and executing the original diagnostic analysis, visualizations, checking assumptions, and packaging this case study. The hypothesis and experimental decisions were mine; the code and figures are not presented as unaided work.
