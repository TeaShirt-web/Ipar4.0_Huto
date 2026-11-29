#!/usr/bin/env bash
# Az ábrák újrarenderelése a forrásokból (Graphviz: .dot, Mermaid CLI: .mmd).
# Kell hozzá: graphviz (dot) és @mermaid-js/mermaid-cli (mmdc). A PNG/SVG-k a repóban is megvannak.
set -euo pipefail
cd "$(dirname "$0")"
for f in *.dot; do dot -Tpng -Gdpi=150 "$f" -o "${f%.dot}.png"; dot -Tsvg "$f" -o "${f%.dot}.svg"; done
for f in *.mmd; do mmdc -i "$f" -o "${f%.mmd}.png" -s 2 -b white; mmdc -i "$f" -o "${f%.mmd}.svg" -b white; done
echo "Kész."
