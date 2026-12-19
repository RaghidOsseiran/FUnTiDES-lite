//************************************************************************
//   proxy application v.0.0.1
//
//  semproxy.cpp: the main interface of  proxy application
//
//************************************************************************

/* Some type definition in some files included by sem_proxy makes the include of kokkos sort fail */
#include <Kokkos_Sort.hpp>
#include "sem_proxy.h"

#include <cartesian_struct_builder.h>
#include <cartesian_unstruct_builder.h>
#include <rle_codec.h>
#include <sem_solver_acoustic.h>
#include <source_and_receiver_utils.h>

#include <fcntl.h>
#include <unistd.h>

#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cxxopts.hpp>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <type_traits>
#include <variant>

using namespace SourceAndReceiverUtils;

namespace
{
// Shortest decimal text that reads back as the same float (e.g. 0.001, not
// 0.00100000005), with '.' as decimal separator whatever the locale.
std::string jsonFloat(float v)
{
  std::string s;
  for (int p = 6; p <= std::numeric_limits<float>::max_digits10; ++p)
  {
    std::ostringstream os;
    os.imbue(std::locale::classic());
    os << std::setprecision(p) << v;
    s = os.str();
    if (std::strtof(s.c_str(), nullptr) == v) break;
  }
  return s;
}

std::string jsonDouble(double v)
{
  std::ostringstream os;
  os.imbue(std::locale::classic());
  os << std::setprecision(std::numeric_limits<double>::max_digits10) << v;
  return os.str();
}

std::string jsonString(const std::string& s)
{
  std::string out = "\"";
  for (char c : s)
  {
    if (c == '"' || c == '\\')
    {
      out += '\\';
      out += c;
    }
    else if (static_cast<unsigned char>(c) < 0x20)
    {
      char buf[8];
      std::snprintf(buf, sizeof(buf), "\\u%04x", c);
      out += buf;
    }
    else
      out += c;
  }
  return out + "\"";
}

const char* jsonBool(bool b) { return b ? "true" : "false"; }

double secondsBetween(std::chrono::steady_clock::time_point t0,
                      std::chrono::steady_clock::time_point t1)
{
  return std::chrono::duration<double>(t1 - t0).count();
}

// ---- quantized snapshots (--snapshots-quant) --------------------------------
// qsnap-<step>.bin, little-endian: a fixed header then `payload_bytes` bytes.
//   off  type     field
//     0  char[4]  magic "QSNP"
//     4  uint32   version (1)
//     8  uint32   header_bytes (72): offset of the payload
//    12  uint32   kind: 0 = float (IEEE, `bits` = 32 or 16), 1 = linear uint
//    16  uint32   bits per value
//    20  uint32   encoding of the payload: 0 = raw. Reserved for the lossless
//                 stages applied after quantization (delta, RLE)
//    24  uint32   step
//    28  uint32   levels (uint kind): q is in [0, levels - 1]
//    32  uint64   n_values (nodes)
//    40  uint64   payload_bytes
//    48  float32  vmin   bounds of the uint mapping:
//    52  float32  vmax     p' = vmin + (vmax - vmin) * q / (levels - 1)
//    56  float32  data_min   min/max of the original field
//    60  float32  data_max
//    64  float32  scale (float kinds): p' = stored value * scale
//    68  uint32   flags: bit 0 = fixed bounds (values outside are clamped)
// Raw payload: float kinds, one little-endian value per node; uint kind, an
// LSB-first bit stream, node i in bits [i*bits, (i+1)*bits) (so uint8 and
// uint16 are plain little-endian arrays), zero-padded to a whole byte.
constexpr std::uint32_t kQuantHeaderBytes = 72;
constexpr std::uint32_t kQuantVersion = 1;
constexpr std::uint32_t kQuantKindFloat = 0;
constexpr std::uint32_t kQuantKindUint = 1;
constexpr std::uint32_t kQuantFlagFixedBounds = 1;

PROXY_HOST_DEVICE std::uint32_t floatBits(float f)
{
#ifdef USE_KOKKOS
  return Kokkos::bit_cast<std::uint32_t>(f);
#else
  std::uint32_t x;
  std::memcpy(&x, &f, sizeof(x));
  return x;
#endif
}

// float32 -> IEEE half precision bits, round to nearest even; overflow gives
// +-inf, small values become subnormals then +-0.
PROXY_HOST_DEVICE std::uint16_t floatToHalf(float f)
{
  const std::uint32_t x = floatBits(f);
  const std::uint32_t sign = (x >> 16) & 0x8000u;
  std::uint32_t mant = x & 0x007fffffu;
  const int exp = int((x >> 23) & 0xffu);
  if (exp == 255)  // inf, nan
    return std::uint16_t(sign | 0x7c00u | (mant ? 0x0200u : 0u));
  const int e = exp - 127 + 15;  // half exponent field
  if (e >= 31) return std::uint16_t(sign | 0x7c00u);
  if (e <= 0)
  {
    // subnormal half (also float zeros and subnormals: they give 0)
    if (e < -10 || exp == 0) return std::uint16_t(sign);
    mant |= 0x00800000u;
    const int shift = 14 - e;  // 14..24
    std::uint32_t h = mant >> shift;
    const std::uint32_t rem = mant & ((1u << shift) - 1u);
    const std::uint32_t halfway = 1u << (shift - 1);
    if (rem > halfway || (rem == halfway && (h & 1u))) h++;
    return std::uint16_t(sign | h);
  }
  std::uint32_t h = (std::uint32_t(e) << 10) | (mant >> 13);
  const std::uint32_t rem = mant & 0x1fffu;
  // the carry may go into the exponent (up to inf): still the right value
  if (rem > 0x1000u || (rem == 0x1000u && (h & 1u))) h++;
  return std::uint16_t(sign | h);
}

// Min/max of column `col` of the field (device reduction).
#ifdef USE_KOKKOS
template <class Field>
struct QuantMinMaxFunctor
{
  Field pn;
  int col;
  KOKKOS_INLINE_FUNCTION void operator()(
      const int i, Kokkos::MinMaxScalar<float>& mm) const
  {
    const float v = pn(i, col);
    if (v < mm.min_val) mm.min_val = v;
    if (v > mm.max_val) mm.max_val = v;
  }
};
#endif

// Writes the reduced form of column `col` into `out`. One call handles one
// unit, and units write disjoint bytes (no race): a unit is one value for the
// float kinds, and 8 consecutive values (exactly `bits` bytes) for the uint
// kind. Used as a Kokkos functor on the device and called in a plain loop on
// the host, so both give the same bytes.
template <class Field>
struct QuantEncodeFunctor
{
  Field pn;
  int col;
  unsigned char* out;
  std::size_t n;    // number of values
  bool is_float;
  int bits;
  double vmin;      // uint: q = round((p - vmin) * inv), clamped to [0, maxq]
  double inv;
  double maxq;
  float inv_scale;  // float16: stored value = p * inv_scale
  bool unpacked = false;
  int sym_bytes = 0;

  PROXY_HOST_DEVICE void operator()(const int u) const
  {
    if (unpacked && !is_float)
    {
      double t = (double(pn(u, col)) - vmin) * inv;
      t = t < 0 ? 0 : (t > maxq ? maxq : t);
      const std::uint32_t q = std::uint32_t(t + 0.5);
      unsigned char* o = out + std::size_t(u) * sym_bytes;
      o[0] = (unsigned char)(q & 0xffu);
      if (sym_bytes == 2) o[1] = (unsigned char)(q >> 8);
      return ;
    }

    if (is_float)
    {
      const float v = pn(u, col);
      if (bits == 32)
      {
        const std::uint32_t x = floatBits(v);
        unsigned char* o = out + std::size_t(u) * 4;
        o[0] = (unsigned char)(x & 0xffu);
        o[1] = (unsigned char)((x >> 8) & 0xffu);
        o[2] = (unsigned char)((x >> 16) & 0xffu);
        o[3] = (unsigned char)(x >> 24);
      }
      else
      {
        const std::uint16_t h = floatToHalf(v * inv_scale);
        unsigned char* o = out + std::size_t(u) * 2;
        o[0] = (unsigned char)(h & 0xffu);
        o[1] = (unsigned char)(h >> 8);
      }
      return;
    }
    unsigned char* o = out + std::size_t(u) * bits;
    std::uint32_t acc = 0;  // at most 7 + 16 pending bits
    int pending = 0;
    for (int v = 0; v < 8; ++v)
    {
      const std::size_t i = std::size_t(u) * 8 + v;
      std::uint32_t q = 0;  // padding after the last value
      if (i < n)
      {
        double t = (double(pn(i, col)) - vmin) * inv;
        t = t < 0 ? 0 : (t > maxq ? maxq : t);
        q = std::uint32_t(t + 0.5);
      }
      acc |= q << pending;
      pending += bits;
      while (pending >= 8)
      {
        *o++ = (unsigned char)(acc & 0xffu);
        acc >>= 8;
        pending -= 8;
      }
    }
  }
};
}  // namespace

