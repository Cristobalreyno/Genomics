"""Optional second step for a reviewed Genomes Metadata Fetcher CSV."""
import argparse
import csv
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile


def selected_accessions(source):
    with source.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle)
        if (rows.fieldnames or []).count("AssemblyAccession") != 1:
            raise ValueError("Expected one AssemblyAccession column")
        selected = {}
        for row in rows:
            acc = (row["AssemblyAccession"] or "").strip()
            if not re.fullmatch(r"GC[AF]_[0-9]{9}\.[1-9][0-9]*", acc):
                raise ValueError(f"Invalid versioned accession at line {rows.line_num}")
            selected[acc] = None
    if not selected:
        raise ValueError("No assemblies selected")
    return list(selected)


def verify_package(path, expected):
    with zipfile.ZipFile(path) as package:
        found = set()
        for entry in package.infolist():
            if entry.filename.endswith("_genomic.fna"):
                parts = entry.filename.split("/")
                if (len(parts) != 4 or parts[:2] != ["ncbi_dataset", "data"]
                        or not parts[3].startswith(parts[2] + "_") or not entry.file_size):
                    raise ValueError("Unexpected or empty genomic FASTA")
                found.add(parts[2])
        if found != set(expected):
            raise ValueError("FASTA accessions differ from the selection: "
                             + ", ".join(sorted(found.symmetric_difference(expected))))
        if package.testzip() is not None:
            raise ValueError("Failed ZIP integrity check")


def download(accessions, output):
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        manifest = Path(tmp) / "selected.txt"
        manifest.write_text("\n".join(accessions) + "\n", encoding="ascii")
        archive = Path(tmp) / "genomes.zip"
        subprocess.run(["datasets", "download", "genome", "accession",
                        "--inputfile", str(manifest), "--include", "genome",
                        "--filename", str(archive)], check=True)
        verify_package(archive, accessions)
        # Publish only after verification. Never replace a concurrent writer.
        os.link(archive, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Reviewed CSV, one selected assembly per row")
    parser.add_argument("--download", type=Path, metavar="OUTPUT.zip",
                        help="Download all listed assemblies. Otherwise preview offline.")
    args = parser.parse_args()
    try:
        accessions = selected_accessions(args.csv)
        print(f"{len(accessions)} unique assemblies")
        if args.download is None:
            print("\n".join(accessions))
            return
        download(accessions, args.download)
        print(f"Verified {args.download}")
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError,
            zipfile.BadZipFile) as exc:
        parser.exit(1, f"Download error: {exc}\n")


if __name__ == "__main__":
    main()
