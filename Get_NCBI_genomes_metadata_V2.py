#!/usr/bin/env python3
"""
Improved Genomes Metadata Fetcher
Author: Cristobal Reyno
Version: 2.1
Description: Downloads and enriches genomic metadata from NCBI Assembly and Datasets, with extended retrieval while preserving previously obtained fields.
"""

import subprocess
import json
import logging
import concurrent.futures
import os
import sys
import shutil
import argparse
from pathlib import Path
from xml.parsers.expat import ExpatError
from xml.etree import ElementTree as ET

try:
    import xmltodict
    import pandas as pd
except ImportError as exc:
    sys.exit(f"Cannot import Python dependencies ({exc}). Activate the Conda environment "
             "or run python -m pip install -r requirements.txt.")

logger = logging.getLogger(__name__)
REQUIRED_TOOLS = ("esearch", "efetch", "datasets")


def check_install():
    """Inspect the active environment without contacting NCBI or creating files."""
    print(f"Python {sys.version.split()[0]}: {sys.executable}")
    print(f"pandas {pd.__version__}, xmltodict imported")
    try:
        import openpyxl
        print(f"openpyxl {openpyxl.__version__}")
    except ImportError:
        print("openpyxl missing: CSV output only")
    missing = []
    for name in REQUIRED_TOOLS:
        path = shutil.which(name)
        print(f"{name}: {path or 'NOT FOUND'}")
        if not path:
            missing.append(name)
    if missing:
        print("Activate the environment created from environment.yml. "
              "pip does not install Entrez Direct or NCBI Datasets.", file=sys.stderr)
        return 1
    return 0


def as_mapping(value):
    return value if isinstance(value, dict) else {}


def parse_meta(value):
    """Handle a nested Meta element or an escaped fragment of XML."""
    if isinstance(value, str) and value.lstrip().startswith("<"):
        try:
            return as_mapping(xmltodict.parse("<Meta>" + value + "</Meta>")["Meta"])
        except ExpatError:
            logger.warning("Ignoring malformed optional Meta fragment")
            return {}
    return as_mapping(value)


def setup_logger():
    logger.setLevel(logging.INFO)
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    log_filename = get_unique_filename("error_log.txt")
    file_handler = logging.FileHandler(log_filename)
    file_handler.setLevel(logging.ERROR)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger, log_filename


def get_unique_filename(filename):
    base, ext = os.path.splitext(filename)
    counter = 1
    new_filename = filename
    while os.path.exists(new_filename):
        new_filename = f"{base}_{counter}{ext}"
        counter += 1
    return new_filename


def run_tool(args, stdin=None):
    return subprocess.run(
        args, input=stdin, capture_output=True, text=True, check=True, timeout=180
    ).stdout


def parse_genomes(xml_data):
    """Read single, wrapped or concatenated EDirect summaries."""
    try:
        root = ET.fromstring(xml_data)
    except ET.ParseError:
        root = ET.fromstring("<batch>" + xml_data + "</batch>")
    if root.find(".//ERROR") is not None:
        raise ValueError("NCBI reported an error in the summary batch")
    genomes_data = []
    for node in root.iter("DocumentSummary"):
        genome = as_mapping(xmltodict.parse(ET.tostring(node))["DocumentSummary"])
        meta = parse_meta(genome.get("Meta"))
        if not genome or not (genome.get("AssemblyAccession") or "").strip():
            raise ValueError("Missing assembly accession")
        project_list = (genome.get("GB_BioProjects") or {}).get("Bioproj") or []
        if isinstance(project_list, dict):
            project_list = [project_list]
        projects = ";".join(p["BioprojectAccn"] for p in project_list
                            if isinstance(p, dict) and p.get("BioprojectAccn"))
        info = {
            'ID': genome.get('Id') or genome.get('@uid', ''),
            'AssemblyAccession': genome.get('AssemblyAccession', ''),
            'AssemblyName': genome.get('AssemblyName', ''),
            'Organism': genome.get('Organism', ''),
            'SpeciesName': genome.get('SpeciesName', ''),
            'SpeciesTaxid': genome.get('SpeciesTaxid', ''),
            'AssemblyType': genome.get('AssemblyType', ''),
            'AssemblyStatus': genome.get('AssemblyStatus', ''),
            'Coverage': genome.get('Coverage', ''),
            'ReleaseLevel': genome.get('ReleaseLevel', ''),
            'ReleaseType': genome.get('ReleaseType', ''),
            'SeqReleaseDate': genome.get('SeqReleaseDate', ''),
            'SubmitterOrganization': genome.get('SubmitterOrganization', ''),
            'BioSampleAccn': genome.get('BioSampleAccn', ''),
            'FtpPath_GenBank': genome.get('FtpPath_GenBank', ''),
            'FtpPath_RefSeq': genome.get('FtpPath_RefSeq', ''),
            'Synonym_Genbank': as_mapping(genome.get('Synonym')).get('Genbank', ''),
            'Synonym_RefSeq': as_mapping(genome.get('Synonym')).get('RefSeq', ''),
            'BioProject_Accn': projects,
            'AssemblyLevel': meta.get('assembly-level', ''),
            'BuscoTotalCount': as_mapping(genome.get('Busco')).get('TotalCount', ''),
            'TaxonomyCheckStatus': meta.get('taxonomy-check-status', ''),
            'LastMajorReleaseAccession': genome.get('LastMajorReleaseAccession', ''),
            'ChainId': genome.get('ChainId', ''),
            'RsUid': genome.get('RsUid', ''),
            'GbUid': genome.get('GbUid', ''),
            'Primary': genome.get('Primary', ''),
            'PartialGenomeRepresentation': genome.get('PartialGenomeRepresentation', ''),
            'PropertyList': genome.get('PropertyList', ''),
            'FtpPath_Assembly_rpt': genome.get('FtpPath_Assembly_rpt', ''),
            'FtpPath_Stats_rpt': genome.get('FtpPath_Stats_rpt', ''),
            'RefSeq_category': genome.get('RefSeq_category', ''),
            'AssemblyStatusSort': genome.get('AssemblyStatusSort', ''),
            'RepresentativeStatus': meta.get('representative-status', '')
        }

        stats = as_mapping(meta.get('Stats'))
        stats = stats.get('Stat') or []
        if isinstance(stats, dict):
            stats = [stats]

        for stat in stats:
            if not isinstance(stat, dict):
                continue
            cat = stat.get('@category', '')
            val = stat.get('#text') or ''
            if cat and val.lower() not in ['all', 'unplaced']:
                info[cat] = val

        genomes_data.append(info)
    if not genomes_data:
        raise ValueError("No DocumentSummary records")
    return genomes_data


