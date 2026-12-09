from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

__all__ = ["PROJECT_ROOT", "SRC_DIR"]
