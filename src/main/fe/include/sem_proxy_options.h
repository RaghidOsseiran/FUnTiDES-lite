#pragma once

#include <cxxopts.hpp>
#include <stdexcept>
#include <string>
#include <filesystem>
#include <fstream>
#include "piloting.h"

class SemProxyOptions
{
 public:
  // Defaults
  int order = 2;
  int ex = 50, ey = 50, ez = 50;
  float lx = 2000.f, ly = 2000.f, lz = 2000.f;
  float srcx = 1010.f, srcy = 1010.f, srcz = 1010.f;
  float rcvx = 1410.f, rcvy = 1010.f, rcvz = 1010.f;
  std::string implem = "makutu";  // makutu|shiva
  std::string method = "sem";     // sem|dg
  std::string mesh = "cartesian";
  std::string receiver_positions_file = "";
  float dt = 0.001;
  float timemax = 1.5;
  bool autodt = false;
  // sponge boundaries parameters
  float boundaries_size = 0;
  bool surface_sponge = false;
  float taper_delta = 0.015;
  // Boolean to tell if the model is charged on nodes or on element
  bool isModelOnNodes = false;
  bool isElastic = false;

  bool useSnapshots = false;
  int snapshotsInterval = 10;
  std::string snapshotsFolder = ".";
  bool snapshotsUseCSV = 0;
  bool snapshotsUseHeaders = 0;

  /* Piloting */
  bool usePiloting = 0;
  std::string pilotingFile = Piloting::default_file;

  std::string seismogramsFolder = "seismograms_recording";

  // z-slices: written at every snapshot output step (same snapshotsInterval)
  bool useSlices = false;
  std::string slicesFolder = "slices";
  float sliceZ = srcz;  // default: source z

  // flush each snapshot/slice file to disk (fsync) inside the timed region
  bool syncWrites = false;
  std::string metricsFile = "metrics.json";

  // quantized snapshots (lossy compression), written at every snapshot output
  // step in their own folder; independent of --use-snapshots, so one run can
  // write the raw and the quantized version of exactly the same field
  std::string snapshotsQuant = "none";  // none|float32|float16|uint<N>, N in 2..16
  std::string quantWhere = "gpu";       // gpu|host: where min/max and mapping run
  std::string quantBounds = "snapshot"; // snapshot|symmetric|fixed
  float quantAmax = 0.f;                // bound A of [-A, A] for --quant-bounds fixed
  std::string quantFolder = "quant";

  bool useQuant() const { return snapshotsQuant != "none"; }

  // Number of bits of a "uint<N>" kind, 0 if kind is not of that form.
  static int quantUintBits(const std::string& kind)
  {
    if (kind.rfind("uint", 0) != 0 || kind.size() < 5 || kind.size() > 6) return 0;
    int bits = 0;
    for (std::size_t i = 4; i < kind.size(); ++i)
    {
      if (kind[i] < '0' || kind[i] > '9') return 0;
      bits = bits * 10 + (kind[i] - '0');
    }
    return bits;
  }

  int inSituInterval = 1;
  bool inSituStats = false;
  bool inSituQuart = false;

  void validate() const
  {
    if (order < 1) throw std::runtime_error("order must be >= 1");
    if (ex <= 0 || ey <= 0 || ez <= 0)
      throw std::runtime_error("ex/ey/ez must be > 0");
    if (lx <= 0 || ly <= 0 || lz <= 0)
      throw std::runtime_error("lx/ly/lz must be > 0");
    if (!receiver_positions_file.empty() && !std::ifstream(receiver_positions_file))
      throw std::runtime_error("The file does not exist");

    if (useSnapshots) {
      if (useSnapshots &&
        !(std::filesystem::exists(snapshotsFolder) && std::filesystem::is_directory(snapshotsFolder)))
        throw std::runtime_error("snapshot folder is incorrect");
    }

    // slices rely on the structured numbering i + j*nx + k*nx*ny
    if (useSlices && mesh != "cartesian")
      throw std::runtime_error("--use-slices requires --mesh cartesian");
    if (useSlices && snapshotsInterval <= 0)
      throw std::runtime_error("snapshots-interval must be > 0");

    if (useQuant())
    {
      const int bits = quantUintBits(snapshotsQuant);
      if (snapshotsQuant != "float32" && snapshotsQuant != "float16" &&
          (bits < 2 || bits > 16))
        throw std::runtime_error(
            "--snapshots-quant must be none, float32, float16 or uint<N> with "
            "N in 2..16 (e.g. uint8, uint12, uint16)");
      if (quantWhere != "gpu" && quantWhere != "host")
        throw std::runtime_error("--quant-where must be gpu or host");
      if (quantBounds != "snapshot" && quantBounds != "symmetric" &&
          quantBounds != "fixed")
        throw std::runtime_error(
            "--quant-bounds must be snapshot, symmetric or fixed");
      if (quantBounds == "fixed" && !(quantAmax > 0))
        throw std::runtime_error("--quant-bounds fixed requires --quant-amax > 0");
      // the header describes the grid by its x, y, z axes (i + j*nx + k*nx*ny)
      if (mesh != "cartesian")
        throw std::runtime_error("--snapshots-quant requires --mesh cartesian");
      if (snapshotsInterval <= 0)
        throw std::runtime_error("snapshots-interval must be > 0");
    }
  }

