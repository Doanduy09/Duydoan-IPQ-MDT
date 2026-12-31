/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * nnp_probe.h — ZWRT NNP Silicon Probe (`PROBE-01..08`) Golden JSON
 * Verifier, `0x0303 PROBE_EXPECT` Cryptographic Binder & Locked Diagnostics.
 *
 * Pure C11, zero external libraries, strictly `< 512B` AArch64 stack frame
 * per function (`-Wframe-larger-than=512`).
 */
#ifndef NNP_PROBE_H
#define NNP_PROBE_H

#include "nnp_drv_core.h"

#define NNP_PROBE_ID_MAX_LEN            24U
#define NNP_PROBE_TITLE_MAX_LEN         64U

/* Optional field presence flags inside a parsed probe case */
#define NNP_PFIELD_VERDICT              (1U << 0)
#define NNP_PFIELD_HW_OUT_PORT          (1U << 1)
#define NNP_PFIELD_QID9                 (1U << 2)
#define NNP_PFIELD_PON_GEM_ID16         (1U << 3)
#define NNP_PFIELD_TX_PKT_LEN           (1U << 4)
#define NNP_PFIELD_SPR28                (1U << 5)
#define NNP_PFIELD_SPR29                (1U << 6)
#define NNP_PFIELD_SPR25                (1U << 7)
#define NNP_PFIELD_BMU_FREE_DELTA       (1U << 8)
#define NNP_PFIELD_PON_RUNT_TX_140      (1U << 9)
#define NNP_PFIELD_SDT0_W1_3_PRESERVED  (1U << 10)
#define NNP_PFIELD_IRAM_WRITES_RT       (1U << 11)
#define NNP_PFIELD_FRAME_SHA256         (1U << 12)

/* Per-probe failure bitmask (`0 == PASS`) */
#define NNP_PFAIL_MISSING_OBSERVED      (1U << 0)
#define NNP_PFAIL_VERDICT               (1U << 1)
#define NNP_PFAIL_HW_OUT_PORT           (1U << 2)
#define NNP_PFAIL_QID9                  (1U << 3)
#define NNP_PFAIL_PON_GEM_ID16          (1U << 4)
#define NNP_PFAIL_TX_PKT_LEN            (1U << 5)
#define NNP_PFAIL_SPR28                 (1U << 6)
#define NNP_PFAIL_SPR29                 (1U << 7)
#define NNP_PFAIL_SPR25                 (1U << 8)
#define NNP_PFAIL_BMU_LEAK              (1U << 9)
#define NNP_PFAIL_PON_RUNT_140          (1U << 10)
#define NNP_PFAIL_SDT0_CLOBBER          (1U << 11)
#define NNP_PFAIL_RUNTIME_IRAM_WRITE    (1U << 12)
#define NNP_PFAIL_FRAME_SHA256          (1U << 13)

enum nnp_probe_verdict {
	NNP_PVERDICT_FWD_PORT   = 0,
	NNP_PVERDICT_PUNT_CPU   = 1,
	NNP_PVERDICT_DROP_CLEAN = 2,
	NNP_PVERDICT_INVARIANT  = 3,
};

struct nnp_probe_case {
	char     id[NNP_PROBE_ID_MAX_LEN];
	char     title[NNP_PROBE_TITLE_MAX_LEN];
	uint32_t present_mask;
	uint8_t  verdict;
	uint8_t  hw_out_port;
	uint16_t qid9;
	uint16_t pon_gem_id16;
	uint16_t tx_pkt_len;
	uint32_t spr28;
	uint32_t spr29;
	uint32_t spr25;
	int32_t  bmu_free_delta;
	uint32_t pon_runt_tx_140;
	uint8_t  sdt0_word1_3_preserved;
	uint32_t iram_writes_runtime;
	uint8_t  frame_sha256[32];
};

struct nnp_probe_suite {
	uint16_t chip_id;
	uint16_t probe_count;
	struct nnp_probe_case cases[NNP_MAX_PROBES];
};

struct nnp_probe_item_report {
	char     id[NNP_PROBE_ID_MAX_LEN];
	bool     passed;
	uint32_t fail_mask;
	uint8_t  exp_verdict;
	uint8_t  obs_verdict;
	uint16_t exp_tx_len;
	uint16_t obs_tx_len;
	uint16_t exp_gem_id;
	uint16_t obs_gem_id;
	uint32_t exp_spr28;
	uint32_t obs_spr28;
};

struct nnp_probe_eval_report {
	uint16_t total_probes;
	uint16_t passed_probes;
	uint16_t failed_probes;
	bool     all_passed;
	struct nnp_probe_item_report items[NNP_MAX_PROBES];
};

const char *nnp_probe_verdict_name(uint8_t verdict);

void nnp_hex_encode32(const uint8_t digest[32], char out_hex65[65]);
int nnp_hex_decode32(const char *hex, size_t hex_len,
			uint8_t out_digest[32]);

/*
 * Parse a `nnp-probe-v2-golden.json` / `observed.json` payload into `out_suite`
 * (`out_suite` should be heap/BSS allocated so caller stack stays `< 512B`).
 */
int nnp_probe_parse_suite_json(const char *json_buf, size_t json_len,
				  struct nnp_probe_suite *out_suite);

/*
 * Audit `nnp-probe-v2.bin` (Part A/B/C), enforce `IS_PROBE_FW == 1` +
 * `CRITICAL 0x0303`, verify `SHA-256(golden_json) == golden_json_sha256`,
 * and parse `golden_json` into `out_golden` (`probe_count` locked to `0x0303`).
 */
int nnp_probe_audit_firmware_and_golden(
	const uint8_t *fw_buf, size_t fw_len,
	const char *golden_json, size_t golden_len,
	uint16_t expected_chip_id,
	struct nnp_driver *work_drv,
	struct nnp_probe_suite *out_golden);

/*
 * Compare `observed` probe telemetry against `golden` expectations item-by-item
 * (`PROBE-01..08` + BMU conservation + `pon_runt_tx_140 == 0` + `SDT0 word1..3`
 * preservation + `iram_writes_runtime == 0`). Returns `0` iff `all_passed`.
 */
int nnp_probe_compare_suite(const struct nnp_probe_suite *golden,
			       const struct nnp_probe_suite *observed,
			       struct nnp_probe_eval_report *out_report);

/*
 * Format canonical 8-probe (`PROBE-01..08`, `SILICON-GATES.md` §2) golden JSON
 * and synthesize a matching `ZX279133` (`0x9133`) or `ZX279132` (`0x9132`)
 * `nnp-probe-v2.bin` image cryptographically locked via `CRITICAL 0x0303`.
 */
int nnp_probe_format_canonical_golden_json(uint16_t chip_id,
					      char *out_buf, size_t cap,
					      size_t *out_len);

uint8_t *nnp_probe_build_synthetic_fw(uint16_t chip_id,
					 const char *golden_json,
					 size_t golden_len,
					 uint16_t probe_count,
					 size_t *out_fw_len);

#endif /* NNP_PROBE_H */
