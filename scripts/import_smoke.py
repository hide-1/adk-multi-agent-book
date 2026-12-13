"""配布する Python ファイルを通常のモジュール名で import する。"""

from importlib import import_module
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    sources = list(root.glob("*.py"))
    for directory in ("common", "ch02", "ch04", "ch05", "ch06", "ch07", "ch08", "ch09", "scripts"):
        sources.extend((root / directory).rglob("*.py"))

    module_names = set()
    for source in sources:
        parts = source.relative_to(root).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        module_names.add(".".join(parts))

    for name in sorted(module_names):
        import_module(name)
    print(f"Import smoke: {len(sources)} Python files, {len(module_names)} modules")


if __name__ == "__main__":
    main()