SEMproxy::SEMproxy(const SemProxyOptions& opt)
{
  const int order = opt.order;
  nb_elements_[0] = opt.ex;
  nb_elements_[1] = opt.ey;
  nb_elements_[2] = opt.ez;
  nb_nodes_[0] = opt.ex * order + 1;
  nb_nodes_[1] = opt.ey * order + 1;
  nb_nodes_[2] = opt.ez * order + 1;

  const float spongex = opt.boundaries_size;
  const float spongey = opt.boundaries_size;
  const float spongez = opt.boundaries_size;
  const std::array<float, 3> sponge_size = {spongex, spongey, spongez};
  src_coord_[0] = opt.srcx;
  src_coord_[1] = opt.srcy;
  src_coord_[2] = opt.srcz;

  domain_size_[0] = opt.lx;
  domain_size_[1] = opt.ly;
  domain_size_[2] = opt.lz;

  rcv_coord_[0] = opt.rcvx;
  rcv_coord_[1] = opt.rcvy;
  rcv_coord_[2] = opt.rcvz;

  bool isModelOnNodes = opt.isModelOnNodes;
  isElastic_ = opt.isElastic;
  cout << boolalpha;
  bool isElastic = isElastic_;

  loadReceiverPositions(opt.receiver_positions_file);
  seismograms_data_folder_ = opt.seismogramsFolder;
  seismo_use_header_ = opt.seismoUseHeader;
  is_snapshots_ = opt.useSnapshots;
  snap_time_interval_ = opt.snapshotsInterval;
  snap_folder_ = opt.snapshotsFolder;
  snap_use_csv_ = opt.snapshotsUseCSV;
  snap_use_header_ = opt.snapshotsUseHeaders;
  is_quant_ = opt.useQuant();
  quant_rle_ = opt.quantRle;
  quant_rle_delta_ = opt.quantRleDelta;
  quant_folder_ = opt.quantFolder;

  in_situ_interval_ = opt.inSituInterval;
  in_situ_compute_stats_ = opt.inSituStats;
  in_situ_compute_quarts_ = opt.inSituQuart;
  in_situ_active_ = in_situ_compute_stats_ | in_situ_compute_quarts_;
  in_situ_seismos_compute_stats_ = opt.inSituSeismosStats;
  in_situ_seismos_compute_peaks_ = opt.inSituSeismosPeaks;
  in_situ_seismos_active_ =
      in_situ_seismos_compute_stats_ | in_situ_seismos_compute_peaks_;
  is_slices_ = opt.useSlices;
  slice_folder_ = opt.slicesFolder;
  slice_z_req_ = opt.sliceZ;
  is_ppm_ = opt.usePpm;
  ppm_interval_ = opt.ppmInterval > 0 ? opt.ppmInterval : opt.snapshotsInterval;
  sync_writes_ = opt.syncWrites;
  opt_ = opt;

  /* Piloting */
  use_piloting_ = opt.usePiloting;
  if (use_piloting_) {
    Piloting::PilotingOptions options;
    pilot_map_.create_map(opt.pilotingFile);
    pilot_map_.opts->frequency = opt.snapshotsInterval;
    pilot_map_.opts->z_slice = 0;
    pilot_map_.opts->snap_now = 0;
    pilot_map_.opts->stop = 0;
  }

  const SolverFactory::methodType methodType = getMethod(opt.method);
  const SolverFactory::implemType implemType = getImplem(opt.implem);
  const SolverFactory::meshType meshType = getMesh(opt.mesh);
  const SolverFactory::modelLocationType modelLocation =
      isModelOnNodes ? SolverFactory::modelLocationType::OnNodes
                     : SolverFactory::modelLocationType::OnElements;
  const SolverFactory::physicType physicType =
      SolverFactory::physicType::Acoustic;

  float lx = domain_size_[0];
  float ly = domain_size_[1];
  float lz = domain_size_[2];
  int ex = nb_elements_[0];
  int ey = nb_elements_[1];
  int ez = nb_elements_[2];

  if (meshType == SolverFactory::Struct)
  {
    switch (order)
    {
      case 1: {
        model::CartesianStructBuilder<float, int, 1> builder(
            ex, lx, ey, ly, ez, lz, isModelOnNodes);
        m_mesh = builder.getModel();
        break;
      }
      case 2: {
        model::CartesianStructBuilder<float, int, 2> builder(
            ex, lx, ey, ly, ez, lz, isModelOnNodes);
        m_mesh = builder.getModel();
        break;
      }
      case 3: {
        model::CartesianStructBuilder<float, int, 3> builder(
            ex, lx, ey, ly, ez, lz, isModelOnNodes);
        m_mesh = builder.getModel();
        break;
      }
      default:
        throw std::runtime_error(
            "Order other than 1 2 3 is not supported (semproxy)");
    }
  }
  else if (meshType == SolverFactory::Unstruct)
  {
    model::CartesianParams<float, int> param(order, ex, ey, ez, lx, ly, lz,
                                             isModelOnNodes);
    model::CartesianUnstructBuilder<float, int> builder(param);
    m_mesh = builder.getModel();
  }
  else
  {
    throw std::runtime_error("Incorrect mesh type (SEMproxy ctor.)");
  }

  // time parameters
  if (opt.autodt)
  {
    float cfl_factor = (order == 2) ? 0.5 : 0.7;
    dt_ = find_cfl_dt(cfl_factor);
  }
  else
  {
    dt_ = opt.dt;
  }
  timemax_ = opt.timemax;
  // rounded, not truncated: 1.0f / 0.001f = 999.99994 must give 1000 steps
  num_sample_ = static_cast<int>(std::lround(timemax_ / dt_));

  m_solver = SolverFactory::createSolver(methodType, implemType, meshType,
                                         modelLocation, physicType, order);
  m_solver->computeFEInit(*m_mesh, sponge_size, opt.surface_sponge,
                          opt.taper_delta);

  initFiniteElem();

  std::cout << "Number of node is " << m_mesh->getNumberOfNodes() << std::endl;
  std::cout << "Number of element is " << m_mesh->getNumberOfElements()
            << std::endl;
  std::cout << "Launching the Method " << opt.method << ", the implementation "
            << opt.implem << " and the mesh is " << opt.mesh << std::endl;
  std::cout << "Model is on " << (isModelOnNodes ? "nodes" : "elements")
            << std::endl;
  std::cout << "Physics type is " << (isElastic ? "elastic" : "acoustic")
            << std::endl;
  std::cout << "Order of approximation will be " << order << std::endl;
  std::cout << "Time step is " << dt_ << "s" << std::endl;
  std::cout << "Simulated time is " << timemax_ << "s" << std::endl;

  if (is_slices_) initSlices();
  if (is_ppm_) initPpm();
  if (is_quant_) initQuant();
}

void SEMproxy::run()
{
  time_point<system_clock> startComputeTime, startOutputTime, startSeismoTime, totalComputeTime,
      totalOutputTime, totalSeismoTime, startInSituTime, totalInSituTime,
      startInSituSeismosTime, totalInSituSeismosTime, startPilotingTime, totalPilotingTime;

  // steady_clock timers for the metrics file (see RunMetrics)
  using sclock = std::chrono::steady_clock;
  bool previous_step_was_output = false;

  SEMsolverDataAcoustic solverData(i1, i2, myRHSTerm, pnGlobal, rhsElement,
                                   rhsWeights);

  const sclock::time_point startLoop = sclock::now();
  for (int indexTimeSample = 0; indexTimeSample < num_sample_;
       indexTimeSample++)
  {
    if (use_piloting_) {
      bool stop = false;
      startPilotingTime = system_clock::now();
      const sclock::time_point t_piloting = sclock::now();
      stop = pilot_map_.opts->stop;
      snap_time_interval_ = pilot_map_.opts->frequency;
      snap_now_target = pilot_map_.opts->snap_now;
      metrics_.piloting_time_s += secondsBetween(t_piloting, sclock::now());
      totalPilotingTime += system_clock::now() - startPilotingTime;
      if (stop)
        break;
    }

    startComputeTime = system_clock::now();
    const sclock::time_point t_compute = sclock::now();
    m_solver->computeOneStep(dt_, indexTimeSample, solverData);
    // computeOneStep ends with a fence: the GPU work of this step is done
    const double compute_step_s = secondsBetween(t_compute, sclock::now());
    totalComputeTime += system_clock::now() - startComputeTime;

    metrics_.compute_s += compute_step_s;
    metrics_.compute_steps++;
    if (previous_step_was_output)
    {
      metrics_.compute_after_output_s += compute_step_s;
      metrics_.compute_after_output_steps++;
    }

    startOutputTime = system_clock::now();

    if (indexTimeSample % 50 == 0)
    {
        m_solver->outputSolutionValues(indexTimeSample, i1, rhsElement[0],
                                       pnGlobal, "pnGlobal");
    }

    const bool is_output_step = (is_snapshots_ || is_slices_ || is_quant_) &&
                                indexTimeSample % snap_time_interval_ == 0;
    const bool is_ppm_step =
        is_ppm_ && indexTimeSample % ppm_interval_ == 0;

    // Image first: in gpu mode it reads the field where the solver left it
    // (on the GPU). After a slice or a snapshot, pages of the field would
    // already be on the host and the image would pay for their way back.
    // Each phase is timed inside output() (see PpmMetrics).
    if (is_ppm_step)
      ppm_.output(pnGlobal, i1, indexTimeSample, sampleTime(indexTimeSample));

    // Slice before snapshot: the snapshot reads every node on the host, so
    // after it the slice pages would already be host-resident and the
    // extraction would look cheaper than in a slices-only run.
    if (is_slices_ && is_output_step)
    {
      const sclock::time_point t0 = sclock::now();
      extractSlice();
      const sclock::time_point t1 = sclock::now();
      writeSlice(indexTimeSample);
      const sclock::time_point t2 = sclock::now();

      metrics_.slice_extract_s += secondsBetween(t0, t1);
      metrics_.slice_write_s += secondsBetween(t1, t2);
      metrics_.slice_count++;
      cout << "Elapsed Saving Slice Time : " << secondsBetween(t0, t2)
           << " seconds." << endl;
      metrics_.slice_bytes +=
          std::filesystem::file_size(slicePath(indexTimeSample));
    }

    // Quantized snapshot before the raw one, for the same reason: in gpu mode
    // the field must not already be host-resident. (When both are written,
    // host mode leaves the field on the host and the raw snapshot that
    // follows looks cheaper: time each output in its own run.)
    if (is_quant_ && is_output_step)
    {
      const sclock::time_point t0 = sclock::now();
      quantBounds();
      const sclock::time_point t1 = sclock::now();
      quantEncode();
      const sclock::time_point t2 = sclock::now();
      if (quant_rle_) quantRle();
      writeQuant(indexTimeSample);
      const sclock::time_point t3 = sclock::now();

      metrics_.quant_bounds_s += secondsBetween(t0, t1);
      metrics_.quant_encode_s += secondsBetween(t1, t2);
      const double rle_step = quant_rle_ ? rle_stats_.back().encode_s : 0.0;
      metrics_.quant_write_s += secondsBetween(t2, t3) - rle_step;
      metrics_.quant_count++;
      cout << "Elapsed Saving Quantized Snapshot Time : "
           << secondsBetween(t0, t3) << " seconds." << endl;
      metrics_.quant_bytes +=
          std::filesystem::file_size(quantPath(indexTimeSample));
    }

    if (is_snapshots_ && is_output_step)
    {
      const sclock::time_point t0 = sclock::now();
      saveSnapshot(indexTimeSample);
      const double snapshot_s = secondsBetween(t0, sclock::now());

      metrics_.snapshot_write_s += snapshot_s;
      metrics_.snapshot_count++;
      cout << "Elapsed Saving Snapshot Time : " << snapshot_s << " seconds."
           << endl;
      metrics_.snapshot_bytes +=
          std::filesystem::file_size(snapshotPath(indexTimeSample));
      if (snap_use_header_ && indexTimeSample == 0)
        metrics_.header_bytes +=
            std::filesystem::file_size(snapshotHeaderPath());
    }
    previous_step_was_output = is_output_step || is_ppm_step;

    startSeismoTime = system_clock::now();
    const sclock::time_point t_record = sclock::now();
    // Save pressure at receiver: i1 holds the field just computed (time
    // sampleTime(indexTimeSample)), the same column as snapshots and slices
    const int order = m_mesh->getOrder();
    for (int p = 0; p < rcv_coords_.size(); ++p)
    {
      float varnp1 = 0.0;
      for (int i = 0; i < order + 1; i++)
      {
        for (int j = 0; j < order + 1; j++)
        {
          for (int k = 0; k < order + 1; k++)
          {
            int nodeIdx = m_mesh->globalNodeIndex(rhsElementRcv[p], i, j, k);
            int globalNodeOnElement =
                i + j * (order + 1) + k * (order + 1) * (order + 1);
            varnp1 +=
                pnGlobal(nodeIdx, i1) * rhsWeightsRcv(p, globalNodeOnElement);
          }
        }
      }

      pnAtReceiver(p, indexTimeSample) = varnp1;
    }
    totalSeismoTime += system_clock::now() -startSeismoTime;
    metrics_.seismo_record_s += secondsBetween(t_record, sclock::now());

    if (in_situ_active_) {
      startInSituTime = system_clock::now();
      computeInSitu(indexTimeSample);
      totalInSituTime += system_clock::now() - startInSituTime;
    }

    // after the recording above: pnAtReceiver(:, indexTimeSample) is ready
    if (in_situ_seismos_active_) {
      startInSituSeismosTime = system_clock::now();
      computeInSituSeismos(indexTimeSample);
      totalInSituSeismosTime += system_clock::now() - startInSituSeismosTime;
    }

    swap(i1, i2);

    auto tmp = solverData.m_i1;
    solverData.m_i1 = solverData.m_i2;
    solverData.m_i2 = tmp;

    totalOutputTime += system_clock::now() - startOutputTime;
  }
  metrics_.time_loop_s = secondsBetween(startLoop, sclock::now());
  if (is_ppm_) ppm_.finalize();  // closes ppm-index.csv

  float kerneltime_ms = time_point_cast<microseconds>(totalComputeTime)
                            .time_since_epoch()
                            .count();
  float outputtime_ms =
      time_point_cast<microseconds>(totalOutputTime).time_since_epoch().count();
  float seismotime_ms = time_point_cast<microseconds>(totalSeismoTime)
                            .time_since_epoch()
                            .count();

  float insitutime_ms =
      time_point_cast<microseconds>(totalInSituTime).time_since_epoch().count();
  float insituseismostime_ms =
      time_point_cast<microseconds>(totalInSituSeismosTime)
          .time_since_epoch()
          .count();
  float pilotingtime_ms =
      time_point_cast<microseconds>(totalInSituTime).time_since_epoch().count();

  cout << "------------------------------------------------ " << endl;
  cout << "\n---- Elapsed Kernel Time : " << kerneltime_ms / 1E6 << " seconds."
       << endl;
  cout << "---- Elapsed Recording Seismos Time : " << seismotime_ms / 1E6 << " seconds."
       << endl;
  cout << "---- Elapsed Output Time : " << outputtime_ms / 1E6 << " seconds."
       << endl;
  if (use_piloting_)
    cout << "---- Elapsed Piloting time : " << pilotingtime_ms / 1E6 << " seconds."
         << endl;
  if (in_situ_active_)
    cout << "---- Elapsed In Situ Time : " << insitutime_ms / 1E6 << " seconds."
         << endl;
  if (in_situ_seismos_active_)
    cout << "---- Elapsed In Situ Seismos Time : " << insituseismostime_ms / 1E6
         << " seconds." << endl;
  if (is_ppm_)
    cout << "---- Elapsed In Situ PPM Time : " << ppm_.metrics().total_s
         << " seconds (" << ppm_.metrics().count << " images)." << endl;
  cout << "------------------------------------------------ " << endl;
}