def fetch_ncbi_data(genus):
    query = run_tool(["esearch", "-db", "assembly", "-query", genus + "[Organism]"])
    ids = run_tool(["efetch", "-format", "uid"], query).split()
    if not ids or not all(uid.isdigit() for uid in ids):
        raise ValueError("No valid assembly IDs returned")
    rows = []
    for start in range(0, len(ids), 200):
        batch = ids[start:start + 200]
        xml = run_tool(["efetch", "-db", "assembly", "-id", ",".join(batch),
                        "-format", "docsum"])
        parsed = parse_genomes(xml)
        if len(parsed) != len(batch):
            raise ValueError("Incomplete summary batch; no new table exported")
        rows.extend(parsed)
    return rows


def parse_report(report, accession):
    annotation_info = (report.get("annotation_info") or {})
    gene_counts = as_mapping(as_mapping(annotation_info.get("stats")).get("gene_counts"))

    assembly_info = (report.get("assembly_info") or {})
    biosample = (assembly_info.get("biosample") or {})
    attributes = {attr.get("name"): attr.get("value") for attr in (biosample.get("attributes") or []) if isinstance(attr, dict)}

    assembly_stats = (report.get("assembly_stats") or {})
    ani = (report.get("average_nucleotide_identity") or {})
    checkm = (report.get("checkm_info") or {})
    sample_ids_list = biosample.get("sample_ids") or []

    return {
        "accession": accession,
        # Original fields
        "annotation_method": annotation_info.get("method") or annotation_info.get("name"),
        "annotation_provider": annotation_info.get("provider"),
        "annotation_release_date": annotation_info.get("release_date"),
        "pipeline": annotation_info.get("pipeline"),
        "non_coding": gene_counts.get("non_coding"),
        "protein_coding": gene_counts.get("protein_coding"),
        "pseudogene": gene_counts.get("pseudogene"),
        "total_genes": gene_counts.get("total"),
        "assembly_method": assembly_info.get("assembly_method"),
        "sequencing_tech": assembly_info.get("sequencing_tech"),
        "gc_percent": assembly_stats.get("gc_percent"),
        "completeness": checkm.get("completeness"),
        "isolation_source": attributes.get("isolation_source"),
        "host": attributes.get("host"),
        "geo_loc_name": attributes.get("geo_loc_name"),
        "collected_by": attributes.get("collected_by"),
        "collection_date": attributes.get("collection_date"),
        "environmental_medium": attributes.get("environmental_medium"),
        # Additional Datasets fields
        "ds_assembly_level": assembly_info.get("assembly_level"),
        "ds_assembly_name": assembly_info.get("assembly_name"),
        "ds_assembly_status": assembly_info.get("assembly_status"),
        "ds_assembly_type": assembly_info.get("assembly_type"),
        "ds_bioproject_accession": assembly_info.get("bioproject_accession"),
        "ds_refseq_category": assembly_info.get("refseq_category"),
        "ds_assembly_release_date": assembly_info.get("release_date"),
        "ds_assembly_submitter": assembly_info.get("submitter"),
        "ds_biosample_accession": biosample.get("accession"),
        "ds_biosample_description": (biosample.get("description") or {}).get("title"),
        "ds_biosample_organism_name": (biosample.get("description") or {}).get("organism", {}).get("organism_name"),
        "ds_biosample_tax_id": (biosample.get("description") or {}).get("organism", {}).get("tax_id"),
        "ds_biosample_last_updated": biosample.get("last_updated"),
        "ds_biosample_package": biosample.get("package"),
        "ds_biosample_publication_date": biosample.get("publication_date"),
        "ds_biosample_strain": biosample.get("strain"),
        "ds_biosample_submission_date": biosample.get("submission_date"),
        "ds_sample_ids": ";".join([f"{item.get('label', item.get('db'))}:{item.get('value')}" for item in sample_ids_list]),
        "ds_contig_l50": assembly_stats.get("contig_l50"),
        "ds_contig_n50": assembly_stats.get("contig_n50"),
        "ds_gc_count": assembly_stats.get("gc_count"),
        "ds_number_of_contigs": assembly_stats.get("number_of_contigs"),
        "ds_number_of_scaffolds": assembly_stats.get("number_of_scaffolds"),
        "ds_scaffold_l50": assembly_stats.get("scaffold_l50"),
        "ds_scaffold_n50": assembly_stats.get("scaffold_n50"),
        "ds_total_number_of_chromosomes": assembly_stats.get("total_number_of_chromosomes"),
        "ds_total_sequence_length": assembly_stats.get("total_sequence_length"),
        "ds_total_ungapped_length": assembly_stats.get("total_ungapped_length"),
        "ds_ani_best": (ani.get("best_ani_match") or {}).get("ani"),
        "ds_ani_best_assembly": (ani.get("best_ani_match") or {}).get("assembly"),
        "ds_match_status": ani.get("match_status"),
        "ds_submitted_organism": ani.get("submitted_organism"),
        "ds_taxonomy_check_status": ani.get("taxonomy_check_status"),
        "ds_checkm_marker_set": checkm.get("checkm_marker_set"),
        "ds_checkm_version": checkm.get("checkm_version"),
        "ds_contamination": checkm.get("contamination"),
        "ds_completeness_percentile": checkm.get("completeness_percentile"),
        "ds_paired_accession": report.get("paired_accession"),
        "ds_source_database": report.get("source_database"),
    }


