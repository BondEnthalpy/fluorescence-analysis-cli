#!/bin/bash
# Install tif-fluorescence skill for Claude Code
# Usage: bash install_skill.sh [project_dir]
#
# This installs:
#   1. SKILL.md -> ~/.agents/skills/tif-fluorescence/
#   2. Symlink  -> ~/.claude/skills/tif-fluorescence
#   3. Scripts  -> project_dir (default: current directory)
#   4. Python dependencies (including nd2 support)

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="${1:-.}"
SKILL_NAME="tif-fluorescence"

echo "=== Installing tif-fluorescence skill (with ND2 support) ==="

# 1. Install skill definition
SKILL_DIR="$HOME/.agents/skills/$SKILL_NAME"
mkdir -p "$SKILL_DIR"
cp "$SCRIPT_DIR/SKILL.md" "$SKILL_DIR/SKILL.md" 2>/dev/null || \
    cp "$SCRIPT_DIR/../.agents/skills/$SKILL_NAME/SKILL.md" "$SKILL_DIR/SKILL.md" 2>/dev/null || \
    { echo "Error: SKILL.md not found"; exit 1; }
echo "Skill definition -> $SKILL_DIR/SKILL.md"

# 2. Enable skill via symlink
mkdir -p "$HOME/.claude/skills"
ln -sf "../../.agents/skills/$SKILL_NAME" "$HOME/.claude/skills/$SKILL_NAME"
echo "Skill enabled    -> ~/.claude/skills/$SKILL_NAME"

# 3. Copy analysis scripts to project directory
mkdir -p "$PROJECT_DIR"
for f in analyze_tif.py run_all.py convert_nd2.py pipeline.py requirements.txt; do
    if [ -f "$SCRIPT_DIR/$f" ]; then
        cp -f "$SCRIPT_DIR/$f" "$PROJECT_DIR/$f" 2>/dev/null || true
        echo "Script copied    -> $PROJECT_DIR/$f"
    fi
done

# 4. Install Python dependencies
echo ""
echo "Installing Python dependencies (including nd2 for ND2 file support)..."
pip install tifffile opencv-python-headless matplotlib numpy pandas nd2 2>&1 | tail -1

echo ""
echo "=== Installation complete ==="
echo ""
echo "Usage:"
echo "  # Single file analysis"
echo "  cd $PROJECT_DIR"
echo "  python analyze_tif.py <file.tif>"
echo ""
echo "  # Batch analysis"
echo "  python run_all.py --tif-dir <tif_folder>"
echo ""
echo "  # ND2 to OME-TIFF conversion"
echo "  python convert_nd2.py <nd2_dir> <output_dir>"
echo ""
echo "  # Full pipeline: ND2 -> OME-TIFF -> Analysis -> Report"
echo "  python pipeline.py <nd2_dir> <output_dir>"
echo ""
echo "  # In Claude Code, use: /tif-fluorescence"
