//************************************************************************
//   proxy application v.0.0.1
//
//  semproxy.hpp: the main interface of SEM proxy application
//
//************************************************************************

#ifndef SEMPROXY_HPP_
#define SEMPROXY_HPP_

#include <data_type.h>
#include <model_struct.h>
#include <model_unstruct.h>
#include <solver_factory.h>
#include <piloting.h>
#include <utils.h>

#include <cstdint>
#include <memory>
#include <string>
#include <variant>
#include <vector>

#include "insitu_ppm.h"
#include "sem_proxy_options.h"

/**
 * @class SEMproxy
 */

class SEMproxy
{
 public:
  /**
   * @brief Constructor of the SEMproxy class
   */
  SEMproxy(const SemProxyOptions& cfg);

  /**
   * @brief Destructor of the SEMproxy class
   */
  ~SEMproxy() {};

  /**
   * @brief Initialize the simulation.
   * @post run()
   */
  void initFiniteElem()
  {
    init_arrays();
    init_source();
  };

  /**
   * @brief Run the simulation.
   * @pre This must be called after init()
   * @post Optional printout performance resutls
   */
  void run();

  /**
   * @brief Computes optimal time step using CFL stability condition for seismic
   * wave propagation
   *
   * Calculates the maximum stable time step for explicit finite difference
   * schemes using the CFL condition: dt ≤ CFL_factor × min_spacing / (√D ×
   * v_max) where D is the number of dimension.
   *
   * @param cfl_factor Stability factor (0.5-0.7 for 2nd-order, 0.3-0.4 for
   * higher-order schemes)
   * @return dt the max timestep.
   *
   * @note Typical values: 0.5-0.7 for 2nd-order, 0.3-0.4 for higher-order
   * schemes
   * @warning Must be called before time-stepping loop to ensure numerical
   * stability
   *
   */
  float find_cfl_dt(float cfl_factor);

  void saveSnapshotCsv(int timestep);
  void saveSnapshotBin(int timestep);
  void saveSnapshot(int timestep);
  void computeInSituStats(int timestep);
  void computeInSituQuart(int timestep);
  void computeInSitu(int timestep);
  void computeInSituSeismosStats(int timestep);
  void computeInSituSeismosPeaks(int timestep);
  void computeInSituSeismos(int timestep);
  // Write insitu_results.json / insitu_metrics.json in the seismograms folder
  // (same layout as adhoc_results.json / adhoc_metrics.json)
  void saveInSituSeismos(void);

  // z-slice output, two separately timed steps: copy layer k of column i1
  // into slice_buf_, then write slice_buf_ to slice-<timestep>.dat
  void extractSlice();
  void writeSlice(int timestep);

  // quantized snapshot output (--snapshots-quant), three separately timed
  // steps: min/max of column i1, mapping into the reduced buffer, file write.
  // The first two run on the device or on the host (--quant-where).
  void quantBounds();
  void quantEncode();
  void quantRle(); // lossless stage on the reduced buffer (--quant-rle)
  void writeQuant(int timestep);

  void saveSeismograms(void);
  int getSeismosLoC(void);

  // Write timers, counts and byte totals of the run to --metrics-file
  void writeMetrics();

 private:
  int i1 = 0;
  int i2 = 1;

  // proper to cartesian mesh
  // or any structured mesh
  int nb_elements_[3] = {0};
  int nb_nodes_[3] = {0};
  std::array<float, 3> src_coord_ = {0};
  std::array<float, 3> rcv_coord_ = {0};
  float domain_size_[3] = {0};

  // snapshots
  bool is_snapshots_;
  int snap_time_interval_;
  std::string snap_folder_;
  bool snap_use_csv_ = 0;
  bool snap_use_header_ = 0;

  // in-situ
  size_t in_situ_interval_ = 0;
  size_t in_situ_k_ = 0; /* Number of iterations passed in in-situ */
  bool in_situ_active_ = false;
  bool in_situ_compute_stats_ = false;
  bool in_situ_compute_quarts_ = false;

  /* Piloting */
  bool use_piloting_ = false;
  std::string piloting_file_;
  Piloting::PilotingMap pilot_map_;
  size_t snap_now_counter = 0, snap_now_target = 0;

  real_t in_situ_min_ = 0;
  real_t in_situ_max_ = 0;
  real_t in_situ_mean_ = 0;
  real_t in_situ_quartiles_[3] = {0, 0, 0};

  // in-situ seismograms: one value per receiver, updated at each in-situ step
  // (accumulated in double, like the float64 of pandas in the adhoc script)
  size_t in_situ_seismos_k_ = 0; /* Number of samples passed in in-situ */
  bool in_situ_seismos_active_ = false;
  bool in_situ_seismos_compute_stats_ = false;
  bool in_situ_seismos_compute_peaks_ = false;

  std::vector<double> in_situ_seismos_min_;
  std::vector<double> in_situ_seismos_max_;
  std::vector<double> in_situ_seismos_mean_;
  std::vector<double> in_situ_seismos_m2_; /* sum of squared deviations (Welford) */
  std::vector<double> in_situ_seismos_peak_abs_;
  std::vector<double> in_situ_seismos_t_peak_;


  // slices
  bool is_slices_ = false;
  std::string slice_folder_;
  int slice_k_ = 0;           // node layer written
  float slice_z_ = 0;         // z of that layer
  float slice_z_req_ = 0;     // z asked with --slice-z
  std::vector<float> slice_buf_;  // nx*ny values, allocated once

  // in-situ visualisation (PPM images of a slice), see insitu_ppm.h
  bool is_ppm_ = false;
  int ppm_interval_ = 0;  // steps between two images
  InSituPpm ppm_;

