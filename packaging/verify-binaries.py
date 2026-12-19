"""Check the native code shipped in an Intel Catalina app bundle."""

import re
import subprocess
import sys
from pathlib import Path


def version(value):
    return tuple(int(part) for part in (value + ".0.0").split(".")[:3])


bundle = Path(sys.argv[1])
macho_headers = {
    bytes.fromhex(header)
    for header in ("cffaedfe", "feedfacf", "cafebabe", "bebafeca", "cafebabf", "bfbafeca")
}
load_command = re.compile(
    r"cmd LC_(?:LOAD|LOAD_WEAK|REEXPORT|LOAD_UPWARD|LAZY_LOAD)_DYLIB"
    r"\s+cmdsize\s+\d+\s+name\s+(/\S+)"
)
count = 0
errors = []
for binary in sorted(bundle.rglob("*")):
    if binary.is_symlink() or not binary.is_file():
        continue
    with binary.open("rb") as stream:
        magic = stream.read(4)
    if magic not in macho_headers:
        continue
    # Java class files have the same magic as a universal Mach-O.
    if binary.suffix == ".class":
        continue
    count += 1
    output = subprocess.run(
        ["/usr/bin/otool", "-arch", "x86_64", "-l", str(binary)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    target = re.search(
        r"^\s*minos\s+(\S+)|LC_VERSION_MIN_MACOSX\s+cmdsize\s+\d+\s+version\s+(\S+)",
        output,
        re.M,
    )
    minimum = (target[1] or target[2]) if target else "unknown"
    if not target or version(minimum) > (10, 15, 7):
        errors.append(f"{binary.relative_to(bundle)} requires macOS {minimum}")
    # An upstream dylib ID or unused rpath is neither a dependency nor a load.
    for path in load_command.findall(output):
        if not path.startswith(("/usr/lib/", "/System/Library/")):
            errors.append(f"{binary.relative_to(bundle)} uses a build-machine path {path}")

if errors:
    sys.exit("\n".join(errors))
if not count:
    sys.exit("No Intel binaries found")
print(f"Checked {count} Mach-O binaries for Intel macOS 10.15.7 compatibility")
