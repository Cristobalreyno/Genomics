# Genomes Metadata Fetcher

A Python command-line tool for exporting public NCBI assembly metadata to CSV and Excel.
It combines Assembly summaries from Entrez Direct with Datasets reports, using the
versioned assembly accession as the key. The metadata command does not download sequence files.
An optional second command downloads selected assemblies.

## Install

Use a terminal with Conda on Linux or macOS. Clone the repository and enter its directory.
If you already extracted the release archive, open its directory and skip this step.

```sh
git clone https://github.com/Cristobalreyno/Genomics.git
cd Genomics
```

Create the environment once, then activate it in each new terminal:

```sh
conda env create -f environment.yml
conda activate get_ncbi_genomes_metadata
python Get_NCBI_genomes_metadata_V2.py --version
python Get_NCBI_genomes_metadata_V2.py --check
```

The offline check prints the Python interpreter and command paths. If a tool is missing,
check the active environment. For an existing installation, update it with
`conda env update -n get_ncbi_genomes_metadata -f environment.yml` and repeat the check.

The environment includes Python, pandas, xmltodict, openpyxl, Entrez Direct and
the NCBI Datasets CLI. Package availability varies by platform. For manual setup,
see [Entrez Direct](https://www.ncbi.nlm.nih.gov/books/NBK179288/) and
[NCBI Datasets](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/quickstarts/command-line-tools/).
The pip requirements file covers Python dependencies only.

## Offline checks

Use Python 3.10 or later. If you already created the Conda environment, skip the
first command. Tests use synthetic records in temporary directories. Expected
error and warning messages come from failure cases. The final line should be `OK`.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -v
```

These tests cover XML parsing, matching accessions, partial and total service
failures, duplicate rows, and preservation of existing spreadsheets. They do
not check network availability or the current NCBI response schema.

## Run

```sh
python Get_NCBI_genomes_metadata_V2.py Pantoea
```

The input is a genus name. The query uses the NCBI Organism field. The tool
requests a report for each unique accession. Large queries may take time.
The default is one worker. Use `--max-workers` responsibly and follow NCBI
usage policies. Each external command has a 180-second timeout.

## Optional second step: download selected assemblies

Save a CSV copy with only the rows you want, retaining the `AssemblyAccession`
header and version suffixes. Every row counts, even rows marked `missing`
or hidden by spreadsheet filters. Preview the unique accessions offline first.

```sh
python download_genomes.py selection.csv
python download_genomes.py selection.csv --download genomes.zip
```

The second command sends only the selected public accession IDs to NCBI
Datasets, not the CSV or local sequences. It requires the Datasets CLI in
the environment above. Use small selections and allow space for the entire
ZIP. The archive includes genomic FASTA files under `ncbi_dataset/data/`.
Before publishing the ZIP, the script checks its integrity and compares the
FASTA accession versions with your selection. An incomplete or mismatched
package fails without replacing existing files. Use an existing destination
directory on a filesystem supporting hard links. No extraction is performed.

## Interpret the output

Files are written in the current directory. If either table already exists,
the next pair uses a numeric suffix such as `_1`.

| File | Contents |
| --- | --- |
| `genomes_metadata.csv` | Assembly rows, report fields and `datasets_status` |
| `genomes_metadata.xlsx` | Same table when openpyxl is available |
| `error_log.txt` | Errors recorded during this run |
| `missing_metadata.log` | Failed accessions and reasons, created only on failure |

`ok` means a report matched the accession. Individual fields may still be empty.
`missing` means no matching report was available or the request failed. A blank
value is not evidence that a feature is absent. Review the logs before analysis.

| Exit code | Meaning |
| --- | --- |
| 0 | Export succeeded and all reports matched |
| 1 | Dependency, retrieval, parsing or export error. Check logs and any partial outputs. |
| 2 | Invalid command-line arguments. |
| 3 | Tables exported with missing reports. Check the missing metadata log. |

## Changes in 2.1

- Added `--check` for offline installation diagnostics and handled escaped XML metadata.
- Corrected dependency filenames and added Entrez Direct to the environment.
- Replaced shell command strings with argument lists and checked subprocess calls.
- Added support for compact XML summaries and multiple BioProject references.
- Preserved Assembly rows when no Datasets report matches. Added explicit status
  and a nonzero exit code for incomplete enrichment. Scripts calling version 2.0
  should check this change before upgrading.
- Added offline regression tests.

## Author and licence

Cristóbal Reyno · Universidad de La Frontera, Temuco, Chile.
Developed during doctoral research on freshwater bacterial genomics.
See [LICENSE](LICENSE) for the GNU General Public License, version 3.
