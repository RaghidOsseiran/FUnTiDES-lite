"""Shared helpers for the measurements (bench_ppm.py, bench_seismos.py).

Everything here follows the annex "Méthodologie de mesure":
  - the reference configurations S, M, L are the project's (same as
    bench_slices.py and bench_quant.py): order 2, dt 0.001 s, timemax 1.5 s,
    one output every 100 steps, 50 / 100 / 200 elements per direction;
  - >= 5 repetitions, the cases of one repetition run in a rotated order, so
    no case always runs first or right after the same other case;
  - an untimed warm-up run pays the one-off CUDA/Kokkos costs;
  - median + min/max are reported, never a single value;
  - the machine, file system, build and command are recorded in env/.
Standard library only: the campaigns run on a remote machine.
"""

import csv
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# Reference configurations of the project (see bench_slices.py for the choice)
CONFIGS = {"S": 50, "M": 100, "L": 200}
REFERENCE = {"order": 2, "dt": 0.001, "timemax": 1.5, "interval": 100}
GPU_BYTES_PER_NODE = 21  # measured at order 2, only used to refuse a size


def add_common_args(ap, default_out):
    ap.add_argument("--outdir", type=Path, default=Path(default_out),
                    help="where runs and results go; its file system is what the write "
                         "times measure: use the same one as the other campaigns "
                         "(default: %(default)s)")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS), choices=list(CONFIGS),
                    help="reference configurations (default: all): "
                         + ", ".join(f"{k} = {v} elements per direction" for k, v in CONFIGS.items()))
    ap.add_argument("--sizes", type=int, nargs="+",
                    help="other sizes (elements per direction) instead of --configs")
    ap.add_argument("--reps", type=int, default=5, help="repetitions, >= 5 for the report (default: %(default)s)")
    ap.add_argument("--order", type=int, default=REFERENCE["order"])
    ap.add_argument("--dt", type=float, default=REFERENCE["dt"])
    ap.add_argument("--timemax", type=float, default=REFERENCE["timemax"])
    ap.add_argument("--interval", type=int, default=REFERENCE["interval"],
                    help="steps between two outputs (default: %(default)s, i.e. 15 outputs)")
    ap.add_argument("--semproxy", type=Path, default=REPO / "build" / "bin" / "semproxy")
    ap.add_argument("--resume", action="store_true",
                    help="reuse the runs of --outdir already finished with the same command")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the commands only")
    ap.add_argument("--no-warmup", action="store_true", help="skip the untimed warm-up run")


def finish_common_args(args):
    """Absolute paths (the proxy runs inside its run folder) and size labels."""
    args.outdir = args.outdir.expanduser().resolve()
    args.semproxy = args.semproxy.expanduser().resolve()
    if args.sizes is None:
        args.sizes = [CONFIGS[c] for c in dict.fromkeys(args.configs)]
    reference = all(getattr(args, k) == v for k, v in REFERENCE.items())
    by_size = {v: k for k, v in CONFIGS.items()}
    # a size is only called S/M/L when the rest of the configuration is the reference one
    args.labels = {s: (by_size[s] if s in by_size and reference else str(s)) for s in args.sizes}
    args.reference = reference
    if args.reps < 5:
        print(f"WARNING: --reps {args.reps} < 5, the annex asks for at least 5 runs per configuration")


def base_command(args, size, rundir):
    s = str(size)
    return [str(args.semproxy), "--ex", s, "--ey", s, "--ez", s, "-o", str(args.order),
            "--dt", str(args.dt), "--timemax", str(args.timemax),
            "--snapshots-interval", str(args.interval),
            "--seismograms-folder", str(rundir / "seismos"),
            "--metrics-file", str(rundir / "metrics.json")]


def rotated(cases, rep):
    """Cases of repetition `rep` (1-based), shifted by rep-1."""
    shift = (rep - 1) % len(cases)
    return cases[shift:] + cases[:shift]


# ----------------------------------------------------------------------------
# environment
# ----------------------------------------------------------------------------
def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"<{cmd!r} failed: {e}>"


def build_info(semproxy):
    """Build type and Kokkos backend from the CMake cache next to the binary."""
    cache = None
    for parent in semproxy.parents:
        if (parent / "CMakeCache.txt").is_file():
            cache = parent / "CMakeCache.txt"
            break
    lines = []
    if cache:
        keep = ("CMAKE_BUILD_TYPE:", "CMAKE_CXX_FLAGS_RELEASE:", "CMAKE_CUDA_COMPILER:",
                "ENABLE_CUDA:", "Kokkos_ARCH_", "Kokkos_ENABLE_CUDA:", "Kokkos_ENABLE_CUDA_UVM:",
                "Kokkos_ENABLE_OPENMP:", "Kokkos_ENABLE_SERIAL:", "USE_KOKKOS:")
        lines = [l for l in cache.read_text(errors="replace").splitlines()
                 if l.startswith(keep) and not l.endswith(":BOOL=OFF")]
    build_type = next((l.split("=", 1)[1] for l in lines if l.startswith("CMAKE_BUILD_TYPE:")), "")
    cuda = any(l.startswith("Kokkos_ENABLE_CUDA:") and l.endswith("ON") for l in lines)
    return cache, build_type, cuda, lines


