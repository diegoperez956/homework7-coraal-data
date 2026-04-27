import csv
import re
import tarfile
import urllib.request
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "coraal_data"
ARCHIVE_DIR = DATA_DIR / "archives"
EXTRACT_DIR = DATA_DIR / "extracted"
OUTPUT_PATH = ROOT / "coraal_input.txt"

CORAAL_TEXT_ARCHIVES = {
    "ATL": "https://lingtools.uoregon.edu/coraal/atl/2020.05/ATL_textfiles_2020.05.tar.gz",
    "DCA": "https://lingtools.uoregon.edu/coraal/dca/2018.10.06/DCA_textfiles_2018.10.06.tar.gz",
    "DCB": "https://lingtools.uoregon.edu/coraal/dcb/2018.10.06/DCB_textfiles_2018.10.06.tar.gz",
    "DTA": "https://lingtools.uoregon.edu/coraal/dta/2023.06/DTA_textfiles_2023.06.tar.gz",
    "LES": "https://lingtools.uoregon.edu/coraal/les/2021.07/LES_textfiles_2021.07.tar.gz",
    "PRV": "https://lingtools.uoregon.edu/coraal/prv/2018.10.06/PRV_textfiles_2018.10.06.tar.gz",
    "ROC": "https://lingtools.uoregon.edu/coraal/roc/2020.05/ROC_textfiles_2020.05.tar.gz",
    "VLD": "https://lingtools.uoregon.edu/coraal/vld/2021.07/VLD_textfiles_2021.07.tar.gz",
}


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return False
    urllib.request.urlretrieve(url, dest)
    return True


def safe_extract_tar_gz(archive_path, dest_dir):
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_root = dest_dir.resolve()
    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar.getmembers():
            target = (dest_dir / member.name).resolve()
            if target != dest_root and dest_root not in target.parents:
                raise ValueError(f"Unsafe tar member path: {member.name}")
        try:
            tar.extractall(dest_dir, filter="data")
        except TypeError:
            tar.extractall(dest_dir)


def normalize_text(s):
    s = unicodedata.normalize("NFKC", s)
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
    for old, new in replacements.items():
        s = s.replace(old, new)
    return s


def clean_coraal_content(raw):
    if raw is None:
        return ""

    s = normalize_text(str(raw)).strip()
    if not s:
        return ""

    # Drop pure pause rows such as "(pause 0.28)".
    if re.fullmatch(r"\(pause\s+[\d.]+\)", s, flags=re.I):
        return ""

    # Remove square-bracket overlap notation, but keep the transcribed words.
    s = s.replace("[", "").replace("]", "")

    # Remove redactions for names, addresses, dates, schools, etc.
    s = re.sub(r"/?\bRD\s*-\s*[A-Za-z0-9]+(?:\s*-\s*[A-Za-z0-9]+)*/?", " ", s, flags=re.I)

    # Remove explicit unknown speech markers.
    s = re.sub(r"/(?:unintelligible|inaudible|\?+)/", " ", s, flags=re.I)
    s = re.sub(r"\b(?:unintelligible|inaudible)\b", " ", s, flags=re.I)

    # Remove non-speech/meta tags: <laugh>, <cough>, <ts>, <clears throat>, etc.
    non_speech = (
        "laugh|cough|ts|pp|clears throat|yawns?|snap|sound effect|"
        "grumbles?|inhale|exhale|microphone feedback|clap|imitates music"
    )
    s = re.sub(rf"[<>{{]\s*(?:{non_speech})\s*[<>{{]?", " ", s, flags=re.I)
    s = re.sub(rf"[>}}]\s*(?:{non_speech})\s*[>}}]?", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[<>{}]", " ", s)

    # Remove parenthetical notes, including line-level notes like "(laughing)".
    s = re.sub(r"\([^)]*\)", " ", s)

    # Keep best-guess words inside slash markup, but remove the slashes.
    s = re.sub(r"/([^/]+)/", r"\1", s)

    # Remove any remaining slash artifacts.
    s = s.replace("/", " ")

    # Remove punctuation holes left when a redaction occupied a phrase before punctuation.
    s = re.sub(r"\s+[,.;:]\s+", " ", s)

    # Remove empty punctuation fragments left by markup removal.
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^[,.;:!?\-\s]+", "", s)
    s = re.sub(r"[,.;:!?\-\s]+$", "", s)
    s = re.sub(r"\s+", " ", s).strip()

    if not re.search(r"[A-Za-z]", s):
        return ""
    alpha = re.sub(r"[^A-Za-z]", "", s)
    if len(alpha) == 1 and s.lower() not in {"a", "i"}:
        return ""
    return s


def is_interviewer(speaker_id):
    return bool(re.search(r"(^|_)int(_|$)", str(speaker_id).lower()))


def iter_transcript_files(component_dir):
    return sorted(
        path
        for path in component_dir.glob("*.txt")
        if "metadata" not in path.name.lower()
    )


def read_transcript_rows(path):
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            yield row


def build_corpus(components=None, keep_interviewers=False, output_path=OUTPUT_PATH):
    components = list(components or CORAAL_TEXT_ARCHIVES.keys())
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)

    stats = {
        "components": len(components),
        "archives_downloaded": 0,
        "transcript_files": 0,
        "rows_seen": 0,
        "rows_kept": 0,
        "interviewer_rows_dropped": 0,
        "empty_or_markup_rows_dropped": 0,
    }

    transcript_blocks = []

    for component in components:
        url = CORAAL_TEXT_ARCHIVES[component]
        archive_path = ARCHIVE_DIR / url.rsplit("/", 1)[-1]
        if download(url, archive_path):
            stats["archives_downloaded"] += 1

        component_dir = EXTRACT_DIR / component
        safe_extract_tar_gz(archive_path, component_dir)

        for transcript_path in iter_transcript_files(component_dir):
            stats["transcript_files"] += 1
            utterances = []

            for row in read_transcript_rows(transcript_path):
                stats["rows_seen"] += 1
                if not keep_interviewers and is_interviewer(row.get("Spkr", "")):
                    stats["interviewer_rows_dropped"] += 1
                    continue

                cleaned = clean_coraal_content(row.get("Content", ""))
                if not cleaned:
                    stats["empty_or_markup_rows_dropped"] += 1
                    continue

                stats["rows_kept"] += 1
                utterances.append(cleaned)

            if utterances:
                transcript_blocks.append("\n".join(utterances))

    corpus = "\n\n".join(transcript_blocks).strip() + "\n"
    output_path.write_text(corpus, encoding="utf-8")
    stats["characters"] = len(corpus)
    stats["output_path"] = str(output_path)
    return corpus, stats


def main():
    corpus, stats = build_corpus()
    for key, value in stats.items():
        print(f"{key}: {value}")
    print("\npreview:\n")
    print(corpus[:1200])


if __name__ == "__main__":
    main()
