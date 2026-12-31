/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * nnp_probe_fixture.h — ZWRT NNP Silicon Probe (`PROBE-01..08`) Live
 * Hardware Table Fixture Installer, Dual-Chip (`ZX279133` 20-Way / `ZX279132`
 * 16-Way) GF(2) Bucket Saturation Prover, Stimulus Packet Synthesizer, and
 * Strict-Schema `probe_results.json` Producer.
 *
 * Pure C11 / Linux Kernel C (`__KERNEL__` & userspace), zero external libs,
 * zero floating-point, strictly `< 512B` AArch64 stack frame per function.
 */
#ifndef NNP_PROBE_FIXTURE_H
#define NNP_PROBE_FIXTURE_H

#include "nnp_probe.h"

#define NNP_PROBE08_UDP_DPORT       0x5038U
#define NNP_PROBE08_HIGH_BASE_PC    8176U
#define NNP_PROBE08_WALL_END_PC     8192U
#define NNP_PROBE08_CPU_QUEUE       5U
#define NNP_PROBE08_META3_TAG       0x02905008U
#define NNP_PROBE_DEFAULT_PON_GEM   0x0401U

struct nnp_probe_v4_key {
	uint32_t src_ip;
	uint32_t dst_ip;
	uint16_t sport;
	uint16_t dport;
	uint8_t  proto;
	uint16_t ingress_vid12;
};

/* Optional real-silicon IDM TX/RX packet injection & hardware counter hooks */
struct nnp_probe_hw_obs {
	bool     hw_executed;
	bool     punt_captured;
	uint8_t  punt_cpu_queue;
	uint16_t punt_frame_len;
	uint32_t punt_idm_meta3;
	int32_t  bmu_free_delta;
	uint32_t pon_runt_tx_140;
	uint64_t me_eop_delta;
};

struct nnp_probe_hw_hooks {
	void *hw_ctx;
	int (*read_bmu_and_runt)(void *hw_ctx, uint32_t *out_bmu_free,
				 uint32_t *out_pon_runt_140,
				 uint64_t *out_me_eop_sum);
	int (*inject_and_observe)(void *hw_ctx, uint8_t probe_idx,
				  uint8_t src_hw_port,
				  const uint8_t *pkt, uint16_t pkt_len,
				  bool expect_cpu_punt,
				  uint32_t expected_meta3,
				  struct nnp_probe_hw_obs *out_obs);
};

/*
 * Heap/vzalloc-allocated scratch workspace so EVERY fixture/executor function
 * stays strictly `< 256B` stack frame under `-Wframe-larger-than=512`.
 */
struct nnp_probe_workspace {
	/* GF(2) 32x39 RREF ZCAM collision solver scratch */
	uint32_t gf2_cols[39];
	uint64_t gf2_rows[32];
	uint64_t gf2_null_basis[16];
	int8_t   gf2_pivot_col[32];
	uint8_t  gf2_is_pivot[39];
	uint8_t  gf2_basis_cnt;
	struct nnp_probe_v4_key coll21[21];

	/* Installed fixture verification telemetry */
	uint16_t nh_ids[5]; /* 1..4 */
	uint16_t bucket_ways_installed;
	bool     bucket_saturation_enospc_ok;
	bool     sdt0_hotswitch_w1_3_ok;

	/* Packet stimulus & expected/observed wire frame scratch */
	uint8_t  in_pkt[256];
	uint16_t in_pkt_len;
	uint8_t  wire_pkt[256];
	uint16_t wire_pkt_len;
	uint8_t  eval_l3_mut[128];
	char     pkt_hex[520];
	char     sha_hex[68];

	/* Hardware execution summary */
	uint32_t bmu_free_before;
	uint32_t bmu_free_after;
	uint64_t hw_me_eop_total_delta;
	uint16_t hw_injected_count;
	uint16_t hw_punt_captured_count;
	struct nnp_probe_hw_obs hw_obs[8];
};

/*
 * Deterministically solve the 32x39 GF(2) linear system over
 * `(src_ip[23:0], sport[14:0])` so all `count` (`<= 21`) returned IPv4 5-tuple
 * keys share the exact same `(crc16_1021, crc16_8005)` hash in `SDT 2` (`tid5=2`).
 */
int nnp_probe_synth_zcam20_keys(struct nnp_probe_workspace *ws,
				   unsigned int count,
				   uint32_t dst_ip, uint16_t dport,
				   uint8_t proto, uint16_t ingress_vid12);

/*
 * Install the complete `PROBE-01..08` table fixture into `drv` (and through
 * `drv->hw_ops` into live silicon SMMU0 ERAM + ZCAM when attached to hardware),
 * including chip-aware 20-Way (`0x9133`) vs 16-Way (`0x9132`, `CP-DBG-08`)
 * single-bucket saturation + `-ENOSPC` overflow verification.
 */
int nnp_probe_install_fixture(struct nnp_driver *drv,
				 struct nnp_probe_workspace *ws);

/*
 * Execute all 8 silicon probes (`PROBE-01..08`) against `drv` (including live
 * `SDT 0` `word0` atomic hot-switch readback check + optional real-hardware IDM
 * packet injection hooks `opt_hw`) and format a strict-whitelist
 * `nnp-probe-v2-golden/2.2-m8`-compatible `probe_results.json` into `out_json`.
 */
int nnp_probe_execute_suite(struct nnp_driver *drv,
			       const uint8_t *opt_probe_fw,
			       size_t opt_probe_fw_len,
			       struct nnp_probe_workspace *ws,
			       const struct nnp_probe_hw_hooks *opt_hw,
			       char *out_json, size_t json_cap,
			       size_t *out_json_len);

#endif /* NNP_PROBE_FIXTURE_H */