// Initialize arrays
void SEMproxy::init_arrays()
{
  cout << "Allocate host memory for source and pressure values ..." << endl;

  rhsElement = allocateVector<vectorInt>(myNumberOfRHS, "rhsElement");
  rhsWeights = allocateArray2D<arrayReal>(
      myNumberOfRHS, m_mesh->getNumberOfPointsPerElement(), "RHSWeight");
  myRHSTerm = allocateArray2D<arrayReal>(myNumberOfRHS, num_sample_, "RHSTerm");
  pnGlobal =
      allocateArray2D<arrayReal>(m_mesh->getNumberOfNodes(), 2, "pnGlobal");
  pnAtReceiver = allocateArray2D<arrayReal>(rcv_coords_.size(), num_sample_,
                                            "pnAtReceiver");
  // Receiver
  rhsElementRcv =
      allocateVector<vectorInt>(rcv_coords_.size(), "rhsElementRcv");
  rhsWeightsRcv = allocateArray2D<arrayReal>(
      rcv_coords_.size(), m_mesh->getNumberOfPointsPerElement(),
      "RHSWeightRcv");

  if (in_situ_compute_quarts_)
    inSituArr =
      allocateVector<vectorReal>(m_mesh->getNumberOfNodes(), "inSituArr");

  if (in_situ_seismos_active_)
  {
    const size_t n_rcv = rcv_coords_.size();
    in_situ_seismos_min_.assign(n_rcv, std::numeric_limits<double>::infinity());
    in_situ_seismos_max_.assign(n_rcv, -std::numeric_limits<double>::infinity());
    in_situ_seismos_mean_.assign(n_rcv, 0.0);
    in_situ_seismos_m2_.assign(n_rcv, 0.0);
    // -1 so that the first sample always becomes the peak (idxmax keeps the
    // first index on ties, including an all-zero seismogram)
    in_situ_seismos_peak_abs_.assign(n_rcv, -1.0);
    in_situ_seismos_t_peak_.assign(n_rcv, 0.0);
  }
}

// Initialize sources
void SEMproxy::init_source()
{
  arrayReal myRHSLocation = allocateArray2D<arrayReal>(1, 3, "RHSLocation");
  // std::cout << "All source are currently are coded on element 50." <<
  // std::endl;
  std::cout << "All source are currently are coded on middle element."
            << std::endl;
  int ex = nb_elements_[0];
  int ey = nb_elements_[1];
  int ez = nb_elements_[2];

  int lx = domain_size_[0];
  int ly = domain_size_[1];
  int lz = domain_size_[2];

  // Get source element index

  int source_index = floor((src_coord_[0] * ex) / lx) +
                     floor((src_coord_[1] * ey) / ly) * ex +
                     floor((src_coord_[2] * ez) / lz) * ey * ex;

  for (int i = 0; i < 1; i++)
  {
    rhsElement[i] = source_index;
  }

  // Get coordinates of the corners of the sourc element
  float cornerCoords[8][3];
  int I = 0;
  int nodes_corner[2] = {0, m_mesh->getOrder()};
  for (int k : nodes_corner)
  {
    for (int j : nodes_corner)
    {
      for (int i : nodes_corner)
      {
        int nodeIdx = m_mesh->globalNodeIndex(rhsElement[0], i, j, k);
        cornerCoords[I][0] = m_mesh->nodeCoord(nodeIdx, 0);
        cornerCoords[I][2] = m_mesh->nodeCoord(nodeIdx, 2);
        cornerCoords[I][1] = m_mesh->nodeCoord(nodeIdx, 1);
        I++;
      }
    }
  }

  // initialize source term
  vector<float> sourceTerm =
      myUtils.computeSourceTerm(num_sample_, dt_, f0, sourceOrder);
  for (int j = 0; j < num_sample_; j++)
  {
    myRHSTerm(0, j) = sourceTerm[j];
    if (j % 100 == 0)
      cout << "Sample " << j << "\t: sourceTerm = " << sourceTerm[j] << endl;
  }

  // get element number of source term
  myElementSource = rhsElement[0];
  cout << "Element number for the source location: " << myElementSource << endl
       << endl;

  int order = m_mesh->getOrder();

  switch (order)
  {
    case 1:
      SourceAndReceiverUtils::ComputeRHSWeights<1>(cornerCoords, src_coord_,
                                                   rhsWeights);
      break;
    case 2:
      SourceAndReceiverUtils::ComputeRHSWeights<2>(cornerCoords, src_coord_,
                                                   rhsWeights);
      break;
    case 3:
      SourceAndReceiverUtils::ComputeRHSWeights<3>(cornerCoords, src_coord_,
                                                   rhsWeights);
      break;
    default:
      throw std::runtime_error("Unsupported order: " + std::to_string(order));
  }

  // Receiver computation
  for (int p = 0; p < rcv_coords_.size(); ++p)
  {
    int receiver_index = floor((rcv_coords_[p].second[0] * ex) / lx) +
                         floor((rcv_coords_[p].second[1] * ey) / ly) * ex +
                         floor((rcv_coords_[p].second[2] * ez) / lz) * ey * ex;

    rhsElementRcv[p] = receiver_index;

    // Get coordinates of the corners of the receiver element
    float cornerCoordsRcv[8][3];
    I = 0;
    for (int k : nodes_corner)
    {
      for (int j : nodes_corner)
      {
        for (int i : nodes_corner)
        {
          int nodeIdx = m_mesh->globalNodeIndex(rhsElementRcv[p], i, j, k);
          cornerCoordsRcv[I][0] = m_mesh->nodeCoord(nodeIdx, 0);
          cornerCoordsRcv[I][2] = m_mesh->nodeCoord(nodeIdx, 2);
          cornerCoordsRcv[I][1] = m_mesh->nodeCoord(nodeIdx, 1);
          I++;
        }
      }
    }

    switch (order)
    {
      case 1:
        SourceAndReceiverUtils::ComputeRHSWeights<1>(
            cornerCoordsRcv, rcv_coords_[p].second, rhsWeightsRcv, p);
        break;
      case 2:
        SourceAndReceiverUtils::ComputeRHSWeights<2>(
            cornerCoordsRcv, rcv_coords_[p].second, rhsWeightsRcv, p);
        break;
      case 3:
        SourceAndReceiverUtils::ComputeRHSWeights<3>(
            cornerCoordsRcv, rcv_coords_[p].second, rhsWeightsRcv, p);
        break;
      default:
        throw std::runtime_error("Unsupported order: " + std::to_string(order));
    }
  }
}