  // quantized snapshots
  bool is_quant_ = false;
  std::string quant_folder_;
  bool quant_is_float_ = false;   // float32/float16 (else linear uint)
  int quant_bits_ = 0;            // bits per value
  bool quant_on_gpu_ = true;      // --quant-where
  std::uint32_t quant_levels_ = 0;  // uint kinds: number of levels
  std::size_t quant_payload_bytes_ = 0;  // bytes written per snapshot
  std::size_t quant_units_ = 0;   // loop count: values (float), groups of 8 (uint)
  // state of the current snapshot, set by quantBounds()
  float quant_dmin_ = 0, quant_dmax_ = 0;  // min/max of the field
  float quant_vmin_ = 0, quant_vmax_ = 0;  // bounds of the uint mapping
  float quant_scale_ = 1;                  // float16: stored value = p / scale
  std::vector<unsigned char> quant_host_;  // reduced data, host mode

  // lossless stage (--quant-rle). With it, the reduced buffer holds one
  bool quant_rle_ = false;
  bool quant_rle_delta_ = false;
  int quant_sym_bytes_ = 0;
  std::vector<unsigned char> quant_rle_buf_;
  std::vector<unsigned char> quant_pack_buf_;

  const unsigned char* quant_out_ = nullptr;
  std::size_t quant_out_bytes_ = 0;
  std::uint32_t quant_out_encoding_ = 0; // 0 raw, 1 rle, 3 delta + rle;

  struct RleStat
  {
    int step;
    std::size_t raw_bytes, out_bytes, runs;
    std::uint32_t encoding;
    double encode_s;
  };

  std::vector<RleStat> rle_stats_;

#ifdef USE_KOKKOS
  Kokkos::View<unsigned char*, Layout, MemSpace> quant_dev_;  // gpu mode
#endif

  bool sync_writes_ = false;
  SemProxyOptions opt_;  // kept for the metrics file

  // run metrics (steady_clock seconds, counts, bytes on disk)
  struct RunMetrics
  {
    double time_loop_s = 0;
    double compute_s = 0;
    int compute_steps = 0;
    double compute_after_output_s = 0;
    int compute_after_output_steps = 0;
    double snapshot_write_s = 0;
    int snapshot_count = 0;
    double slice_extract_s = 0;
    double slice_write_s = 0;
    int slice_count = 0;
    std::uintmax_t snapshot_bytes = 0;
    std::uintmax_t slice_bytes = 0;
    std::uintmax_t header_bytes = 0;
    std::uintmax_t seismo_bytes = 0;
    double seismo_record_s = 0;  // reading p at the receivers, every step
    double seismo_write_s = 0;   // seismogram CSV (+ headers.csv), no fsync
    double seismo_fsync_s = 0;   // fsync of those files (--sync-writes)
    double insitu_seismos_stats_s = 0;
    double insitu_seismos_peaks_s = 0;
    int insitu_seismos_count = 0;
    double insitu_seismos_write_s = 0;  // insitu_results.json, no fsync
    double insitu_seismos_fsync_s = 0;  // its fsync (--sync-writes)
    std::uintmax_t insitu_seismos_bytes = 0;
    double quant_bounds_s = 0;
    double quant_encode_s = 0;
    double quant_write_s = 0;
    double quant_rle_s = 0; // Lossless stage (--quant_rle)
    double quant_rle_fallbacks = 0; // snapshot stored raw: RLE did not shrink
    int quant_count = 0;
    std::uintmax_t quant_bytes = 0;
    double piloting_time_s = 0;
  } metrics_;

  // Physical time of output step `step`. computeOneStep(step) writes p at
  // (step + 1) * dt into column i1, and every output (seismograms, snapshots,
  // slices, in-situ) reads i1 after it: they all describe this time.
  float sampleTime(int step) const { return (step + 1) * dt_; }

  std::string snapshotPath(int timestep) const;
  std::string snapshotHeaderPath() const;
  std::string slicePath(int timestep) const;
  void initSlices();
  void initPpm();
  std::string quantPath(int timestep) const;
  void initQuant();
  void writeRleStats(); // <quant-folder>/rle-stats.csv
  static void syncFile(const std::string& path);

  // sismos
  std::ifstream receiver_positions_stream_;
  std::string seismograms_data_folder_;
  std::vector<std::pair<int, std::array<float, 3>>> rcv_coords_ = {};
  bool seismo_use_header_ = 0;

  // physics
  bool isElastic_;

  // time parameters
  float dt_;
  float timemax_;
  int num_sample_;
  // source parameters
  const int myNumberOfRHS = 1;
  const float f0 = 5.;
  const int sourceOrder = 2;
  int myElementSource = 0;

  std::shared_ptr<model::ModelApi<float, int>> m_mesh;
  std::unique_ptr<SEMSolverBase> m_solver;
  SolverUtils myUtils;

  // arrays
  arrayReal myRHSTerm;
  arrayReal pnGlobal;
  vectorInt rhsElement;
  vectorInt rhsElementRcv;
  arrayReal rhsWeights;
  arrayReal rhsWeightsRcv;
  arrayReal pnAtReceiver;
  vectorReal inSituArr;

  // initialize source and RHS
  void init_source();

  // allocate arrays and vectors
  void init_arrays();

  // private methods to pars argv options
  int getPhysic(string physicArg);
  void loadReceiverPositions(string filepath);
  SolverFactory::implemType getImplem(string implemArg);
  SolverFactory::methodType getMethod(string methodArg);
  SolverFactory::meshType getMesh(string meshArg);

};

#endif /* SEMPROXY_HPP_ */
