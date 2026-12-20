"""Build an offline HTML replay from actual saved MPI/serial snapshots."""
import argparse
import base64
import csv
import json
from pathlib import Path
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    folder = args.directory
    metadata = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    with np.load(folder / 'snapshots.npz', allow_pickle=False) as saved:
        frames, steps = saved['frames'], saved['steps'].tolist()
    payload = {'rows':int(frames.shape[1]), 'cols':int(frames.shape[2]), 'steps':steps,
               'frames':base64.b64encode(frames.tobytes()).decode('ascii'),
               'boundaries':metadata.get('row_starts', [0])[1:], 'meta':metadata,
               'history':list(csv.DictReader((folder / 'history.csv').open()))}
    template = Path(__file__).with_name('viewer_template.html').read_text(encoding='utf-8')
    html = template.replace('/*SIMULATION_DATA*/null', json.dumps(payload).replace('<', '\\u003c'))
    (folder / 'viewer.html').write_text(html, encoding='utf-8')
    print(f'Offline replay: {(folder / "viewer.html").resolve()}')


if __name__ == '__main__':
    main()