void SEMproxy::loadReceiverPositions(string filepath)
{
  if (filepath.empty())
  {
    rcv_coords_.push_back({0, rcv_coord_});
    return;
  }
  receiver_positions_stream_.open(filepath, std::ios::in);
  if (!receiver_positions_stream_) throw std::runtime_error("Cannot open file");

  std::string line;
  while (std::getline(receiver_positions_stream_, line))
  {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty() || line.rfind("id", 0) == 0 ) continue;

    int idRcv;
    float rcv_x, rcv_y, rcv_z;
    if (std::sscanf(line.c_str(), "%d,%f,%f,%f\n", &idRcv, &rcv_x, &rcv_y,
                    &rcv_z) != 4)
      throw std::runtime_error("Wrong format in file");

    if ((rcv_x < 0 || rcv_x >= domain_size_[0]) ||
        (rcv_y < 0 || rcv_y >= domain_size_[1]) ||
        (rcv_z < 0 || rcv_z >= domain_size_[2]))
      throw std::runtime_error("Receiver " + std::to_string(idRcv) + " is outside the domain");

    rcv_coords_.push_back(
        std::pair<int, std::array<float, 3>>{idRcv, {rcv_x, rcv_y, rcv_z}});
  }

  receiver_positions_stream_.close();
}

SolverFactory::implemType SEMproxy::getImplem(string implemArg)
{
  if (implemArg == "makutu") return SolverFactory::MAKUTU;
  if (implemArg == "shiva") return SolverFactory::SHIVA;

  throw std::invalid_argument(
      "Implentation type does not follow any valid type.");
}

SolverFactory::meshType SEMproxy::getMesh(string meshArg)
{
  if (meshArg == "cartesian") return SolverFactory::Struct;
  if (meshArg == "ucartesian") return SolverFactory::Unstruct;

  std::cout << "Mesh type found is " << meshArg << std::endl;
  throw std::invalid_argument("Mesh type does not follow any valid type.");
}

SolverFactory::methodType SEMproxy::getMethod(string methodArg)
{
  if (methodArg == "sem") return SolverFactory::SEM;
  if (methodArg == "dg") return SolverFactory::DG;

  throw std::invalid_argument("Method type does not follow any valid type.");
}

float SEMproxy::find_cfl_dt(float cfl_factor)
{
  float sqrtDim3 = 1.73;  // to change for 2d
  float min_spacing = m_mesh->getMinSpacing();
  float v_max = m_mesh->getMaxSpeed();

  float dt = cfl_factor * min_spacing / (sqrtDim3 * v_max);

  return dt;
}

void SEMproxy::saveSeismograms(void)
{
  using sclock = std::chrono::steady_clock;
  const sclock::time_point t_begin = sclock::now();
  std::filesystem::path output_directory(seismograms_data_folder_);
  bool create = std::filesystem::create_directories(output_directory);
  if (!std::filesystem::is_directory(seismograms_data_folder_))
    throw std::runtime_error("Path exists but it is not a directory");

  std::ofstream out(output_directory / "seismogram_recording.csv");
  if (!out) throw std::runtime_error("Cannot open the file");
  // 9 significant digits: every float reads back exactly (the default 6
  // digits made the adhoc analysis differ from the in-situ one)
  out << std::setprecision(std::numeric_limits<float>::max_digits10);

  if (seismo_use_header_) {
    std::ofstream coords_file(output_directory / "headers.csv");
    if (!coords_file) throw std::runtime_error("Cannot open the file");
    coords_file << "id,x,y,z" << std::endl;
    for (int rcv = 0; rcv < rcv_coords_.size(); ++rcv)
      coords_file << rcv_coords_[rcv].first << ',' << rcv_coords_[rcv].second[0] << ',' << rcv_coords_[rcv].second[1]
          << ',' << rcv_coords_[rcv].second[2] << std::endl;
    coords_file.close();

    out << "step,time";
    for (int rcv = 0; rcv < rcv_coords_.size(); ++rcv)
      out << ",rcv_" << rcv_coords_[rcv].first;
    out << '\n';

    for (int indexTimeSample = 0; indexTimeSample < num_sample_;
       indexTimeSample++)
    {
      // shortest text that reads back as the same float (0.001, not 0.00100000005)
      out << indexTimeSample << ',' << jsonFloat(sampleTime(indexTimeSample));
      for (int p = 0; p < rcv_coords_.size(); ++p)
      {
        out << ',' << pnAtReceiver(p, indexTimeSample);
      }

      out << '\n';
    }

  } else {

    out << "step,time";

    for (int rcv = 0; rcv < rcv_coords_.size(); ++rcv)
      out << ",rcv_" << rcv_coords_[rcv].first;

    for (int rcv = 0; rcv < rcv_coords_.size(); ++rcv)
      out << ",rcv_" << rcv_coords_[rcv].first << "_x" << ",rcv_"
          << rcv_coords_[rcv].first << "_y" << ",rcv_" << rcv_coords_[rcv].first
          << "_z";

    out << '\n';

    for (int indexTimeSample = 0; indexTimeSample < num_sample_;
        indexTimeSample++)
    {
      // shortest text that reads back as the same float (0.001, not 0.00100000005)
      out << indexTimeSample << ',' << jsonFloat(sampleTime(indexTimeSample));
      for (int p = 0; p < rcv_coords_.size(); ++p)
      {
        out << ',' << pnAtReceiver(p, indexTimeSample);
      }

      for (int p = 0; p < rcv_coords_.size(); ++p)
      {
        out << ',' << rcv_coords_[p].second[0] << ',' << rcv_coords_[p].second[1]
            << ',' << rcv_coords_[p].second[2];
      }

      out << '\n';
    }
  }

  out.close();
  if (!out) throw std::runtime_error("Cannot write the seismogram file");
  const sclock::time_point t_write = sclock::now();
  if (sync_writes_) {
    syncFile((output_directory / "seismogram_recording.csv").string());
    if (seismo_use_header_) syncFile((output_directory / "headers.csv").string());
  }
  metrics_.seismo_write_s += secondsBetween(t_begin, t_write);
  metrics_.seismo_fsync_s += secondsBetween(t_write, sclock::now());
  metrics_.seismo_bytes +=
      std::filesystem::file_size(output_directory / "seismogram_recording.csv");
  if (seismo_use_header_)
    metrics_.seismo_bytes +=
        std::filesystem::file_size(output_directory / "headers.csv");
  std::cout <<  "Sismo save successfully at : "
            << std::filesystem::absolute(output_directory / "seismogram_recording.csv")
            << std::endl;
}

std::string SEMproxy::snapshotPath(int timestep) const {
  return snap_folder_ + "/./snap-" + std::to_string(timestep) +
         (snap_use_csv_ ? ".csv" : ".dat");
}

std::string SEMproxy::snapshotHeaderPath() const {
  return snap_folder_ + (snap_use_csv_ ? "/./headers.csv" : "/./headers.dat");
}

void SEMproxy::saveSnapshotCsv(int timestep) {
  std::ofstream file(snapshotPath(timestep));

  if (snap_use_header_) {
    for (size_t i = 0; i < m_mesh->getNumberOfNodes(); i++)
      file << pnGlobal(i, i1) << '\n';

    if(timestep == 0) {
      std::ofstream header_file (snapshotHeaderPath());
      header_file << "x;y;z\n";
      for (size_t i = 0; i < m_mesh->getNumberOfNodes(); i++) {
        header_file
          << m_mesh->nodeCoord(i, 0) << ';'
          << m_mesh->nodeCoord(i, 1) << ';'
          << m_mesh->nodeCoord(i, 2) << ';' << '\n';
      }
      header_file.close();
    }
  } else {
    file << "x;y;z;v\n";
    for (size_t i = 0; i < m_mesh->getNumberOfNodes(); i++) {
      file
        << m_mesh->nodeCoord(i, 0) << ';'
        << m_mesh->nodeCoord(i, 1) << ';'
        << m_mesh->nodeCoord(i, 2) << ';'
        << pnGlobal(i, i1)         << ';'
        << '\n';
    }
  }

  file.close();
}

void SEMproxy::saveSnapshotBin(int timestep) {
  std::ofstream file(snapshotPath(timestep), ios::binary | ios::out);

  if (snap_use_header_) {
    file.write((char *)&pnGlobal(0, i1), m_mesh->getNumberOfNodes() * sizeof(real_t));

    if(timestep == 0) {
      std::ofstream header_file (snapshotHeaderPath(), ios::binary | ios::out);
      real_t val[3];
      for (size_t i = 0; i < m_mesh->getNumberOfNodes(); i++) {
        val[0] = m_mesh->nodeCoord(i, 0);
        val[1] = m_mesh->nodeCoord(i, 1);
        val[2] = m_mesh->nodeCoord(i, 2);
        header_file.write((char *)&val, 3 * sizeof(real_t));
      }
      header_file.close();
    }

  } else {
    real_t val[4];
    for (size_t i = 0; i < m_mesh->getNumberOfNodes(); i++){
      val[0] = m_mesh->nodeCoord(i, 0);
      val[1] = m_mesh->nodeCoord(i, 1);
      val[2] = m_mesh->nodeCoord(i, 2);
      val[3] = pnGlobal(i, i1);
      file.write((char *)&val, 4 * sizeof(real_t));
    }
  }

  file.close();
}

void SEMproxy::saveSnapshot(int timestep) {
  bool snap = (timestep % snap_time_interval_) == 0 || (snap_now_target > snap_now_counter);
  snap_now_counter = snap_now_target;
  if (!snap)
    return;

  if (snap_use_csv_) {
    saveSnapshotCsv(timestep);
  } else {
    saveSnapshotBin(timestep);
  }

  if (sync_writes_) syncFile(snapshotPath(timestep));
}