def fetch_datasets_metadata(accession):
    raw = run_tool(["datasets", "summary", "genome", "accession", accession])
    reports = json.loads(raw).get("reports") or []
    for report in reports:
        if isinstance(report, dict) and report.get("accession") == accession:
            return parse_report(report, accession)
    raise ValueError("No matching report")


def enrich(rows, workers, missing_path):
    """Fetch each accession once and preserve source order and row count."""
    keys = list(dict.fromkeys(row["AssemblyAccession"] for row in rows))
    extra = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(fetch_datasets_metadata, key): key for key in keys}
        for job in concurrent.futures.as_completed(jobs):
            key = jobs[job]
            try:
                extra[key] = job.result()
            except (ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as exc:
                logger.error("%s: %s", key, exc)
                with open(missing_path, "a", encoding="utf-8") as log:
                    log.write(f"{key}: {exc}\\n")
    blank = dict.fromkeys(parse_report({}, ""))
    output = []
    for row in rows:
        key = row["AssemblyAccession"]
        item = {**row, **extra.get(key, blank)}
        item.pop("accession")
        item["datasets_status"] = "ok" if key in extra else "missing"
        output.append(item)
    return pd.DataFrame(output)


def export_table(table):
    index = 0
    while True:
        stem = "genomes_metadata" + (f"_{index}" if index else "")
        csv_path, xlsx_path = Path(stem + ".csv"), Path(stem + ".xlsx")
        if not csv_path.exists() and not xlsx_path.exists():
            break
        index += 1
    table.to_csv(csv_path, mode="x", index=False)
    logger.info("Saved %s", csv_path)
    try:
        import openpyxl
    except ImportError:
        logger.warning("Excel output skipped: openpyxl is unavailable")
        return
    with xlsx_path.open("xb") as stream:
        table.to_excel(stream, engine="openpyxl", index=False)
    logger.info("Saved %s", xlsx_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export NCBI assembly metadata.")
    parser.add_argument("--check", action="store_true", help="Check installed dependencies offline")
    parser.add_argument("genus", nargs="?", help="Genus name")
    parser.add_argument("--version", action="version", version="2.1")
    parser.add_argument("--max-workers", type=int, default=1,
                        help="Concurrent Datasets calls (default: 1)")
    args = parser.parse_args(argv)
    if args.check:
        return check_install()
    if args.max_workers < 1 or not (args.genus or "").strip():
        parser.error("Provide a genus and a positive worker count")
    setup_logger()
    missing = [t for t in REQUIRED_TOOLS if not shutil.which(t)]
    if missing:
        logger.error("Missing from PATH: %s. Run with --check for details.", ", ".join(missing))
        return 1
    try:
        rows = fetch_ncbi_data(args.genus.strip())
        missing_path = get_unique_filename("missing_metadata.log")
        table = enrich(rows, args.max_workers, missing_path)
        export_table(table)
    except (OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
        logger.error("%s", exc)
        return 1
    count = (table["datasets_status"] == "missing").sum()
    if count:
        logger.warning("%s of %s rows lack enrichment. See %s", count, len(table), missing_path)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
