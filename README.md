# Homework 7 CORAAL Data

This repository contains the cleaned CORAAL text file used by the TinyAAVE-GPT lab, plus the script that rebuilds it from the public CORAAL transcript archives.

## Files

- `coraal_input.txt` - cleaned UTF-8 training text consumed by the lab notebook.
- `prepare_coraal.py` - downloads CORAAL text transcript archives, extracts them safely, removes transcript markup, drops interviewer turns by default, and writes `coraal_input.txt`.

The notebook itself is intentionally not included here. This repo is only for the data ingestion/transformation path and the cleaned training text.

## Rebuild

No third-party Python packages are required for the cleaning script.

```powershell
python prepare_coraal.py
```

The script downloads only CORAAL text transcript archives, not the audio. It writes intermediate archives and extracted transcript files under `coraal_data/`, which is ignored by Git.

## Notebook URL

After pushing this folder to a public GitHub repository, use the raw file URL in the notebook:

```text
https://raw.githubusercontent.com/diegoperez956/homework7-coraal-data/main/coraal_input.txt
```

The repository needs to be public unless the notebook runtime has credentials to read the private raw file.