void SEMproxy::computeInSituQuart(int timestep) {
  const int size = m_mesh->getNumberOfNodes();
  auto view = Kokkos::subview(pnGlobal, Kokkos::ALL(), i1);

  Kokkos::deep_copy(inSituArr, view);
  Kokkos::sort(inSituArr);
  /* each index computed on its own: 2*((size-1)/4) is not (size-1)/2 when
     size-1 is not a multiple of 4 (e.g. ex=25, order 2) */
  const size_t last = size - 1;
  in_situ_quartiles_[0] = inSituArr(last / 4);
  in_situ_quartiles_[1] = inSituArr(last / 2);
  in_situ_quartiles_[2] = inSituArr(3 * last / 4);

  std::cout <<
    "[local]1st: " << in_situ_quartiles_[0] << ", [local]2nd: " << in_situ_quartiles_[1] << ", [local]3rd: " << in_situ_quartiles_[2] << std::endl;
    // " [global]mean: " << in_situ_mean_ << ", [global]min: " << in_situ_min_ << ", [global]max: " << in_situ_max_ << std::endl;
}

void SEMproxy::computeInSituStats(int timestep) {
  const int size = m_mesh->getNumberOfNodes();
  auto p = pnGlobal;
  auto c = i1;
  auto lambda = KOKKOS_LAMBDA(const int i, real_t& min, real_t & max, real_t& mean) {
      const real_t val = p(i, c);
      min = std::min(min, val);
      max = std::max(max, val);
      mean += val / size;
    };

    real_t mean = 0, ma = pnGlobal(0,i1), mi = pnGlobal(0,i1);
    Kokkos::parallel_reduce("inSitu", size, lambda, Kokkos::Min<real_t>(mi), Kokkos::Max<real_t>(ma), mean);
    Kokkos::fence();

    /* number of values already in the global mean: size per previous in-situ step */
    const size_t K = (in_situ_k_ - 1) * size;
    if (in_situ_k_ == 1) {
      in_situ_mean_= mean;
      in_situ_min_ = mi;
      in_situ_max_ = ma;
    } else {
      /* update old mean and add new elements */
      in_situ_mean_= in_situ_mean_ * ((real_t)K / (K + size)) + (mean * ((real_t)size / (K + size)));
      in_situ_min_ = min(mi, in_situ_min_);
      in_situ_max_ = max(ma, in_situ_max_);
    }

    std::cout <<
      "[local]mean: " << mean << ", [local]min: " << mi << ", [local]max: " << ma <<
      " [global]mean: " << in_situ_mean_ << ", [global]min: " << in_situ_min_ << ", [global]max: " << in_situ_max_ << std::endl;
}

void SEMproxy::computeInSitu(int timestep) {
  if (timestep % in_situ_interval_ != 0)
    return;
  in_situ_k_++;

  if (in_situ_compute_stats_)
    computeInSituStats(timestep);
  if(in_situ_compute_quarts_)
    computeInSituQuart(timestep);
  }

void SEMproxy::computeInSituSeismosStats(int timestep) {
  const double k = static_cast<double>(in_situ_seismos_k_);
  for (size_t p = 0; p < rcv_coords_.size(); ++p) {
    const double val = pnAtReceiver(p, timestep);
    in_situ_seismos_min_[p] = std::min(in_situ_seismos_min_[p], val);
    in_situ_seismos_max_[p] = std::max(in_situ_seismos_max_[p], val);

    const double delta = val - in_situ_seismos_mean_[p];
    in_situ_seismos_mean_[p] += delta / k;
    in_situ_seismos_m2_[p] += delta * (val - in_situ_seismos_mean_[p]);
  }
}

void SEMproxy::computeInSituSeismosPeaks(int timestep) {
  const double t = sampleTime(timestep);
  for (size_t p = 0; p < rcv_coords_.size(); ++p) {
    const double abs_val = std::fabs(static_cast<double>(pnAtReceiver(p, timestep)));
    if (abs_val > in_situ_seismos_peak_abs_[p]) {
      in_situ_seismos_peak_abs_[p] = abs_val;
      in_situ_seismos_t_peak_[p] = t;
    }
  }
}

void SEMproxy::computeInSituSeismos(int timestep) {
  if (timestep % in_situ_interval_ != 0)
    return;
  in_situ_seismos_k_++;
  metrics_.insitu_seismos_count++;

  using sclock = std::chrono::steady_clock;
  if (in_situ_seismos_compute_stats_) {
    const sclock::time_point t0 = sclock::now();
    computeInSituSeismosStats(timestep);
    metrics_.insitu_seismos_stats_s += secondsBetween(t0, sclock::now());
  }
  if (in_situ_seismos_compute_peaks_) {
    const sclock::time_point t0 = sclock::now();
    computeInSituSeismosPeaks(timestep);
    metrics_.insitu_seismos_peaks_s += secondsBetween(t0, sclock::now());
  }
}

void SEMproxy::saveInSituSeismos(void) {
  if (!in_situ_seismos_active_)
    return;

  std::filesystem::path output_directory(seismograms_data_folder_);
  std::filesystem::create_directories(output_directory);
  if (!std::filesystem::is_directory(output_directory))
    throw std::runtime_error("Path exists but it is not a directory");

  using sclock = std::chrono::steady_clock;
  const sclock::time_point t_begin = sclock::now();
  const double k = static_cast<double>(in_situ_seismos_k_);
  const std::filesystem::path results_path = output_directory / "insitu_results.json";
  std::ofstream out(results_path);
  if (!out) throw std::runtime_error("Cannot open " + results_path.string());

  out << "{\n"
      << "  \"simulation\": {\n"
      << "    \"source\": [" << jsonFloat(src_coord_[0]) << ", "
      << jsonFloat(src_coord_[1]) << ", " << jsonFloat(src_coord_[2]) << "],\n"
      << "    \"dt\": " << jsonFloat(dt_) << ",\n"
      << "    \"num_sample\": " << num_sample_ << ",\n"
      << "    \"domain\": [" << jsonFloat(domain_size_[0]) << ", "
      << jsonFloat(domain_size_[1]) << ", " << jsonFloat(domain_size_[2]) << "],\n"
      << "    \"ins_interval\": " << in_situ_interval_ << ",\n"
      << "    \"ins_samples\": " << in_situ_seismos_k_ << "\n"
      << "  },\n"
      << "  \"receivers\": [";
  for (size_t p = 0; p < rcv_coords_.size(); ++p) {
    out << (p ? "," : "") << "\n    {\n"
        << "      \"rcv\": " << jsonString("rcv_" + std::to_string(rcv_coords_[p].first));
    if (in_situ_seismos_compute_stats_)
      out << ",\n      \"min\": " << jsonDouble(in_situ_seismos_min_[p])
          << ",\n      \"max\": " << jsonDouble(in_situ_seismos_max_[p])
          << ",\n      \"mean\": " << jsonDouble(in_situ_seismos_mean_[p])
          << ",\n      \"var\": " << jsonDouble(in_situ_seismos_m2_[p] / k);
    if (in_situ_seismos_compute_peaks_)
      out << ",\n      \"peak_abs\": " << jsonDouble(in_situ_seismos_peak_abs_[p])
          << ",\n      \"t_peak\": " << jsonDouble(in_situ_seismos_t_peak_[p]);
    out << "\n    }";
  }
  out << "\n  ]\n}\n";
  out.close();
  if (!out) throw std::runtime_error("Cannot write " + results_path.string());
  const sclock::time_point t_write = sclock::now();
  if (sync_writes_) syncFile(results_path.string());
  metrics_.insitu_seismos_write_s += secondsBetween(t_begin, t_write);
  metrics_.insitu_seismos_fsync_s += secondsBetween(t_write, sclock::now());
  metrics_.insitu_seismos_bytes += std::filesystem::file_size(results_path);

  // timings, same keys as adhoc_metrics.json ("read" has no in-situ equivalent)
  const std::filesystem::path metrics_path = output_directory / "insitu_metrics.json";
  std::ofstream m(metrics_path);
  if (!m) throw std::runtime_error("Cannot open " + metrics_path.string());
  m << "{\n";
  if (in_situ_seismos_compute_stats_)
    m << "  \"stats\": " << jsonDouble(metrics_.insitu_seismos_stats_s)
      << (in_situ_seismos_compute_peaks_ ? ",\n" : "\n");
  if (in_situ_seismos_compute_peaks_)
    m << "  \"peaks\": " << jsonDouble(metrics_.insitu_seismos_peaks_s) << "\n";
  m << "}\n";
  m.close();
  if (!m) throw std::runtime_error("Cannot write " + metrics_path.string());

  std::cout << "In-situ seismos results save successfully at : "
            << std::filesystem::absolute(results_path) << std::endl;
}

std::string SEMproxy::slicePath(int timestep) const {
  return (std::filesystem::path(slice_folder_) /
          ("slice-" + std::to_string(timestep) + ".dat"))
      .string();
}

// Choose the node layer, create the folder, allocate the buffer and write
// slice-header.json. Called once from the constructor (before the time loop).
void SEMproxy::initSlices() {
  // slices are raw float32: check the value type of pnGlobal and the byte order
  using value_t =
      std::remove_cv_t<std::remove_reference_t<decltype(pnGlobal(0, 0))>>;
  static_assert(std::is_same_v<value_t, float>,
                "slice output assumes a float pnGlobal");
  const std::uint32_t one = 1;
  if (*reinterpret_cast<const unsigned char*>(&one) != 1)
    throw std::runtime_error("slice output assumes a little-endian host");

  const int nx = nb_nodes_[0];
  const int ny = nb_nodes_[1];
  const int nz = nb_nodes_[2];
  const std::size_t plane = std::size_t(nx) * ny;
  if (std::size_t(m_mesh->getNumberOfNodes()) != plane * nz)
    throw std::runtime_error("slices: node count is not nx*ny*nz");

  // nearest layer to the requested z; strict '<' keeps the lower k on a tie
  double best_d = std::numeric_limits<double>::infinity();
  for (int k = 0; k < nz; ++k) {
    const double d = std::fabs(double(m_mesh->nodeCoord(int(k * plane), 2)) -
                               double(slice_z_req_));
    if (d < best_d) {
      best_d = d;
      slice_k_ = k;
    }
  }
  slice_z_ = m_mesh->nodeCoord(int(slice_k_ * plane), 2);
  cout << "Slice layer k = " << slice_k_ << ", z = " << slice_z_
       << " m (requested " << slice_z_req_ << " m)" << endl;

  std::filesystem::create_directories(slice_folder_);
  if (!std::filesystem::is_directory(slice_folder_))
    throw std::runtime_error("slices folder is not a directory: " +
                             slice_folder_);

  slice_buf_.assign(plane, 0.f);

  const std::filesystem::path header_path =
      std::filesystem::path(slice_folder_) / "slice-header.json";
  std::ofstream h(header_path);
  if (!h) throw std::runtime_error("Cannot open " + header_path.string());
  h << "{\n"
    << "  \"nx\": " << nx << ",\n"
    << "  \"ny\": " << ny << ",\n"
    << "  \"k\": " << slice_k_ << ",\n"
    << "  \"z\": " << jsonFloat(slice_z_) << ",\n"
    << "  \"z_requested\": " << jsonFloat(slice_z_req_) << ",\n"
    << "  \"order\": " << m_mesh->getOrder() << ",\n"
    << "  \"ex\": " << nb_elements_[0] << ",\n"
    << "  \"ey\": " << nb_elements_[1] << ",\n"
    << "  \"ez\": " << nb_elements_[2] << ",\n"
    << "  \"interval\": " << snap_time_interval_ << ",\n"
    << "  \"dt\": " << jsonFloat(dt_) << ",\n"
    << "  \"dtype\": \"float32\",\n"
    << "  \"x\": [";
  for (int i = 0; i < nx; ++i)
    h << (i ? ", " : "") << jsonFloat(m_mesh->nodeCoord(i, 0));
  h << "],\n  \"y\": [";
  for (int j = 0; j < ny; ++j)
    h << (j ? ", " : "") << jsonFloat(m_mesh->nodeCoord(j * nx, 1));
  h << "]\n}\n";
  h.close();
  if (!h) throw std::runtime_error("Cannot write " + header_path.string());
  metrics_.header_bytes += std::filesystem::file_size(header_path);
}

