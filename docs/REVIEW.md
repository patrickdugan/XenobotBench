# XENO-REVIEW-01 • Local specialization and independent review

This CPU exercise trains and evaluates structured literature review. The unit is a question about a reported aggregate. The software has no patient interface. No health system has supplied data, reviewed the results or approved deployment.

## Reproduce the pilot or create a new split

From the repository root with Python 3.10 or later, use unused output paths. No downloads or third-party packages are required.

```bash
python -m xenobotbench.review verify evidence/review/pilot --pilot
python -m xenobotbench.review build results/pack --seed 808
python -m xenobotbench.review predict results/pack results/replies.jsonl
python -m xenobotbench.review score results/pack results/replies.jsonl results/scores.json
python -m xenobotbench.review verify results/pack
```

Omit the seed for fresh synthetic families. The published questions stay fixed. Verification regenerates the entire pack and checks the declared files byte for byte. The pilot contains a compact subset plus hashes of the remaining files. Pin a trusted commit separately. A manifest alone cannot establish authorship.

## Specialize a model

1. Give the training process only `training/messages.jsonl`. Each JSON line has a messages array with system instructions, a serialized fictional study packet and the assistant's expected JSON. The 1,920 presentations include repeated versions of 640 fictional histories. Keep all three views of each history together.
2. Reserve `development/messages.jsonl` for selection. Freeze weights, prompts, decoding, resource budget and software versions before evaluation. Keep training and test access separate. The included decision tree learns from synthetic per-report labels and explicit comparison features. A language model would need separate training and evaluation.
3. Give the frozen evaluation process only `blind/requests.jsonl`. Process each messages array independently. Write one object per line such as `{"id":"<request id>","finding":"insufficient","cite":[],"confidence":0.8}`. Confidence in the entire answer is optional. Use sorted unique eligible report IDs. Score in the custodian environment with the command above. The reference checkpoint is plain JSON. Its predict command requires only the manifest, checkpoint and requests.
4. Reject missing or duplicate IDs. Malformed predictions with known IDs fail exact scoring. Inspect any unsupported assertion and all unresolved disagreements. Empty citations indicate no eligible measurement. Conflict requires discordant classifications across eligible reports. See `private/key.jsonl` for exclusions and group IDs after scoring.

Separate directories are a convenience. Enforce actual access isolation outside this program. The source code and pilot answers are public, so this workflow cannot prove blinding. Use only the bundled research records, never private text or patient information.

## Independent reference review

Distribute only [the standalone reader](../evidence/review/pilot/review/reader.html) to two independent reviewers before sharing the key or results. Review the cited primary sources and record extraction errors separately. The reader works locally with source links that need internet. Selections disappear on reload. Download one complete form per reviewer.

```bash
python -m xenobotbench.review agreement first.json second.json results/agreement.json
```

The report lists disagreements, differences from the authored reference, exact agreement including citations and unweighted Cohen's kappa for findings. Kappa is undefined when expected agreement is one. Distinct files cannot establish independent review. A third reviewer should resolve every flagged item against the source and record reasons before freezing a new version. Reviewers must also check omissions shared by both forms. No score changes the release status.

## Scope of validation

Prior to any institutional use, obtain local scientific and governance review, appropriate data rights, independent reference adjudication, evaluation on prospectively held-out publications, a prespecified error and abstention policy, and testing of the human review workflow. Keep an audit trail and a process for corrections or withdrawal. Patient care is outside this protocol. [TRIPOD+AI](https://pubmed.ncbi.nlm.nih.gov/38626948/) and [DECIDE-AI](https://pubmed.ncbi.nlm.nih.gov/35585198/) are reporting references only. No compliance assessment has been conducted.
