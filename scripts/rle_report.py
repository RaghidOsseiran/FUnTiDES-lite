import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import quant_tools as qt

def stream_size(sym, w, delta=False):
    stream, _ = qt.rle_encode(sym, w, delta)
    return min(len(stream), sym.size * w)

def cmd_curve(args):
    files = qt.find_quant(args.quant_dir)
    g = json.loads((Path(args.quant_dir) / "quant-header.json").read_text())
    src = np.array([g["x"][len(g["x"]) // 2], g["y"][len(g["y"]) // 2], g["z"][len(g["z"]) // 2]])
    X, Y, Z = np.meshgrid(np.asarray(g["x"]), np.asarray(g["y"]), np.asarray(g["z"]), indexing="ij")
    rows = []
    for step in sorted(files):
        h, stored = qt.read_stored(files[step])
        raw = (h["n_values"] * h["bits"] + 7) // 8
        out = h["payload_bytes"]
        p = qt.dequantize(h, stored)
        nonzero = float(np.count_nonzero(p)) / p.size
        t = (step + 1) * g["dt"]
        r = args.speed * t
        sphere = float(np.mean((X - src[0]) ** 2 + (Y - src[1]) ** 2 + (Z - src[2]) ** 2 <= r * r))
        rows.append([step, t, raw, out, raw / out, h["encoding"], nonzero, sphere])
    print(f"{'step':>6} {'t (s)':>7} {'raw':>9} {'stream':>9} {'ratio':>9} {'enc':>3} "
          f"{'nodes!=0':>9} {'swept':>7}")
    for r in rows:
        print(f"{r[0]:>6d} {r[1]:>7.3f} {r[2]:>9d} {r[3]:>9d} {r[4]:>9.2f} {r[5]:>3d} "
              f"{r[6]:>9.3f} {r[7]:>7.3f}")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["step", "t", "raw_bytes", "stream_bytes", "ratio", "encoding",
                        "nonzero_fraction", "swept_fraction"])
            w.writerows(rows)
    if args.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.semilogy([r[1] for r in rows], [r[4] for r in rows], "o-", label="compression ratio")
        ax.axhline(1, color="grey", lw=0.8)
        ax.set_xlabel("t (s)")
        ax.set_ylabel("raw bytes / stream bytes")
        ax2 = ax.twinx()
        ax2.plot([r[1] for r in rows], [r[6] for r in rows], "s--", color="C1", label="nodes != 0")
        ax2.plot([r[1] for r in rows], [r[7] for r in rows], ":", color="C2",
                 label=f"swept by r = {args.speed:g} t")
        ax2.set_ylabel("fraction of the nodes")
        ax2.set_ylim(0, 1.05)
        fig.legend(loc="lower left", bbox_to_anchor=(0.1, 0.5), fontsize=8)
        fig.tight_layout()
        fig.savefig(args.png, dpi=130)
        print(f"written {args.png}")


# ----------------------------------------------------------------------------
def morton_order(nx, ny, nz):
    """Permutation: position in Z-order -> index i + j*nx + k*nx*ny."""
    def spread(v):
        r = np.zeros_like(v)
        for b in range(11):
            r |= ((v >> b) & 1) << (3 * b)
        return r
    k, j, i = np.meshgrid(np.arange(nz), np.arange(ny), np.arange(nx), indexing="ij")
    code = spread(i) | (spread(j) << 1) | (spread(k) << 2)
    return np.argsort(code.ravel(), kind="stable")


def orders_of(nx, ny, nz):
    idx = np.arange(nx * ny * nz).reshape(nz, ny, nx)  # [k, j, i]
    snake = idx.copy()
    snake[:, 1::2, :] = snake[:, 1::2, ::-1]  # every other line reversed
    snake[1::2, :, :] = snake[1::2, ::-1, :]  # every other plane reversed
    return {
        "x fastest (native)": np.arange(idx.size),
        "y fastest": idx.transpose(0, 2, 1).ravel(),
        "z fastest": idx.transpose(1, 2, 0).ravel(),
        "Morton (Z-order)": morton_order(nx, ny, nz),
        "snake (x fastest)": snake.ravel(),
    }


def load_snaps(raw_dir, n):
    raw = qt.find_raw(raw_dir)
    return [(s, qt.read_raw(raw[s], n)) for s in sorted(raw)]


def cmd_orders(args):
    g = json.loads(Path(args.header).read_text())
    nx, ny, nz = g["nx"], g["ny"], g["nz"]
    n = nx * ny * nz
    k, bits = qt.parse_kind(args.kind)
    w = qt.symbol_bytes(k, bits)
    orders = orders_of(nx, ny, nz)
    snaps = load_snaps(args.raw_dir, n)
    variants = list(orders) + ["temporal delta (x fastest)"]
    tot = {v: {"rle": 0, "delta": 0} for v in variants}
    rawb = 0
    prev = None
    print(f"{args.kind}, bounds {args.bounds}: ratio vs the raw payload\n")
    print(f"{'step':>6} " + " ".join(f"{v[:18]:>19}" for v in variants))
    for step, p in snaps:
        h, st = qt.quantize(p, args.kind, args.bounds, args.amax, step)
        sym = qt.stored_to_symbols(h, st).astype(np.uint64)
        raw = (n * bits + 7) // 8 if k == qt.KIND_UINT else n * w
        rawb += raw
        cells = []
        for v in variants:
            if v in orders:
                s = sym[orders[v]]
                a, b = stream_size(s, w), stream_size(s, w, True)
            else:  # same node, previous snapshot
                m = (1 << (8 * w)) - 1
                s = (sym - (prev if prev is not None else 0)) & np.uint64(m)
                a, b = stream_size(s, w), stream_size(s, w)
            tot[v]["rle"] += a
            tot[v]["delta"] += b
            cells.append(f"{raw / a:>19.2f}")
        prev = sym
        print(f"{step:>6d} " + " ".join(cells))
    print("\nwhole run, ratio vs the raw payload [plain RLE | delta with the previous node]:")
    for v in variants:
        extra = "" if v.startswith("temporal") else f" | {rawb / tot[v]['delta']:7.3f}"
        print(f"  {v:<28} {rawb / tot[v]['rle']:7.3f}{extra}")


# ----------------------------------------------------------------------------
def cmd_combos(args):
    g = json.loads(Path(args.header).read_text())
    n = g["nx"] * g["ny"] * g["nz"]
    snaps = load_snaps(args.raw_dir, n)
    print(f"bounds {args.bounds}, {len(snaps)} snapshots, raw float32 = {4 * n * len(snaps)} bytes\n")
    print(f"{'kind':<8} {'stage':<10} {'bytes':>12} {'ratio vs f32':>13} {'RMSE/max|p|':>12} "
          f"{'maxerr/max|p|':>14}")
    for kind in args.kinds:
        sizes = {"none": 0, "rle": 0, "delta+rle": 0}
        se, gmax, maxerr = 0.0, 0.0, 0.0
        for step, p in snaps:
            h, st = qt.quantize(p, kind, args.bounds, args.amax, step)
            if h["kind"] == qt.KIND_UINT:
                st = qt.unpack_bits(qt.pack_bits(st, h["bits"]), p.size, h["bits"])
            rec = qt.dequantize(h, st)
            amax, rmse, me = qt.errors(p, rec)
            se += rmse ** 2 * p.size
            gmax, maxerr = max(gmax, amax), max(maxerr, me)
            for stage, (rle, delta) in {"none": (False, False), "rle": (True, False),
                                        "delta+rle": (True, True)}.items():
                sizes[stage] += qt.HEADER.size + len(qt.encode_payload(h, st, rle, delta)[1])
        rmse_run = np.sqrt(se / (n * len(snaps))) / gmax
        for stage, b in sizes.items():
            print(f"{kind:<8} {stage:<10} {b:>12d} {4 * n * len(snaps) / b:>13.3f} "
                  f"{rmse_run:>12.3e} {maxerr / gmax:>14.3e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("curve")
    s.add_argument("quant_dir")
    s.add_argument("--png")
    s.add_argument("--csv")
    s.add_argument("--speed", type=float, default=1500.0, help="wave speed of the model (m/s)")
    s.set_defaults(func=cmd_curve)
    for name, fn in (("orders", cmd_orders), ("combos", cmd_combos)):
        s = sub.add_parser(name)
        s.add_argument("raw_dir")
        s.add_argument("header")
        s.add_argument("--bounds", default="symmetric", choices=["snapshot", "symmetric", "fixed"])
        s.add_argument("--amax", type=float)
        if name == "orders":
            s.add_argument("--kind", default="uint8")
        else:
            s.add_argument("--kinds", nargs="+", default=["float16", "uint8", "uint12", "uint16"])
        s.set_defaults(func=fn)
    args = ap.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()