// Copy layer slice_k_ of the newest time column (i1) into slice_buf_.
// Layer k is the nodes [k*nx*ny, (k+1)*nx*ny). With LayoutLeft (CUDA build)
// column i1 is contiguous, so this is one sequential read of that block;
// going through the view keeps it correct for LayoutRight (CPU builds) too.
void SEMproxy::extractSlice() {
  const std::size_t plane = slice_buf_.size();
  const std::size_t first = std::size_t(slice_k_) * plane;
  for (std::size_t n = 0; n < plane; ++n)
    slice_buf_[n] = pnGlobal(first + n, i1);
}

// Write slice_buf_ as raw float32 (x fastest, then y).
void SEMproxy::writeSlice(int timestep) {
  const std::string path = slicePath(timestep);
  std::ofstream file(path, std::ios::binary | std::ios::out);
  file.write(reinterpret_cast<const char*>(slice_buf_.data()),
             slice_buf_.size() * sizeof(float));
  file.close();
  if (!file) throw std::runtime_error("Cannot write slice file " + path);
  if (sync_writes_) syncFile(path);
}

// Fill the PpmConfig from the options and give the renderer the coordinates
// of the node layers on each axis. Called once from the constructor.
void SEMproxy::initPpm() {
  const int nx = nb_nodes_[0];
  const int ny = nb_nodes_[1];
  const int nz = nb_nodes_[2];
  const std::size_t plane = std::size_t(nx) * ny;
  if (std::size_t(m_mesh->getNumberOfNodes()) != plane * nz)
    throw std::runtime_error("ppm: node count is not nx*ny*nz");

  PpmConfig cfg;
  cfg.folder = opt_.ppmFolder;
  cfg.plane = parsePpmPlane(opt_.ppmPlane);
  cfg.format = parsePpmFormat(opt_.ppmFormat);
  cfg.colormap = parsePpmColormap(opt_.ppmColormap);
  cfg.norm = parsePpmNorm(opt_.ppmNorm);
  cfg.interp = parsePpmInterp(opt_.ppmInterp);
  cfg.device = parsePpmDevice(opt_.ppmDevice);
  cfg.symmetric = !opt_.ppmMinMaxBounds;
  cfg.vmax = opt_.ppmVmax;
  cfg.vmin = std::isnan(opt_.ppmVmin) ? -opt_.ppmVmax : opt_.ppmVmin;
  cfg.width = opt_.ppmWidth;
  cfg.sync_writes = sync_writes_;
  // default position: the plane goes through the source
  const int normal_axis = cfg.plane == PpmPlane::XY   ? 2
                          : cfg.plane == PpmPlane::XZ ? 1
                                                      : 0;
  cfg.position =
      std::isnan(opt_.ppmPos) ? src_coord_[normal_axis] : opt_.ppmPos;

  // node (i, j, k) is i + j*nx + k*nx*ny: one coordinate list per axis
  std::array<std::vector<float>, 3> coords;
  for (int i = 0; i < nx; ++i)
    coords[0].push_back(m_mesh->nodeCoord(i, 0));
  for (int j = 0; j < ny; ++j)
    coords[1].push_back(m_mesh->nodeCoord(j * nx, 1));
  for (int k = 0; k < nz; ++k)
    coords[2].push_back(m_mesh->nodeCoord(int(k * plane), 2));

  ppm_.init(cfg, coords, m_mesh->getOrder(), dt_, ppm_interval_);

  cout << "PPM images: plane " << opt_.ppmPlane << ", layer " << ppm_.layer()
       << " at " << ppm_.layerPosition() << " m (requested " << cfg.position
       << " m), " << ppm_.width() << " x " << ppm_.height() << " pixels of "
       << ppm_.pixelSize() << " m, every " << ppm_interval_ << " steps, "
       << opt_.ppmFormat << ", " << opt_.ppmColormap << ", norm "
       << opt_.ppmNorm << ", interp " << opt_.ppmInterp << ", device "
       << opt_.ppmDevice << endl;
}

std::string SEMproxy::quantPath(int timestep) const {
  return (std::filesystem::path(quant_folder_) /
          ("qsnap-" + std::to_string(timestep) + ".bin"))
      .string();
}

// Decode the kind, size and allocate the reduced buffer, create the folder
// and write quant-header.json. Called once from the constructor.
void SEMproxy::initQuant() {
  using value_t =
      std::remove_cv_t<std::remove_reference_t<decltype(pnGlobal(0, 0))>>;
  static_assert(std::is_same_v<value_t, float>,
                "quantized output assumes a float pnGlobal");
  const std::uint32_t one = 1;
  if (*reinterpret_cast<const unsigned char*>(&one) != 1)
    throw std::runtime_error("quantized output assumes a little-endian host");

  const int nx = nb_nodes_[0];
  const int ny = nb_nodes_[1];
  const int nz = nb_nodes_[2];
  const std::size_t plane = std::size_t(nx) * ny;
  const std::size_t n = m_mesh->getNumberOfNodes();
  if (n != plane * nz)
    throw std::runtime_error("quantized snapshots: node count is not nx*ny*nz");

  const std::string& kind = opt_.snapshotsQuant;
  quant_is_float_ = (kind == "float32" || kind == "float16");
  quant_on_gpu_ = (opt_.quantWhere == "gpu");
  std::size_t capacity = 0;
  if (quant_is_float_) {
    quant_bits_ = (kind == "float32") ? 32 : 16;
    quant_levels_ = 0;
    quant_units_ = n;
    quant_payload_bytes_ = n * (quant_bits_ / 8);
    capacity = quant_payload_bytes_;
  } else {
    quant_bits_ = SemProxyOptions::quantUintBits(kind);
    // 2^N levels between the min and the max of the snapshot. With symmetric
    // bounds [-A, A], 2^N - 1 levels: an odd count puts a level exactly on 0,
    // so the quiet zones are reconstructed as exact zeros.
    quant_levels_ = (std::uint32_t(1) << quant_bits_) -
                    (opt_.quantBounds == "snapshot" ? 0 : 1);
    quant_units_ = (n + 7) / 8;  // groups of 8 values = quant_bits_ bytes
    quant_payload_bytes_ = (n * quant_bits_ + 7) / 8;
    capacity = quant_units_ * quant_bits_;
  }

  if (quant_rle_) {
    quant_sym_bytes_ = quant_is_float_ ? quant_bits_ / 8
                                       : (quant_bits_ <= 8 ? 1 : 2);
    quant_units_ = n;
    capacity = n * quant_sym_bytes_;
    quant_rle_buf_.assign(quant_payload_bytes_, 0);
    if (!quant_is_float_ && quant_bits_ % 8 != 0)
      quant_pack_buf_.assign(quant_payload_bytes_, 0);
  }

  if (quant_on_gpu_) {
#ifdef USE_KOKKOS
    quant_dev_ = Kokkos::View<unsigned char*, Layout, MemSpace>("quantBuffer",
                                                                capacity);
#else
    throw std::runtime_error("--quant-where gpu requires a Kokkos build");
#endif
  } else {
    quant_host_.assign(capacity, 0);
  }

  cout << "Quantized snapshots: " << kind << " (" << quant_bits_
       << " bits/value), bounds " << opt_.quantBounds << ", computed on "
       << opt_.quantWhere << ", " << quant_payload_bytes_
       << " payload bytes per snapshot" << endl;

  std::filesystem::create_directories(quant_folder_);
  if (!std::filesystem::is_directory(quant_folder_))
    throw std::runtime_error("quant folder is not a directory: " +
                             quant_folder_);

  const std::filesystem::path header_path =
      std::filesystem::path(quant_folder_) / "quant-header.json";
  std::ofstream h(header_path);
  if (!h) throw std::runtime_error("Cannot open " + header_path.string());
  h << "{\n"
    << "  \"format\": \"qsnap\",\n"
    << "  \"version\": " << kQuantVersion << ",\n"
    << "  \"file_header_bytes\": " << kQuantHeaderBytes << ",\n"
    << "  \"kind\": " << jsonString(kind) << ",\n"
    << "  \"bits\": " << quant_bits_ << ",\n"
    << "  \"levels\": " << quant_levels_ << ",\n"
    << "  \"bounds\": " << jsonString(opt_.quantBounds) << ",\n"
    << "  \"amax\": "
    << (opt_.quantBounds == "fixed" ? jsonFloat(opt_.quantAmax) : "null")
    << ",\n"
    << "  \"where\": " << jsonString(opt_.quantWhere) << ",\n"
    << "  \"encoding\": "
    << jsonString(!quant_rle_ ? "raw" : (quant_rle_delta_ ? "delta+rle" : "rle"))
    << ",\n"
    << "  \"symbol_bytes\": " << quant_sym_bytes_ << ",\n"
    << "  \"payload_bytes\": " << quant_payload_bytes_ << ",\n"
    << "  \"nodes\": " << n << ",\n"
    << "  \"nx\": " << nx << ",\n"
    << "  \"ny\": " << ny << ",\n"
    << "  \"nz\": " << nz << ",\n"
    << "  \"order\": " << m_mesh->getOrder() << ",\n"
    << "  \"ex\": " << nb_elements_[0] << ",\n"
    << "  \"ey\": " << nb_elements_[1] << ",\n"
    << "  \"ez\": " << nb_elements_[2] << ",\n"
    << "  \"interval\": " << snap_time_interval_ << ",\n"
    << "  \"dt\": " << jsonFloat(dt_) << ",\n"
    << "  \"x\": [";
  for (int i = 0; i < nx; ++i)
    h << (i ? ", " : "") << jsonFloat(m_mesh->nodeCoord(i, 0));
  h << "],\n  \"y\": [";
  for (int j = 0; j < ny; ++j)
    h << (j ? ", " : "") << jsonFloat(m_mesh->nodeCoord(j * nx, 1));
  h << "],\n  \"z\": [";
  for (int k = 0; k < nz; ++k)
    h << (k ? ", " : "") << jsonFloat(m_mesh->nodeCoord(int(k * plane), 2));
  h << "]\n}\n";
  h.close();
  if (!h) throw std::runtime_error("Cannot write " + header_path.string());
  metrics_.header_bytes += std::filesystem::file_size(header_path);
}