def check_build(semproxy, allow_debug=False):
    if not semproxy.is_file():
        sys.exit(f"no proxy binary at {semproxy}: build it first (see scripts/README.md) "
                 "or pass --semproxy")
    cache, build_type, cuda, _ = build_info(semproxy)
    if build_type != "Release" and not allow_debug:
        sys.exit(f"the proxy was built with CMAKE_BUILD_TYPE='{build_type}' ({cache}): host code "
                 "without -O makes every host-side time meaningless. Reconfigure with "
                 "-DCMAKE_BUILD_TYPE=Release (or --allow-debug-build to run anyway)")
    if not cuda:
        print("WARNING: Kokkos is not built with CUDA: CPU-only results, say it in the report "
              "(no GPU <-> host transfers)")


def record_env(args, plan):
    env = args.outdir / "env"
    env.mkdir(parents=True, exist_ok=True)
    (env / "command.txt").write_text(" ".join([sys.executable] + sys.argv) + "\n")
    (env / "plan.json").write_text(json.dumps(plan, indent=2, default=str) + "\n")
    cache, build_type, _, lines = build_info(args.semproxy)
    sha = hashlib.sha256(args.semproxy.read_bytes()).hexdigest()
    (env / "build.txt").write_text(
        f"semproxy: {args.semproxy}\nsha256: {sha}\n"
        f"modified: {time.ctime(args.semproxy.stat().st_mtime)}\n"
        f"git: {sh(f'git -C {REPO} rev-parse --short HEAD')} on "
        f"{sh(f'git -C {REPO} rev-parse --abbrev-ref HEAD')}"
        f"{' (uncommitted changes)' if sh(f'git -C {REPO} status --porcelain --untracked-files=no') else ''}\n"
        f"kokkos: {sh(f'git -C {REPO}/external/kokkos describe --tags --always')}\n"
        f"cmake cache: {cache}\n" + "\n".join(lines) + "\n"
        f"nvcc: {sh('nvcc --version | tail -2 | head -1')}\n")
    (env / "machine.txt").write_text(
        f"host: {platform.node()}\ndate: {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n"
        f"python: {sys.version.split()[0]}\n"
        f"gpu:\n{sh('nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv')}\n"
        f"gpu processes at start (should be empty):\n"
        f"{sh('nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader')}\n"
        f"cpu:\n{sh('lscpu | head -20')}\n"
        f"cpu governor: {sh('cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor')}\n"
        f"load average at start: {sh('cat /proc/loadavg')}\n"
        f"other users logged in:\n{sh('who')}\n")
    (env / "filesystem.txt").write_text(sh(f"df -hT {args.outdir}") + "\n")
    (env / "pip_freeze.txt").write_text(sh(f"{sys.executable} -m pip freeze") + "\n")
    fs = sh(f"df -T {args.outdir} | tail -1 | awk '{{print $2}}'")
    print(f"output file system: {fs or 'unknown'} ({args.outdir})")
    if fs == "tmpfs":
        print("WARNING: tmpfs lives in RAM, the write times will not reflect a disk")
    return fs


def gpu_memory_mib():
    out = sh("nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits")
    try:
        return int(out.splitlines()[0])
    except (ValueError, IndexError):
        return None


def check_sizes(args):
    """Refuse sizes the proxy cannot index or the GPU cannot hold."""
    gpu = gpu_memory_mib()
    for size in args.sizes:
        nodes = (args.order * size + 1) ** 3
        if nodes > 2**31 - 1:
            sys.exit(f"size {size}: {nodes:.2e} nodes, more than the 2^31-1 the proxy can index")
        need = GPU_BYTES_PER_NODE * nodes / 2**20
        if gpu and need > 0.9 * gpu:
            sys.exit(f"size {size}: about {need:.0f} MiB of GPU memory for a {gpu} MiB GPU")


def warmup(args):
    if args.no_warmup or args.dry_run:
        return
    warm = args.outdir / "warmup"
    warm.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(args.semproxy), "--ex", "10", "--ey", "10", "--ez", "10",
                    "--timemax", "0.01", "--seismograms-folder", str(warm / "seismos"),
                    "--metrics-file", str(warm / "metrics.json")],
                   cwd=warm, capture_output=True)


