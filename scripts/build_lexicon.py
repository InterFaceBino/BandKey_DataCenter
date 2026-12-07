"""Build a full TSV lexicon from a directory of versioned changes."""

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_lines(path):
    if not path.exists():
        return
    with path.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            line = line.rstrip("\r\n")
            if line.strip():
                yield number, line


def build_lexicon(history, output):
    releases = {}
    for directory in history.iterdir():
        if not directory.is_dir() or directory.name.startswith("."):
            continue
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", directory.name):
            raise ValueError(f"无效版本目录：{directory}")
        parts = list(map(int, directory.name.split(".")))
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        version = tuple(parts)
        if version in releases:
            raise ValueError(f"版本重复：{releases[version].name} 和 {directory.name}")
        releases[version] = directory
    if not releases:
        raise ValueError("没有词库版本")

    entries = {}
    output = output.resolve()
    for version, directory in sorted(releases.items()):
        additions = directory / "upsert.tsv"
        deletions = directory / "delete.txt"
        if not additions.is_file() and not deletions.is_file():
            raise ValueError(f"版本缺少变更文件：{directory}")
        if output in (additions.resolve(), deletions.resolve()):
            raise ValueError("输出路径不能覆盖版本源文件")
        for number, line in read_lines(additions):
            word = line.split("\t", 1)[0].strip()
            if not word:
                raise ValueError(f"{additions}:{number} 缺少词条")
            entries[word] = line
        for number, line in read_lines(deletions):
            if "\t" in line:
                raise ValueError(f"{deletions}:{number} 每行只能填写一个词条")
            entries.pop(line.strip(), None)

    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
    ) as target:
        temporary = Path(target.name)
        try:
            for line in entries.values():
                target.write(line + "\n")
            target.close()
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)

    return {"version": releases[max(releases)].name, "count": len(entries)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        release = build_lexicon(args.history, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(release))


if __name__ == "__main__":
    main()
