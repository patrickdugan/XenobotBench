# External validation of the neural image benchmark

**No second cohort qualified in this search.** External performance for InkyMini, the assistant and the statistical baselines remains unknown. The [v0.6 results](../repair/RESULTS.md) describe imputation on one plate within a single publication. The observed fractions provide no direct evidence of restored neural function, patient benefit or safety.

## What would count as a replication?

The study must document imaging of a separate set of anthrobot-associated neural scratches, with no image overlap with [Gumuskaya et al. (2024)](https://doi.org/10.1002/advs.202303575). To repeat the v0.6 prediction task we need one row per image with a plate identifier and compatible bridge, neuron, adjacent and far neuron pixel density fractions. A study can contribute to other questions even if it lacks these fields.

## Literature and data screen

On 27 December 2026, 26 queries through Sider Scholar returned the following numbers of distinct identifiers **within each index**. Substantial overlap exists between indexes, including preprints, journal articles and cover records for the same study. These counts do not represent independent experiments. The [snapshot](search.json) preserves successful query strings, filters, page limits, returned IDs and titles.

| Index | Distinct IDs | Relevant result |
| --- | ---: | --- |
| PubMed | 5 | The title and abstract query for anthrobot or anthrobots returned four records, including the original and lifecycle studies. A broader terminology query added an unrelated biobot paper. |
| PubMed Central | 13 | A query for anthrobots and repair, scratch or bridge returned 13 records. A narrower search for pixel density or neuronal regrowth returned only [PMC10811512](https://pmc.ncbi.nlm.nih.gov/articles/PMC10811512/). |
| OpenAlex | 206 | The citation query returned 76 works citing [the original](https://openalex.org/W4389178904). Additional searches included bioRxiv, dataset records and alternative terminology. The neural scratch phrase query returned only the original. |
| Google Scholar | 30 | The broad repair query returned mostly unrelated titles. The exact neuron pixel density query returned no results. |

I screened the returned titles and inspected selected abstracts, repository files and source tables. A separate search of the [Levinese snapshot](https://github.com/eldrgeek/levinese/tree/ebab10d919fd79917dce40ab3fef9db93492b791/src/content/papers) found the term `anthrobot` in two of 364 title or abstract records, both already known. Only 279 contained abstracts. GitHub searches for anthrobot repositories, table names and measurement terms surfaced the author archive and secondary analyses. No new matched table was verified.

**Limits.** The screen is targeted and incomplete. The workspace blocked direct access to several repository APIs, including DataCite, Zenodo and Figshare. The literature connector provided index records, selected abstracts and links. I did not inspect every full text or supplement. A record with insufficient detail remains unresolved. Absence of a match here cannot rule out unpublished or unindexed data.

## Follow-up on the lifecycle paper

Nine of the 26 searches extended the [initial screen](https://github.com/patrickdugan/XenobotBench/tree/3945e9d/evidence/validation). They added three OpenAlex IDs and no new PMC IDs. The snapshot labels these queries `citation_followup`.

- OpenAlex returned 12 works citing the [2025 lifecycle paper](https://doi.org/10.1002/advs.202409330). Eleven were already in the initial screen. The one additional [record](https://openalex.org/W7223480900) lacked enough metadata to confirm a separate image dataset. The citation query for the related thesis returned no records.
- Searches covered alternative terms for neuronal density, outgrowth, gap closure, neural bridging and “superbots”, plus Russian and Spanish terms. One [arXiv abstract](https://arxiv.org/abs/2503.13489v2) described a proposed experiment. No new matching observations could be verified.
- An additional PMC search combining anthrobot or superbot terminology with neurite, density, scratch and repair terms returned only [the original paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10811512/).

## Decisions for the closest sources

| Evidence | Decision |
| --- | --- |
| [Figure 6 workbook and CSV](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b/Fig6) | Development records already used in v0.6. Different file formats describe the same images. |
| [Figure 5 traversal table](https://github.com/pranjal-srivas/Anthrobots/blob/e5ad2f45aa2d910737806173d43be008a714df8b/Fig5/Traversal.csv) | Same publication. Movement fields cannot supply the regional pixel densities. |
| [Lifecycle paper](https://doi.org/10.1002/advs.202409330), [GSE281379](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE281379) and its [reanalysis](https://github.com/pankajlp/anthrobot-reanalysis/tree/4f4d5e154a440f212cc7e33cd3e02ec9d07ed564) | Self-healing of the constructs and RNA expression answer different questions. No compatible independent image records were identified in the material reviewed. |
| [AggreBots](https://doi.org/10.1126/sciadv.adx4176) | A different ciliated system. No comparable neural image cohort in the abstract. |
| [Related thesis](https://openalex.org/W4392637876), [organoid motility](https://openalex.org/W7213235974) and three related reports | Unresolved. Metadata alone could not establish both a compatible endpoint and independent images. |

The [review ledger](review.json) records all thirteen selected leads, the depth of each check and the reason for each decision. The [replay report](report.json) records zero externally scored rows and `null` performance. It verifies the saved inventory and decisions. It does not rerun searches or automatically judge papers.

## Original source check

I rebuilt the four fractions from [integer pixel counts](counts.json) in the detailed workbook sheet, independently of the cached proportions. For each image, divide the bridge count by the total. For each other region, divide the sum of the two directional counts by twice the total. The verifier uses exact fractions and allows half a unit in the ninth decimal place for the published rounding.

| Check | Result |
| --- | ---: |
| Complete images | 5 of 9 |
| Regional fractions reproduced | 20 of 20 |
| Largest absolute rounding difference | 4.34 × 10⁻¹⁰ |
| Additional independent images from this check | 0 |

The four missing records retain their source exclusions. Pixels from a shared image do not provide independent biological replicates. This check confirms the published arithmetic only. It does not validate segmentation or the models' ability to generalize.

[Run the audit or prepare a separately documented dataset](../../docs/VALIDATION.md)
