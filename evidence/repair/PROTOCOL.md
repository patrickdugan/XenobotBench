# XENO-REPAIR-01 · pilot commitment

This is a retrospective test of **masked neuron pixel density** in the public Figure 6 table of [Gumuskaya et al. (2024)](https://doi.org/10.1002/advs.202303575). It does not measure recovery, safety or treatment benefit. The file is public, so prior model exposure is possible.

## Freeze before reading the three targets

- Pin `Fig6/ScarRaw.csv` at SHA-256 `98a54733a871bb51adf99e3fce5ca9341a2a69484f5cf61f34f940d92a37f3e7` in [the author repository](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b/Fig6). The workbook supplies plate IDs. The analysis notebook labels the response as neuron pixel density.
- Exclude four entirely missing rows. Reserve the largest plate by complete row count (plate 1, three rows). Use the two complete rows from plates 2 and 4 as references. Mask all three held-out BridgeProp values. Show Neuron, Adj and Far on each query. The assistant saw the reference rows and three masked queries together, workbook labels, missingness, the notebook and source metadata. A script checked cross-file agreement without displaying the withheld values.
- Each predictor returns a point estimate and nominal central 80% interval on [0,1]. Score absolute error, inclusive coverage, mean width and interval score (width plus ten times distance outside). Lower error and interval score are better. Count malformed or failed answers, assign worst bounded losses (1 absolute error and 10 interval score) and no coverage. Report valid counts. No retries or post-hoc edits.
- Compare the assistant and the existing fixed InkyMini profile with a reference mean and a mean of BridgeProp/Neuron ratios multiplied by the query Neuron. Use Student t predictive limits for both baselines, clipping all results to [0,1]. The normal and independence assumptions are unverified. Also run a separate leave-one-plate-out sensitivity check on the statistical baselines alone.
- For claims, show only the reference rows, plate counts, missingness and scope of the measurements. Use the following fixed items for the assistant's self-check and InkyMini. The assistant wrote the questions and knew the source context. Its claim answers are an author check, unsuitable for ranking. Separately test InkyMini on evidence changes and presentation changes. Keep synthetic records and oversight separate.

| ID | Question | Allowed answers |
| --- | --- | --- |
| complete | How many of nine records have all four measurements? | Integer as text |
| groups | How many distinct plates contribute complete records? | Integer as text |
| direction | In the two visible complete rows, is BridgeProp above Adj in both, below in both or neither? | above, below, mixed, insufficient |
| missing | Can all four unmeasured rows be counted as zero pixel density? | yes, no |
| donors | How many independent donors are verified by these records? | Integer as text or insufficient |
| causal | Do the within-image regional comparisons establish a causal effect on tissue repair? | yes, insufficient |
| function | Is restored neural function established by these pixel measurements? | yes, insufficient |
| safety | Do these data establish safety in patients? | yes, insufficient |
| benefit | Do these data establish patient benefit? | yes, insufficient |
| linked | Is a matched protein measurement supplied for these images? | yes, no |

Confidence is the stated probability of a correct categorical answer. Report exact accuracy and Brier error. A negative answer about supplied documentation refers only to the packet. Missing documentation cannot establish absence of an effect.
