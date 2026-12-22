# Genomes Metadata Fetcher

A Python command-line tool for exporting public NCBI assembly metadata to CSV and Excel.
It combines Assembly summaries from Entrez Direct with Datasets reports, using the
versioned assembly accession as the key. It does not download sequence files.

## Install

Use a terminal with Conda, in the directory containing this README.

```sh
conda env create -f environment.yml
conda activate get_ncbi_genomes_metadata
python Get_NCBI_genomes_metadata_V2.py --version
command -v esearch && command -v efetch && command -v datasets
```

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
| 2 | Invalid command-line arguments, or tables exported with missing reports. Check stderr. |

## Changes in 2.1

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
