"""Prepare the five additional client logos from preserved official assets.

Run on macOS: python tools/prepare_client_logos.py
Only rasterizes and scales existing artwork; no downloads or runtime dependency.
"""
from pathlib import Path
import subprocess
import tempfile

def main():
    root = Path(__file__).resolve().parents[1]
    source = root / 'tools/logo-src/official'
    output = root / 'src/assets/logos'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pojia-logos-') as td:
        temp = Path(td)
        for name in ['cursor', 'opencode', 'qwen', 'cline', 'copilot']:
            path = source / (name + '.png')
            if name == 'copilot':
                # Octicons use the foreground color of their surrounding UI.
                svg = (source / 'copilot.svg').read_text()
                themed = temp / 'copilot.svg'
                themed.write_text(svg.replace('<svg ', '<svg fill="#ffffff" ', 1))
                path = temp / 'copilot.png'
                subprocess.run(['sips', '-s', 'format', 'png', '-z', '224', '224',
                                str(themed), '--out', str(path)],
                               check=True, stdout=subprocess.DEVNULL)
            subprocess.run(['sips', '-z', '56', '56', str(path), '--out', str(output / (name + '.png'))],
                           check=True, stdout=subprocess.DEVNULL)
            print(name + '.png: 56 × 56')


if __name__ == '__main__':
    main()