  // Bind CLI flags to this instance (no --help here)
  static void bind_cli(cxxopts::Options& opts, SemProxyOptions& o)
  {
    opts.add_options()("o,order", "Order of approximation",
                       cxxopts::value<int>(o.order))(
        "ex", "Number of elements on X (Cartesian mesh)",
        cxxopts::value<int>(o.ex))("ey",
                                   "Number of elements on Y (Cartesian mesh)",
                                   cxxopts::value<int>(o.ey))(
        "ez", "Number of elements on Z (Cartesian mesh)",
        cxxopts::value<int>(o.ez))("lx", "Domain size X (Cartesian)",
                                   cxxopts::value<float>(o.lx))(
        "ly", "Domain size Y (Cartesian)", cxxopts::value<float>(o.ly))(
        "lz", "Domain size Z (Cartesian)", cxxopts::value<float>(o.lz))(
        "implem", "Implementation: makutu|shiva",
        cxxopts::value<std::string>(o.implem))(
        "method", "Method: sem|dg", cxxopts::value<std::string>(o.method))(
        "mesh", "Mesh: cartesian|ucartesian",
        cxxopts::value<std::string>(o.mesh))(
        "dt", "Time step selection in s (default = 0.001s)",
        cxxopts::value<float>(o.dt))(
        "timemax", "Duration of the simulation in s (default = 1.5s)",
        cxxopts::value<float>(o.timemax))(
        "auto-dt", "Select automatique dt via CFL equation.",
        cxxopts::value<bool>(o.autodt))(
        "boundaries-size", "Size of absorbing boundaries (meters)",
        cxxopts::value<float>(o.boundaries_size))(
        "sponge-surface", "Considere the surface's nodes as non sponge nodes",
        cxxopts::value<bool>(o.surface_sponge))(
        "taper-delta", "Taper delta for sponge boundaries value",
        cxxopts::value<float>(o.taper_delta))(
        "is-model-on-nodes",
        "Boolean to tell if the model is charged on nodes (true) or on element "
        "(false)",
        cxxopts::value<bool>(o.isModelOnNodes))(
        "is-elastic", "Elastic simulation", cxxopts::value<bool>(o.isElastic))(
        "receiver-positions-file", "Receivers' positions",
        cxxopts::value<std::string>(o.receiver_positions_file))(
        "seismograms-folder", "Folder where the seismograms recording are stored", cxxopts::value<std::string>(o.seismogramsFolder)
        )
        ("use-snapshots", "Create snapshots of the simulation", cxxopts::value<bool>(o.useSnapshots))
        ("snapshots-interval", "Number of simulation steps between each snapshots", cxxopts::value<int>(o.snapshotsInterval))
        ("snapshots-folder", "Folder where the snapshots are stored", cxxopts::value<std::string>(o.snapshotsFolder))
        ("snapshots-use-headers", "Use headers for the snapshots points", cxxopts::value<bool>(o.snapshotsUseHeaders))
        ("snapshots-use-csv", "Use csv for the snapshots format", cxxopts::value<bool>(o.snapshotsUseCSV))
        ("use-slices", "Write a z-slice at every snapshot output step (snapshots-interval)", cxxopts::value<bool>(o.useSlices))
        ("slices-folder", "Folder where the slices are stored (created if missing)", cxxopts::value<std::string>(o.slicesFolder))
        ("slice-z", "z of the slice in m, snapped to the nearest node layer (default: source z)", cxxopts::value<float>(o.sliceZ))
        ("sync-writes", "fsync each snapshot/slice file after writing it (timed)", cxxopts::value<bool>(o.syncWrites))
        ("metrics-file", "JSON file where run timers and byte counts are written", cxxopts::value<std::string>(o.metricsFile))
        ("snapshots-quant", "Write quantized snapshots at every snapshot output step: none|float32|float16|uint<N> (N in 2..16, e.g. uint8, uint12, uint16)", cxxopts::value<std::string>(o.snapshotsQuant))
        ("quant-where", "Where the quantization runs: gpu (host reads only the reduced data) | host (host reads the full field)", cxxopts::value<std::string>(o.quantWhere))
        ("quant-bounds", "Bounds of the uint mapping: snapshot (min/max of each snapshot) | symmetric (+-max|p| of each snapshot) | fixed (+-quant-amax, clamped)", cxxopts::value<std::string>(o.quantBounds))
        ("quant-amax", "Amplitude A of the fixed bounds [-A, A] (--quant-bounds fixed)", cxxopts::value<float>(o.quantAmax))
        ("quant-folder", "Folder where the quantized snapshots are stored (created if missing)", cxxopts::value<std::string>(o.quantFolder))
        ("ins-interval", "In situ timestep interval (default 1)", cxxopts::value<int>(o.inSituInterval))
        ("ins-compute-stats", "Compute the stats of all values in-situ", cxxopts::value<bool>(o.inSituStats))
        ("ins-compute-quartiles", "Compute the values of quartiles (1st, 2nd, 3rd)", cxxopts::value<bool>(o.inSituQuart))

        ("piloting", "Create and read from a shared memory handle used by the piloting executable", cxxopts::value<bool>(o.usePiloting))
        ("piloting-file", "Filename for the piloting handle (default=\"" + Piloting::default_file + "\")", cxxopts::value<std::string>(o.pilotingFile))
    ;
  }
};
