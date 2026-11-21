"""
Lint all Src/.* and Inc/*.h files of current CMSIS project

Input parameter : path to *.csolution.yml file of current CMSIS project

Cross-platform (macOS / Windows / Linux). Finds the real LLVM clang-tidy
binary automatically — Python wrapper scripts (e.g. from the clang-tidy
PyPI package) are detected and skipped.

Override the binary path via the CLANG_TIDY environment variable:
    macOS:   export CLANG_TIDY=/opt/homebrew/opt/llvm/bin/clang-tidy
    Windows: set CLANG_TIDY=C:\\Program Files\\LLVM\\bin\\clang-tidy.exe
    Linux:   export CLANG_TIDY=/usr/lib/llvm-18/bin/clang-tidy
"""
import json
import os
import platform
import shutil
import sys
import yaml
import subprocess
from logger import logger
from typing import Optional, List, TextIO

def exit_on_error(s) -> None :
    txt = f"Error: {s}"
    print(txt, file=sys.stderr, flush=True)
    logger.log(txt)
    logger.close()
    sys.exit(1)

def assert_is_dir(path: str) -> None:
    """
    Checks if the given path is a directory.
    If this check fails, the program stops with an error message
    Args:
        path (str): The path to check.
    """
    if not os.path.exists(path):
        exit_on_error(f"Path '{path}' does not exist.")
    if not os.path.isdir(path):
        exit_on_error(f"Path '{path}' is not a directory.")

def is_real_binary(path: str) -> bool:
    """
    Checks whether the file at path is a real executable binary (ELF / Mach-O / PE)
    and not a text-based wrapper script (e.g. a Python launcher from pip).
    """
    try:
        with open(path, "rb") as f:
            head = f.read(512)
    except OSError:
        return False
    # Text / script files start with a shebang or contain Python references
    if head.startswith(b"#!"):
        return False
    if b"python" in head.lower():
        return False
    # Real binary magic numbers: ELF (Linux), Mach-O 64 (macOS), PE (Windows "MZ")
    return (
        head.startswith(b"\x7fELF")                       # Linux ELF
        or head.startswith(b"\xcf\xfa\xed\xfe")            # Mach-O 64 LE
        or head.startswith(b"\xfe\xed\xfa\xcf")            # Mach-O 64 BE
        or head.startswith(b"\xca\xfe\xba\xbe")            # Mach-O universal / Java
        or head.startswith(b"MZ")                          # Windows PE
    )