// Min/max of the newest time column (i1), then the bounds (uint kinds) and
// the scale (float16) used for this snapshot. On the device the host only
// receives the two scalars; on the host the loop reads every node, which
// brings the whole column to the host (unified memory).
void SEMproxy::quantBounds() {
  const int n = m_mesh->getNumberOfNodes();
  float dmin = std::numeric_limits<float>::max();
  float dmax = std::numeric_limits<float>::lowest();
#ifdef USE_KOKKOS
  if (quant_on_gpu_) {
    Kokkos::MinMaxScalar<float> mm;
    mm.min_val = dmin;
    mm.max_val = dmax;
    Kokkos::parallel_reduce("quantMinMax", Kokkos::RangePolicy<>(0, n),
                            QuantMinMaxFunctor<arrayReal>{pnGlobal, i1},
                            Kokkos::MinMax<float>(mm));
    Kokkos::fence();
    dmin = mm.min_val;
    dmax = mm.max_val;
  } else
#endif
  {
    for (int i = 0; i < n; ++i) {
      const float v = pnGlobal(i, i1);
      if (v < dmin) dmin = v;
      if (v > dmax) dmax = v;
    }
  }
  quant_dmin_ = dmin;
  quant_dmax_ = dmax;

  const float amax = std::max(std::fabs(dmin), std::fabs(dmax));
  const float a = (opt_.quantBounds == "fixed") ? opt_.quantAmax : amax;
  if (opt_.quantBounds == "snapshot") {
    quant_vmin_ = dmin;
    quant_vmax_ = dmax;
  } else {
    quant_vmin_ = -a;
    quant_vmax_ = a;
  }

  // float16 keeps ~3 significant digits but only for |v| in [6e-5, 65504]
  // (subnormals down to 6e-8). With bounds "snapshot" the field is converted
  // as it is; otherwise it is first divided by a power of two (exact) that
  // brings the amplitude a into [2^14, 2^15), to use the whole exponent range.
  quant_scale_ = 1.f;
  if (quant_is_float_ && quant_bits_ == 16 && opt_.quantBounds != "snapshot" &&
      a > 0 && std::isfinite(a))
    quant_scale_ = std::ldexp(1.f, std::ilogb(a) - 14);
}

// Map column i1 into the reduced buffer (device view or host vector).
void SEMproxy::quantEncode() {
  QuantEncodeFunctor<arrayReal> f;
  f.pn = pnGlobal;
  f.col = i1;
  f.out = nullptr;
  f.n = m_mesh->getNumberOfNodes();
  f.is_float = quant_is_float_;
  f.bits = quant_bits_;
  f.vmin = double(quant_vmin_);
  f.maxq = quant_is_float_ ? 0.0 : double(quant_levels_ - 1);
  const double range = double(quant_vmax_) - double(quant_vmin_);
  f.inv = range > 0 ? f.maxq / range : 0.0;  // constant field: every q is 0
  f.inv_scale = 1.f / quant_scale_;
  f.unpacked = quant_rle_;
  f.sym_bytes = quant_sym_bytes_;
  const int units = int(quant_units_);

#ifdef USE_KOKKOS
  if (quant_on_gpu_) {
    f.out = quant_dev_.data();
    Kokkos::parallel_for("quantEncode", Kokkos::RangePolicy<>(0, units), f);
    Kokkos::fence();  // the buffer is read by the host right after
    return;
  }
#endif
  f.out = quant_host_.data();
  for (int u = 0; u < units; ++u) f(u);
}

void SEMproxy::quantRle() {
  const std::size_t n = m_mesh->getNumberOfNodes();
  const unsigned char* sym = quant_host_.data();
#ifdef USE_KOKKOS
  if (quant_on_gpu_) sym = quant_dev_.data();
#endif
  std::size_t runs = 0;
  const auto t0 = std::chrono::steady_clock::now();
  const std::size_t sz = rle::encode(sym, n, quant_sym_bytes_, quant_rle_delta_,
                                    quant_rle_buf_.data(),
                                    quant_payload_bytes_ - 1, &runs);
  if (sz != rle::kFail) {
    quant_out_ = quant_rle_buf_.data();
    quant_out_bytes_ = sz;
    quant_out_encoding_ = quant_rle_delta_ ? 3 : 1;
  } else {
    if (quant_pack_buf_.empty()){
      quant_out_ = sym;
    } else {
      rle::packBits(sym, n, quant_sym_bytes_, quant_bits_,
                    quant_pack_buf_.data());
      quant_out_ = quant_pack_buf_.data();
    }
    quant_out_bytes_ = quant_payload_bytes_;
    quant_out_encoding_ = 0;
    metrics_.quant_rle_fallbacks++;
  }
  const double s = secondsBetween(t0, std::chrono::steady_clock::now());
  metrics_.quant_rle_s += s;
  rle_stats_.push_back({-1, quant_payload_bytes_, quant_out_bytes_, runs, quant_out_encoding_, s});
}

// Write the header and the reduced buffer to qsnap-<timestep>.bin. In gpu
// mode this is where the host reads the reduced data (page migration of the
// buffer only), so that transfer is part of this timer.
void SEMproxy::writeQuant(int timestep) {
  unsigned char hdr[kQuantHeaderBytes] = {0};
  auto put = [&hdr](std::size_t off, const auto& v) {
    std::memcpy(hdr + off, &v, sizeof(v));
  };
  std::memcpy(hdr, "QSNP", 4);
  put(4, kQuantVersion);
  put(8, kQuantHeaderBytes);
  put(12, quant_is_float_ ? kQuantKindFloat : kQuantKindUint);
  put(16, std::uint32_t(quant_bits_));
  put(20, quant_rle_ ? quant_out_encoding_ :  std::uint32_t(0));
  put(24, std::uint32_t(timestep));
  put(28, quant_levels_);
  put(32, std::uint64_t(m_mesh->getNumberOfNodes()));
  put(40, std::uint64_t(quant_rle_ ? quant_out_bytes_ : quant_payload_bytes_));
  put(48, quant_vmin_);
  put(52, quant_vmax_);
  put(56, quant_dmin_);
  put(60, quant_dmax_);
  put(64, quant_scale_);
  put(68, std::uint32_t(opt_.quantBounds == "fixed" ? kQuantFlagFixedBounds
                                                    : 0));

  const unsigned char* payload = quant_host_.data();
#ifdef USE_KOKKOS
  if (quant_on_gpu_) payload = quant_dev_.data();
#endif
  std::size_t payload_bytes = quant_payload_bytes_;
  if (quant_rle_) {
    payload = quant_out_;
    payload_bytes = quant_out_bytes_;
    rle_stats_.back().step = timestep;
  }

  const std::string path = quantPath(timestep);
  std::ofstream file(path, std::ios::binary | std::ios::out);
  file.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
  file.write(reinterpret_cast<const char*>(payload), payload_bytes);
  file.close();
  if (!file) throw std::runtime_error("Cannot write quantized snapshot " + path);
  if (sync_writes_) syncFile(path);
}

// Force the data of an already closed file to the disk (--sync-writes).
void SEMproxy::syncFile(const std::string& path) {
  const int fd = ::open(path.c_str(), O_RDONLY);
  if (fd < 0)
    throw std::runtime_error("open " + path + " for fsync: " +
                             std::strerror(errno));
  if (::fsync(fd) != 0) {
    const int err = errno;
    ::close(fd);
    throw std::runtime_error("fsync " + path + ": " + std::strerror(err));
  }
  if (::close(fd) != 0)
    throw std::runtime_error("close " + path + ": " + std::strerror(errno));
}

void SEMproxy::writeRleStats() {
  if (!quant_rle_) return ;
  const std::filesystem::path path = 
      std::filesystem::path(quant_folder_) / "rle-stats.csv";
  std::ofstream out(path);
  if (!out) throw std::runtime_error("Cannot open " + path.string());
  out << "step,raw_bytes,rle_bytes,ratio,runs,encoding,encode_s\n";
  for (const RleStat& s : rle_stats_)
    out << s.step << ',' << s.raw_bytes << ',' << s.out_bytes << ','
        << jsonDouble(double(s.raw_bytes) / double(s.out_bytes)) << ','
        << s.runs << ',' << s.encoding << ',' << jsonDouble(s.encode_s)
        << '\n';
  out.close();
  if (!out) throw std::runtime_error("Cannot write " + path.string()); 
}

