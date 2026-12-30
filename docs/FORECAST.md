# XENO-FORECAST-01 · Anthrobot trajectory forecasts

**How much of the next 24 frames can we predict from the first 40?** The simulator generates plausible continuations of an existing image track. Each continuation contains the two image coordinates and an apparent size value for every frame. The benchmark checks those forecasts against actual later observations in the same recording.

![Viewer with a recorded path, forecast median, sample trajectories and apparent size over time](../evidence/forecast_v05.png)

## Retrospective pilot

We scored **207 tracks in 44 recording files**. Every forecast excludes all traces from its own recording. There are 4,968 evaluated future frames. We average steps within each track, tracks within each file, then files equally. The unit of grouping is a recording file. Neither frames nor files establish an independent donor count.

| Method | Mean position error (px) | Position energy score (px) | Position error at +24 (px) | Mean size error | Size error at +24 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hold the last observation | 25.79 | 25.79 | 37.28 | 11.58% | 13.90% |
| Linear position and recent median size | 54.03 | 54.03 | 102.00 | **10.56%** | **12.07%** |
| Initial simulation with 40-frame size reference | **21.76** | **16.28** | **34.94** | 17.34% | 18.66% |
| Default simulation with four-frame size reference | **21.76** | **16.28** | **34.94** | 10.78% | 14.89% |

Lower is better for each column. Position error is Euclidean distance from the observed image coordinate. Size error is absolute error divided by the track's median size during the first 40 frames. The linear baseline continues the displacement from frame 36 to 40 at a constant per-frame rate and uses the median size of frames 37–40.

- **Position** improved by 15.6% over holding the last observation. It improved in 41 of 44 files against that baseline and 39 against the linear baseline. The relative improvement fell from 25.4% at the first step to 6.3% at the last. At +1 the errors were 3.91 versus 5.24 pixels, and at +24 they were 34.94 versus 37.28.
- **Size** was harder to predict. I tried the four-frame reference after seeing the initial replay, so its improvement is exploratory. The default simulation beat each size baseline in only 14 of 44 files. Its mean size error was slightly higher than the simple recent median. The initial version had a better size interval score, 0.757 versus 0.922. The choice of size reference leaves position forecasts unchanged.
- **Uncertainty** was uneven. The nominal 80% position disks covered 87.4% of observations with a mean radius of 41.89 pixels. The nominal 80% size intervals covered 78.9% and averaged 67.7% of the historical median size in width. These are marginal, recording-weighted coverage rates for individual steps. They provide no guarantee for an entire trajectory or a new dataset.

Read the [exact report](../evidence/forecast_v05.json) for the averages, leads 1, 4, 8, 16 and 24, source digests and case digest. This evaluates a statistical simulator. It does not score an AI model's ability to make anthrobots.

## Run locally

Use Python 3.10 or later from the project root. The standard library and bundled table suffice. Output commands create files exclusively, so use a fresh output path each time.

```bash
python -m xenobotbench.forecast list
python -m xenobotbench.forecast simulate --track a749afb94cff --seed 7 --draws 16 --out results/example.json
python -m xenobotbench.forecast viewer --out results/trajectories.html
python -m xenobotbench.forecast backtest --out results/replay.json
python -m xenobotbench.forecast verify evidence/forecast_v05.json
```

Open the HTML locally, select a track and press **Play**. Hide **Show held-out data** to see only the history and forecasts. The viewer embeds the observations for inspection, so hiding them is a display option. The simulator never uses them as inputs for that case. The slider advances through an already computed forecast without assimilating new observations.

The list command prints track and recording IDs. For a new observation series, supply a JSON array of exactly 40 consecutive `[x, y, size]` triples in comparable image units. Values must be finite numbers of magnitude at most one billion, with size at least one. Missing frames cannot be represented. The input carries no time or scale metadata, so check comparability before interpreting a result.

```bash
python -m xenobotbench.forecast simulate --history history.json --draws 32 --seed 9 --out results/external.json
```

The output contains the input history, 24 point forecasts in `center`, corresponding `bounds` triples (disk radius, lower size, upper size) and 1–512 seeded draws of whole paths. Coordinates use the input origin. The stored tracks start at (0, 0). Changing the seed or draw count leaves the median and bounds fixed. There are 43 reference files per internal query and 44 for a new external prefix. An external prefix matching a stored one after translation and rounding to 0.001 pixels excludes its file. Other overlaps cannot be identified automatically. Use the grouped backtest for benchmark results.

## Source and selection

[Gumuskaya et al., Advanced Science (2024)](https://doi.org/10.1002/advs.202303575) published the study. The [Figure 2 author data](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b/Fig2) supply the observations. The [manifest](../xenobotbench/forecast/sources.json) pins the repository revision, 46 CSV files, README, cleaning notebook and derived table by SHA-256. To check the derivation, point the following command at a local checkout of that revision.

```bash
python -m xenobotbench.forecast audit /path/to/Anthrobots
```

1. Verify the pinned bytes. Collapse two pairs of byte-identical files, `1902.csv` into `190.csv` and `907202.csv` into `907201.csv`. The 44 remaining files contain 2,509,364 detections.
2. Exclude 480,801 detections flagged `ignore=TRUE`. Assign retained observations to the source's corrected track ID within each file. Gaps and 4,462 ambiguous track-frames with multiple retained detections interrupt continuity. No interpolation is used.
3. Take the first 64 consecutive unambiguous frames of each eligible track. Of 212 tracks with at least one unambiguous frame, 207 qualify. Subtract each track's first coordinates and round offsets to 0.001 pixels. Preserve the raw tracker size. The [table](../xenobotbench/forecast/tracks.jsonl) stores observations only. IDs derive from the source filename, corrected track ID and first frame.

Continuity selection favors easier-to-follow tracks. The source's tracking corrections may use later information. Camera scale, cadence and segmentation can vary. The results describe retrospective replay on this collection. The study provides no verified linkage here to the separate shape table, RNA, methylation or protein measurements. The simulator cannot establish biological growth, formation, mechanism or response to interventions.

## How the distribution works

1. Compute a local coordinate system using the most recent nonzero four-frame displacement for heading and the root mean square of four-frame displacements for scale (floor 0.1 pixel). Summarize size variation with the median absolute log ratio to the historical median (floor 0.01).
2. For every other file, select the nearest historical prefix by Euclidean distance over seven features. These summarize turning, straightness, recent motion, motion scale, size variation and the last size's deviation from the median. The [implementation](../xenobotbench/forecast/model.py) fixes feature weights and breaks ties by track ID.
3. Transform each selected continuation into the query's local coordinates. Transfer its log size changes relative to the chosen reference median, rescaled by the ratio of historical size variations. Limit the resulting size ratio to the range 0.25–4 to bound extrapolation. Each file contributes one equally likely path. The seed selects whole paths with replacement, retaining within-path timing and the pairing of position and size.
4. Compute component medians in local axes at each lead over the entire distribution. A sequence of medians may differ from every sample path. The radial bound is the nearest-rank 80th percentile of distances from the median point. The central size interval trims four values from each tail of 43 scenarios. Both bounds include at least 35 of the 43 scenarios before rounding.

The position energy score is the mean Euclidean distance of a scenario from the observation minus half the mean distance between two independent draws, including self-pairs. For a point forecast this equals its position error. The size interval score is width plus ten times the distance of the observation outside the interval, divided by historical median size. The report also gives position error normalized by the historical motion scale. The [scorer](../xenobotbench/forecast/benchmark.py) uses all scenarios for uncertainty scores. The viewer shows ten reproducible draws per track for legibility.