def clang_tidy_runs(path: str) -> bool:
    """Returns True if `path --version` succeeds and reports an LLVM/clang version."""
    try:
        r = subprocess.run(
            [path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=15,
        )
        out = (r.stdout + r.stderr).lower()
        return r.returncode == 0 and ("llvm" in out or "clang" in out)
    except Exception:
        return False

def find_clang_tidy() -> str:
    """
    Finds a working, real clang-tidy binary across macOS, Windows and Linux.

    Search order:
      1. $CLANG_TIDY environment variable
      2. Well-known install locations per platform (Homebrew, LLVM installer, apt)
      3. `shutil.which("clang-tidy")` and versioned names clang-tidy-14..clang-tidy-25

    Every candidate is verified: it must be a real binary (not a Python wrapper)
    and `clang-tidy --version` must succeed.
    """
    candidates: List[str] = []
    system = platform.system()

    # 1. Environment override
    env_path = os.environ.get("CLANG_TIDY")
    if env_path:
        candidates.append(env_path)

    # 2. Well-known install locations
    if system == "Darwin":
        candidates += [
            "/opt/homebrew/opt/llvm/bin/clang-tidy",       # Homebrew Apple Silicon
            "/usr/local/opt/llvm/bin/clang-tidy",          # Homebrew Intel
            "/opt/homebrew/bin/clang-tidy",
            "/usr/local/bin/clang-tidy",
        ]
    elif system == "Windows":
        candidates += [
            os.path.expandvars(r"C:\Program Files\LLVM\bin\clang-tidy.exe"),
            os.path.expandvars(r"C:\Program Files (x86)\LLVM\bin\clang-tidy.exe"),
        ]
        # Scoop / Chocolatey default locations
        candidates += [
            os.path.expandvars(r"%USERPROFILE%\scoop\apps\llvm\current\bin\clang-tidy.exe"),
            os.path.expandvars(r"C:\ProgramData\chocolatey\bin\clang-tidy.exe"),
        ]
    elif system == "Linux":
        # apt / yum install versioned binaries under /usr/lib/llvm-XX/bin
        for ver in range(25, 13, -1):
            candidates.append(f"/usr/lib/llvm-{ver}/bin/clang-tidy")
        candidates += [
            "/usr/bin/clang-tidy",
            "/usr/local/bin/clang-tidy",
            "/snap/bin/clang-tidy",
        ]

    # 3. PATH lookup — unversioned and versioned names
    for name in ["clang-tidy"] + [f"clang-tidy-{v}" for v in range(25, 13, -1)]:
        w = shutil.which(name)
        if w:
            candidates.append(w)

    # Verify each candidate
    seen = set()
    for cand in candidates:
        cand = os.path.normpath(cand)
        if cand in seen:
            continue
        seen.add(cand)
        if not os.path.isfile(cand):
            continue
        if not is_real_binary(cand):
            logger.log(f"Skipping {cand}: not a real binary (Python wrapper or script?)")
            continue
        if clang_tidy_runs(cand):
            try:
                v = subprocess.run([cand, "--version"], capture_output=True, text=True, timeout=15)
                first_line = v.stdout.strip().splitlines()[0] if v.stdout.strip() else ""
            except Exception:
                first_line = ""
            logger.log(f"Using clang-tidy: {cand}  ({first_line})")
            return cand
        else:
            logger.log(f"Skipping {cand}: --version did not return an LLVM/clang version")

    exit_on_error(
        "Could not find a working clang-tidy binary on this system.\n"
        "Please install LLVM (https://llvm.org) and make sure clang-tidy is available, e.g.:\n"
        "  macOS:   brew install llvm          then: export CLANG_TIDY=/opt/homebrew/opt/llvm/bin/clang-tidy\n"
        "  Windows: install LLVM from llvm.org then: set CLANG_TIDY=C:\\Program Files\\LLVM\\bin\\clang-tidy.exe\n"
        "  Linux:   sudo apt install llvm      then: export CLANG_TIDY=/usr/lib/llvm-18/bin/clang-tidy\n"
        "Alternatively, put clang-tidy on your PATH (but avoid the clang-tidy PyPI pip package,\n"
        "which installs a Python wrapper that may not work)."
    )
    return ""  # unreachable — exit_on_error calls sys.exit

def extract_target_build_type(file_path):
    """
    Liest aus der *.csolution.yml-Datei den Build Type aus 
    Args:
        file_path (str): Pfad zur *.csolution.yml-Datei.
    Returns:
        Der Build Type - in der Regel Release oder Debug
        Existiert kein eindeutiger Build Type, wird das Programm mit einer Fehlermeldung beendet
    """
    try:
        with open(file_path, 'r') as file:
            data = yaml.safe_load(file)

        # Bestimmung des default Build Type, was der erste Eintrag unter build-types ITSboard
        build_type = data.get("solution").get("build-types")[0].get("type")
   
        # Überschreibe ggf. default Build Type durch project-context Einstellung
        proj_context_list = []
        for target_type in data.get("solution").get("target-types"):
            if "target-set" in target_type:
                for target in target_type.get("target-set"):
                    if "images" in target:
                        for image in target.get("images"):
                            proj_context_list.append(image.get("project-context"))

        assert len(proj_context_list) <= 1 # nur ein project-context erwartet
        if len(proj_context_list) == 1:
            assert '.' in proj_context_list[0] # project-context endet mit Build Type
            # Extrahiere den Teilstring, der den Build Typ festlegt
            build_type = proj_context_list[0].split(".")[-1]

        return build_type

    except FileNotFoundError:
        exit_on_error(f"File '{file_path}' not found.")
    except yaml.YAMLError as e:
        exit_on_error(f"Parsing YAML-file {e} failed.")
    except Exception as e:
        exit_on_error(f"Unexpected format of file {file_path}: {e}")

def apply_clang_tidy(clang_tidy_bin: str, cmsis_comp_cmds_dir: str, dir: str, extension: str) -> None:
    """
    Applies clang-tidy to all files in directory dir with the given extension.

    Args:
        clang_tidy_bin:     Absolute path to the verified clang-tidy binary.
        cmsis_comp_cmds_dir: Directory containing compile_commands.json.
        dir:                Directory to scan recursively for files.
        extension:          File extension to match (e.g. ".c", ".h").
    """
    # Check if the directory exists and is a directory
    assert_is_dir(dir)

    # Find all files with the specified extension in the directory (recursively)
    matching_files = []
    for root, _, files in os.walk(dir):
        for file in files:
            if file.endswith(extension):
                matching_files.append(os.path.join(root, file))

    if not matching_files:
        exit_on_error(f"No files with extension '{extension}' found in '{dir}'.")

    # Apply clang-tidy to each file
    for file_path in matching_files:
        try:
            logger.log(f"Linting {file_path}.")
            result = subprocess.run(
                [clang_tidy_bin, "-p", cmsis_comp_cmds_dir, file_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True
            )
            if len(result.stdout) != 0 and not result.stdout.isspace():
                logger.log(result.stdout)
                logger.log("\n")
            # logger.log(result.stderr)
        
        except subprocess.CalledProcessError as e:
            stderr_txt = e.stderr if isinstance(e.stderr, str) else (e.stderr or b"").decode("utf-8", "replace")
            exit_on_error(f"Failed to lint {file_path}: {stderr_txt}")

if __name__ == "__main__":
    # Check first parameter
    if len(sys.argv) != 2:
        exit_on_error("Path to csolution.yml file of current CMSIS expected\n" +
                      "as first argument.");
    csolution_file = sys.argv[1]
    cmsis_proj_dir = os.path.dirname(csolution_file)
    assert_is_dir(cmsis_proj_dir)
    log_file = os.path.join(cmsis_proj_dir, "clang_tidy_result.txt")
    logger.add_file(log_file)
    cmsis_proj_name = os.path.basename(cmsis_proj_dir)
    build_type = extract_target_build_type(csolution_file)
    cmsis_comp_cmds_dir = os.path.join(cmsis_proj_dir, "out", cmsis_proj_name, "ITSboard", build_type)
    cmsis_comp_cmds = os.path.join(cmsis_comp_cmds_dir, "compile_commands.json")
    if not os.path.exists(cmsis_comp_cmds):
        exit_on_error("Please build the CMSIS project before linting.")

    # Find the real clang-tidy binary (cross-platform, skips Python wrappers)
    clang_tidy_bin = find_clang_tidy()

    # Start linting
    apply_clang_tidy(clang_tidy_bin, cmsis_comp_cmds_dir, os.path.join(cmsis_proj_dir, "Inc"), ".h")
    apply_clang_tidy(clang_tidy_bin, cmsis_comp_cmds_dir, os.path.join(cmsis_proj_dir, "Src"), ".c")
    logger.log("Linting of CMSIS project " + cmsis_proj_dir + " done.")
    logger.close()

    


# EOF
