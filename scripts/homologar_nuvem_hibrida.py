"""Discover live public metadata and optionally benchmark authorized inference."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sgi.cloud_hybrid import benchmark_cloud_agents, cloud_availability_diagnostics, refresh_cloud_catalog


def collect(folder, infer):
    snapshot = refresh_cloud_catalog(folder, probe_configured=infer)
    gateway = next((provider for provider in snapshot.providers if provider.id == 'openrouter'), None)
    report = {
        'catalog_checked_at': snapshot.updated_at,
        'catalog_sources': snapshot.sources_checked,
        'official_free_skus': [model.id for model in gateway.models]
        if gateway and gateway.source_feed == 'openrouter_official' else [],
    }
    if infer:
        report['diagnostics'] = cloud_availability_diagnostics(folder, live=True)
        report['benchmark'] = benchmark_cloud_agents(folder)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--infer', action='store_true',
                        help='Autoriza inferência com exercícios públicos e as credenciais da base selecionada.')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    data_dir = args.data_dir
    if data_dir is None and args.infer:
        data_dir = Path(os.environ.get('PORTAL_SGI_DATA', str(Path.home() / '.portal_sgi')))
    if data_dir is None:
        with TemporaryDirectory(prefix='sgi-nuvem-') as directory:
            report = collect(Path(directory), False)
    else:
        report = collect(data_dir, args.infer)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + '\n', encoding='utf-8')
    else:
        print(rendered)


if __name__ == '__main__':
    main()