void SEMproxy::writeMetrics() {
  writeRleStats();
  char host[256] = {0};
  if (gethostname(host, sizeof(host) - 1) != 0) std::strcpy(host, "unknown");

  const std::string& path = opt_.metricsFile;
  std::ofstream out(path);
  if (!out) throw std::runtime_error("Cannot open the metrics file " + path);

  // Cost of one steady_clock::now(), to judge the timers placed around short
  // per-step work (in-situ seismogram analyses): each such timer adds two calls.
  using sclock = std::chrono::steady_clock;
  constexpr int kClockCalls = 1000000;
  volatile std::int64_t sink = 0;
  const sclock::time_point c0 = sclock::now();
  for (int i = 0; i < kClockCalls; ++i)
    sink = sink + sclock::now().time_since_epoch().count();
  const double clock_now_s = secondsBetween(c0, sclock::now()) / kClockCalls;

  const auto& m = metrics_;
  out << "{\n"
      << "  \"hostname\": " << jsonString(host) << ",\n"
      << "  \"steady_clock_now_s\": " << jsonDouble(clock_now_s) << ",\n"
      << "  \"options\": {\n"
      << "    \"ex\": " << nb_elements_[0] << ",\n"
      << "    \"ey\": " << nb_elements_[1] << ",\n"
      << "    \"ez\": " << nb_elements_[2] << ",\n"
      << "    \"order\": " << m_mesh->getOrder() << ",\n"
      << "    \"lx\": " << jsonFloat(domain_size_[0]) << ",\n"
      << "    \"ly\": " << jsonFloat(domain_size_[1]) << ",\n"
      << "    \"lz\": " << jsonFloat(domain_size_[2]) << ",\n"
      << "    \"mesh\": " << jsonString(opt_.mesh) << ",\n"
      << "    \"implem\": " << jsonString(opt_.implem) << ",\n"
      << "    \"method\": " << jsonString(opt_.method) << ",\n"
      << "    \"dt\": " << jsonFloat(dt_) << ",\n"
      << "    \"auto_dt\": " << jsonBool(opt_.autodt) << ",\n"
      << "    \"timemax\": " << jsonFloat(timemax_) << ",\n"
      << "    \"num_sample\": " << num_sample_ << ",\n"
      << "    \"receivers\": " << rcv_coords_.size() << ",\n"
      << "    \"use_snapshots\": " << jsonBool(is_snapshots_) << ",\n"
      << "    \"snapshots_interval\": " << snap_time_interval_ << ",\n"
      << "    \"snapshots_folder\": " << jsonString(snap_folder_) << ",\n"
      << "    \"snapshots_format\": " << jsonString(snap_use_csv_ ? "csv" : "bin") << ",\n"
      << "    \"snapshots_use_headers\": " << jsonBool(snap_use_header_) << ",\n"
      << "    \"use_slices\": " << jsonBool(is_slices_) << ",\n"
      << "    \"slices_folder\": " << jsonString(slice_folder_) << ",\n"
      << "    \"slice_z_requested\": " << jsonFloat(slice_z_req_) << ",\n"
      << "    \"slice_k\": " << (is_slices_ ? std::to_string(slice_k_) : "null") << ",\n"
      << "    \"slice_z\": " << (is_slices_ ? jsonFloat(slice_z_) : "null") << ",\n"
      << "    \"use_ppm\": " << jsonBool(is_ppm_) << ",\n"
      << "    \"ppm_folder\": " << jsonString(opt_.ppmFolder) << ",\n"
      << "    \"ppm_interval\": " << ppm_interval_ << ",\n"
      << "    \"ppm_plane\": " << jsonString(opt_.ppmPlane) << ",\n"
      << "    \"ppm_layer\": " << (is_ppm_ ? std::to_string(ppm_.layer()) : "null") << ",\n"
      << "    \"ppm_position\": " << (is_ppm_ ? jsonFloat(ppm_.layerPosition()) : "null") << ",\n"
      << "    \"ppm_width\": " << (is_ppm_ ? std::to_string(ppm_.width()) : "null") << ",\n"
      << "    \"ppm_height\": " << (is_ppm_ ? std::to_string(ppm_.height()) : "null") << ",\n"
      << "    \"ppm_format\": " << jsonString(opt_.ppmFormat) << ",\n"
      << "    \"ppm_colormap\": " << jsonString(opt_.ppmColormap) << ",\n"
      << "    \"ppm_norm\": " << jsonString(opt_.ppmNorm) << ",\n"
      << "    \"ppm_minmax_bounds\": " << jsonBool(opt_.ppmMinMaxBounds) << ",\n"
      << "    \"ppm_interp\": " << jsonString(opt_.ppmInterp) << ",\n"
      << "    \"ppm_device\": " << jsonString(opt_.ppmDevice) << ",\n"
      << "    \"sync_writes\": " << jsonBool(sync_writes_) << ",\n"
      << "    \"snapshots_quant\": " << jsonString(opt_.snapshotsQuant) << ",\n"
      << "    \"quant_where\": " << jsonString(opt_.quantWhere) << ",\n"
      << "    \"quant_bounds\": " << jsonString(opt_.quantBounds) << ",\n"
      << "    \"quant_amax\": " << jsonFloat(opt_.quantAmax) << ",\n"
      << "    \"quant_folder\": " << jsonString(quant_folder_) << ",\n"
      << "    \"quant_rle\": " << jsonBool(quant_rle_) << ",\n"
      << "    \"quant_rle_delta\": " << jsonBool(quant_rle_delta_) << ",\n"
      << "    \"seismograms_folder\": " << jsonString(seismograms_data_folder_) << ",\n"
      << "    \"ins_interval\": " << in_situ_interval_ << ",\n"
      << "    \"ins_seismos_compute_stats\": " << jsonBool(in_situ_seismos_compute_stats_) << ",\n"
      << "    \"ins_seismos_compute_peaks\": " << jsonBool(in_situ_seismos_compute_peaks_) << ",\n"
      << "    \"piloting\": " << jsonBool(use_piloting_) << ",\n"
      << "    \"metrics_file\": " << jsonString(path) << "\n"
      << "  },\n"
      << "  \"nodes\": " << m_mesh->getNumberOfNodes() << ",\n"
      << "  \"nx\": " << nb_nodes_[0] << ",\n"
      << "  \"ny\": " << nb_nodes_[1] << ",\n"
      << "  \"nz\": " << nb_nodes_[2] << ",\n"
      << "  \"time_loop_s\": " << jsonDouble(m.time_loop_s) << ",\n"
      << "  \"compute_s\": " << jsonDouble(m.compute_s) << ",\n"
      << "  \"compute_steps\": " << m.compute_steps << ",\n"
      << "  \"compute_after_output_s\": " << jsonDouble(m.compute_after_output_s) << ",\n"
      << "  \"compute_after_output_steps\": " << m.compute_after_output_steps << ",\n"
      << "  \"snapshot_write_s\": " << jsonDouble(m.snapshot_write_s) << ",\n"
      << "  \"snapshot_count\": " << m.snapshot_count << ",\n"
      << "  \"slice_extract_s\": " << jsonDouble(m.slice_extract_s) << ",\n"
      << "  \"slice_write_s\": " << jsonDouble(m.slice_write_s) << ",\n"
      << "  \"slice_count\": " << m.slice_count << ",\n"
      << "  \"snapshot_bytes\": " << m.snapshot_bytes << ",\n"
      << "  \"slice_bytes\": " << m.slice_bytes << ",\n"
      << "  \"header_bytes\": " << m.header_bytes << ",\n"
      << "  \"seismo_bytes\": " << m.seismo_bytes << ",\n"
      << "  \"insitu_seismos_stats_s\": " << jsonDouble(m.insitu_seismos_stats_s) << ",\n"
      << "  \"insitu_seismos_peaks_s\": " << jsonDouble(m.insitu_seismos_peaks_s) << ",\n"
      << "  \"insitu_seismos_count\": " << m.insitu_seismos_count << ",\n"
      << "  \"insitu_seismos_write_s\": " << jsonDouble(m.insitu_seismos_write_s) << ",\n"
      << "  \"insitu_seismos_fsync_s\": " << jsonDouble(m.insitu_seismos_fsync_s) << ",\n"
      << "  \"insitu_seismos_bytes\": " << m.insitu_seismos_bytes << ",\n"
      << "  \"seismo_record_s\": " << jsonDouble(m.seismo_record_s) << ",\n"
      << "  \"seismo_write_s\": " << jsonDouble(m.seismo_write_s) << ",\n"
      << "  \"seismo_fsync_s\": " << jsonDouble(m.seismo_fsync_s) << ",\n"
      << "  \"ppm_total_s\": " << jsonDouble(ppm_.metrics().total_s) << ",\n"
      << "  \"ppm_extract_s\": " << jsonDouble(ppm_.metrics().extract_s) << ",\n"
      << "  \"ppm_minmax_s\": " << jsonDouble(ppm_.metrics().minmax_s) << ",\n"
      << "  \"ppm_render_s\": " << jsonDouble(ppm_.metrics().render_s) << ",\n"
      << "  \"ppm_transfer_s\": " << jsonDouble(ppm_.metrics().transfer_s) << ",\n"
      << "  \"ppm_encode_s\": " << jsonDouble(ppm_.metrics().encode_s) << ",\n"
      << "  \"ppm_write_s\": " << jsonDouble(ppm_.metrics().write_s) << ",\n"
      << "  \"ppm_fsync_s\": " << jsonDouble(ppm_.metrics().fsync_s) << ",\n"
      << "  \"ppm_count\": " << ppm_.metrics().count << ",\n"
      << "  \"ppm_image_bytes\": " << ppm_.metrics().image_bytes << ",\n"
      << "  \"ppm_meta_bytes\": " << ppm_.metrics().meta_bytes << ",\n"
      << "  \"quant_bounds_s\": " << jsonDouble(m.quant_bounds_s) << ",\n"
      << "  \"quant_encode_s\": " << jsonDouble(m.quant_encode_s) << ",\n"
      << "  \"quant_write_s\": " << jsonDouble(m.quant_write_s) << ",\n"
      << "  \"quant_rle_s\": " << jsonDouble(m.quant_rle_s) << ",\n"
      << "  \"quant_rle_fallbacks\": " << m.quant_rle_fallbacks << ",\n"
      << "  \"quant_count\": " << m.quant_count << ",\n"
      << "  \"quant_bytes\": " << m.quant_bytes << ",\n"
      << "  \"quant_payload_bytes\": "
      << (is_quant_ ? std::uintmax_t(quant_payload_bytes_) * m.quant_count : 0) << ",\n"
      << "  \"piloting_time\": " << jsonDouble(m.piloting_time_s) << "\n"
      << "}\n";
  out.close();
  if (!out) throw std::runtime_error("Cannot write the metrics file " + path);
  std::cout << "Metrics save successfully at : "
            << std::filesystem::absolute(path) << std::endl;
}
