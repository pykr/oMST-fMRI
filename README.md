# oMST-fMRI
3T fMRI scan prelims for voxel-wise analysis and identification of hippocampal subfields' role in pattern identification and separation using python

# Reaction Time Experiment: Index Finger vs. Thumb

A PsychoPy visual reaction time paradigm inspired by the [Human Benchmark](https://humanbenchmark.com/tests/reactiontime) test, designed to compare motor response latencies between the **index finger** and **thumb**, along with a standalone post-processing script for outlier removal and distribution plotting.

## Experimental Design

- **Stimuli:** Full-screen high-contrast red-to-green transition (`Wait...` → `PRESS!`) rendered via a dedicated background rectangle to avoid frame-buffer refresh quirks across display drivers.
- **Structure:** 4 alternating blocks (`INDEX FINGER` → `THUMB` → `INDEX FINGER` → `THUMB`), with 10 valid hits required per block.
- **Timing:** Continuous trials with a randomized red wait period (`2.0–5.0 s`) to prevent anticipation.
- **Error Handling:** Pressing too early (`Too_Soon`) or timing out (`Miss`) logs the event but does not advance the trial counter, requiring the participant to repeat the trial until 10 valid hits are recorded.
- **Graceful Exit:** Pressing `ESC` at any point cleanly aborts the loop and proceeds to data saving and summary generation.

## Repository Structure

```text
.
├── experiment.py       # PsychoPy task script (4-run finger comparison)
├── analyze_rt.py       # Standalone post-processing and plotting script
├── data/               # Auto-generated folder for CSV logs and PNG plots
└── README.md
