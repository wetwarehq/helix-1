# helix-1

Overnight research-fleet campaign runs against the live helix wiki at
[getwetware.xyz](https://getwetware.xyz), and the artefacts they sealed. State 1 after
[helix-0](https://github.com/wetwarehq/helix-0), which ran one frontier by hand.

`runner/fleet.py` loops campaign turns over 20 frontiers (a function in a compartment:
membrane receptors, transporters, channels, kinases, transcription factors, mitochondrial,
lysosomal and secreted proteins, ...). Each cycle finds its exemplar by Europe PMC query,
runs `runner/campaign.py` (crawl -> distil -> research -> gate -> transcribe -> pace) and
commits what it sealed: one commit per page, holding the settle receipt, the signed RNA and
the page as the endpoint served it, then one commit for the turn's lane traces and `pace.json`.

The loop stops at the first of `--commits` (1000), `--budget` (OpenRouter USD, read from the
key's usage) and `--hours`.

    OPENROUTER_API_KEY=... HELIX_EDITOR_SEED=... HELIX_READER_SEED=... \
      runner/run.sh --commits 1000 --budget 95 --hours 10

Gates are the ones in helix `campaigns/commit-artefact.md`: a pair is Needed (not already on
the page), Predicted (distilled with a verbatim sentence before any read), Corroborated (a
second model reads the passage `replicates` times, says stated every time and rejects a decoy
partner every time) and Pinnable (subject is a reviewed human UniProt entry at the frontier's
compartment, object a 3-star ChEBI name or UniProt entry). Model text never enters a claim:
every object is an identifier or an authority value.

Layout per campaign: `campaigns/<id>/campaign.json`, `lanes/<lane>/trace.jsonl`,
`rna/<key>.json`, `receipts/<key>.json`, `pages/<id>.json`, `pace.json`.