# ----------------------------------------------------------------------------
# running
# ----------------------------------------------------------------------------
def run_proxy(cmd, rundir, resume, subdirs=()):
    """Run one proxy command in rundir; returns (metrics dict or None, status, reused).
    subdirs: folders created in rundir before the run (the proxy refuses a missing
    snapshot folder)."""
    text = " ".join(cmd) + "\n"
    if (resume and (rundir / "metrics.json").is_file() and (rundir / "command.txt").is_file()
            and (rundir / "command.txt").read_text() == text):
        return json.loads((rundir / "metrics.json").read_text()), "ok", True
    if rundir.exists():
        shutil.rmtree(rundir)
    rundir.mkdir(parents=True)
    for d in subdirs:
        (rundir / d).mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    with open(rundir / "stdout.txt", "w") as out, open(rundir / "stderr.txt", "w") as err:
        rc = subprocess.run(cmd, stdout=out, stderr=err, cwd=rundir).returncode
    wall = time.perf_counter() - t0
    if rc != 0 or not (rundir / "metrics.json").is_file():
        lines = ((rundir / "stderr.txt").read_text(errors="replace").strip().splitlines()
                 or (rundir / "stdout.txt").read_text(errors="replace").strip().splitlines()
                 or ["no output"])
        return None, f"exit {rc}: {lines[-1][:200]}", False
    # written last: a run without command.txt is never reused by --resume
    (rundir / "command.txt").write_text(text)
    m = json.loads((rundir / "metrics.json").read_text())
    m["wall_s"] = wall
    (rundir / "metrics.json").write_text(json.dumps(m, indent=2))
    return m, "ok", False


def allocated_bytes(path):
    """Space really taken on the file system (blocks), not the logical size."""
    if not path.exists():
        return 0
    return sum(p.stat().st_blocks * 512 for p in path.rglob("*") if p.is_file())


def drop_from_cache(paths):
    """Make the next read of these files a cold one, without root: write back
    (fsync) then ask the kernel to drop their clean pages (POSIX_FADV_DONTNEED).
    On NFS this empties the client cache; the server may still have the data
    in its own memory. Returns False if the platform cannot do it."""
    if not hasattr(os, "posix_fadvise"):
        return False
    for p in paths:
        fd = os.open(p, os.O_RDONLY)
        try:
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
    return True


class CsvLog:
    """runs.csv rewritten after every run: an interrupted campaign keeps its data."""

    def __init__(self, path):
        self.path, self.rows, self.fields = path, [], []

    def add(self, row):
        self.rows.append(row)
        # nested values (dicts) stay in memory only, their flat copies go to the file
        self.fields = list(dict.fromkeys(self.fields + [k for k, v in row.items()
                                                        if not isinstance(v, dict)]))
        with open(self.path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=self.fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.rows)


def write_csv(path, rows):
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ----------------------------------------------------------------------------
# statistics and formatting
# ----------------------------------------------------------------------------
def values(rows, key):
    out = []
    for r in rows:
        v = r.get(key)
        if v in ("", None):
            continue
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            pass
    return out


def stats(rows, key):
    """median, min, max, n of one column over the repetitions."""
    v = values(rows, key)
    if not v:
        return {"median": None, "min": None, "max": None, "n": 0}
    return {"median": statistics.median(v), "min": min(v), "max": max(v), "n": len(v)}


def add_stats(line, rows, key, name=None, scale=1.0):
    s = stats(rows, key)
    name = name or key
    for k in ("median", "min", "max"):
        line[f"{name}_{k}"] = None if s[k] is None else s[k] * scale
    return s


def fmt(v, unit=""):
    if v is None:
        return "n/a"
    if unit == "B":
        for u in ("B", "kB", "MB", "GB"):
            if abs(v) < 1000 or u == "GB":
                return f"{v:.3g} {u}"
            v /= 1000
    if unit == "s":
        if abs(v) < 1e-3:
            return f"{v * 1e6:.3g} µs"
        return f"{v * 1e3:.3g} ms" if abs(v) < 1 else f"{v:.3g} s"
    if unit == "%":
        return f"{v:.3g} %"
    return f"{v:.3g}"


def fmt_range(line, name, unit="s"):
    """'median [min, max]' of a column produced by add_stats."""
    m = line.get(f"{name}_median")
    if m is None:
        return "n/a"
    return f"{fmt(m, unit)} [{fmt(line[f'{name}_min'], unit)}, {fmt(line[f'{name}_max'], unit)}]"


def md_table(header, rows):
    cell = lambda c: str(c).replace("|", "/")  # noqa: E731  a "|" would split the cell
    lines = ["| " + " | ".join(cell(c) for c in header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)
