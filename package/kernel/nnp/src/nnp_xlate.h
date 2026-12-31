/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * nnp_xlate.h — ZWRT NNP NAT46 (464XLAT CLAT / RFC 6052 SIIT / MAP-T) &
 * NAT64 (RFC 6146 /96 Prefix64) Pure-C11 Table Codec, Leaf-First / Root-First
 * Atomic Pair Transaction Manager, and Dual-AF SMMU0 Aging Keepalive Engine.
 *
 * Strictly bit-exact with `ppu-ir::v2::xlate_fuser` (`ABI 2.4` `0x00020400`),
 * zero `libm`, zero floating-point, `< 512B` AArch64 stack frame per function.
 */
#ifndef NNP_XLATE_H
#define NNP_XLATE_H

#include "nnp_drv_core.h"

#define NNP_XLATE_MAX_PAIRS          512U /* Matches ZX279133 SDT 10 cap (512) & ZX279132 (256) */
#define NNP_XLATE_PAIR_BITMAP_WORDS  (NNP_XLATE_MAX_PAIRS / 32U)

#define NNP_XLATE_AGE_HIT_46         (1U << 0)
#define NNP_XLATE_AGE_HIT_64         (1U << 1)

/* Hardware / simulation callback reading & clearing a single 18-bit SMMU0 Bank-0 age bit */
typedef int (*nnp_xlate_age_read_clear_fn)(void *age_ctx, uint32_t age_idx,
					      bool *out_used);

/* Input spec for `SDT 10` (`4->6` `nnp_sdt10_xlate46_flow`, `1 + 16 + 32 = 49B <= 64B`) */
struct nnp_xlate46_spec {
	uint32_t src_ip;          /* Host-order IPv4 source address */
	uint32_t dst_ip;          /* Host-order IPv4 destination address */
	uint16_t sport;           /* Host-order L4 source port */
	uint16_t dport;           /* Host-order L4 destination port */
	uint8_t  proto;           /* 6 (TCP) or 17 (UDP) */
	uint8_t  dst_port6;       /* Egress hardware port (1..6 or 7..63 WOE) */
	uint8_t  tm_qid3;         /* 0..7 */
	uint8_t  wiretap_mirror;  /* 0 or 1 */
	uint16_t ingress_vid12;   /* 0 on PPPoE ingress per FG-142 */
	uint16_t nh_idx9;         /* 1..511 mandatory (`SDT 4` NextHop) */
	bool     is_stateful_nat64;
	uint16_t xlat_port;       /* Translated `sport` when `is_stateful_nat64` (0 keeps `sport`) */
	uint32_t local_v6[4];     /* Host-order 128-bit local IPv6 or `/96` CLAT prefix */
	uint32_t prefix96[3];     /* Host-order `/96` NAT64/SIIT prefix (`[w0, w1, w2]`) */
};

/* Input spec for `SDT 9` (`6->4` `nnp_sdt9_xlate64_val` overlay, `1 + 28 + 32 = 61B <= 64B`) */
struct nnp_xlate64_spec {
	uint32_t orig_sip6[4];    /* Host-order 128-bit IPv6 source address */
	uint32_t orig_dip6[4];    /* Host-order 128-bit IPv6 destination address */
	uint16_t sport;           /* Host-order L4 source port */
	uint16_t dport;           /* Host-order L4 destination port */
	uint8_t  next_hdr;        /* 6 (TCP) or 17 (UDP) */
	uint8_t  dst_port6;       /* Egress hardware port (1..6 or 7..63 WOE) */
	uint8_t  tm_qid3;         /* 0..7 */
	uint8_t  wiretap_mirror;  /* 0 or 1 */
	uint16_t ingress_vid12;   /* 0 on PPPoE ingress per FG-142 */
	uint16_t nh_idx9;         /* 1..511 mandatory (`SDT 4` NextHop) */
	bool     clear_df_le1280; /* Decision D2: RFC 7915 s5.1 `<= 1280B` clear-DF + dynamic IP_ID */
	bool     is_stateful_nat64;
	uint32_t new_v4_sip;      /* Host-order translated IPv4 source address */
	uint32_t new_v4_dip;      /* Host-order translated IPv4 destination address */
	uint16_t xlat_port;       /* Translated `dport` when `is_stateful_nat64` (0 keeps `dport`) */
	uint16_t ip_id_seed16;    /* Non-zero seed mixed with `orig_l4_csum16` when `clear_df_le1280` */
	uint16_t pair_slot14;     /* `0..16383` cross-link index (`w7[31:18]`, `w7[17:0] == 0`) */
};

/* Bidirectional cross-AF pair request (`4->6` + `6->4` + dual `SDT 4` NextHops) */
struct nnp_xlate_pair_spec {
	uint8_t  proto;           /* 6 (TCP) or 17 (UDP) */
	uint8_t  v4_in_port6;
	uint8_t  v6_in_port6;
	uint8_t  tm_qid3;
	uint16_t v4_ingress_vid12;
	uint16_t v6_ingress_vid12;
	bool     is_stateful_nat64;
	bool     clear_df_le1280;
	bool     wiretap_mirror;
	uint16_t ip_id_seed16;

	/* `4->6` leg */
	uint32_t v4_sip;
	uint32_t v4_dip;
	uint16_t v4_sport;
	uint16_t v4_dport;
	uint16_t v4_xlat_port;
	uint32_t local_v6[4];
	uint32_t prefix96[3];

	/* `6->4` leg (`orig_sip6`/`orig_dip6` auto-derived if all-zero, or explicit) */
	uint32_t v6_sip[4];
	uint32_t v6_dip[4];
	uint16_t v6_sport;
	uint16_t v6_dport;
	uint16_t v6_xlat_port;
	uint32_t new_v4_sip;
	uint32_t new_v4_dip;

	struct nnp_nh_spec nh_v6_egress;
	struct nnp_nh_spec nh_v4_egress;
};

struct nnp_xlate_pair_entry {
	uint8_t  occupied;
	uint8_t  has_46;
	uint8_t  has_64;
	uint8_t  p96_mode2;
	uint8_t  is_stateful_nat64;
	uint8_t  proto;
	uint8_t  v4_in_port6;
	uint8_t  v6_in_port6;
	uint16_t pair_id;         /* 1..512 (`slot + 1`) */
	uint16_t nh_v6_idx9;      /* `SDT 4` index for `4->6` egress */
	uint16_t nh_v4_idx9;      /* `SDT 4` index for `6->4` egress */
	uint8_t  in_ddr_46;       /* 1 if `SDT 10` leg lives in SE DDR Hash pool */
	uint8_t  in_ddr_64;       /* 1 if `SDT 9` leg lives in SE DDR Hash pool */
	uint32_t age_idx_46;      /* ZCAM `0..5119` or DDR `5120..age_depth-1` */
	uint32_t age_idx_64;      /* ZCAM `0..5119` or DDR `5120..age_depth-1` */
	uint16_t k_fixed16;
	uint16_t l4_delta_46;
	uint16_t l4_delta_64;
	uint16_t v4_sport;
	uint16_t v4_dport;
	uint16_t v6_sport;
	uint16_t v6_dport;
	uint32_t v4_sip;
	uint32_t v4_dip;
	uint32_t new_v4_sip;
	uint32_t new_v4_dip;
	uint32_t local_v6[4];
	uint32_t prefix96[3];
	uint32_t idle_ticks;
	uint32_t keepalive_hits;
	uint8_t  last_age_mask;
	uint8_t  pad0[3];
	uint8_t  key_rw16[16];
	uint8_t  key_rw28[28];
	uint8_t  val46_le[32];
	uint8_t  val64_le[32];
};

/* Heap-resident scratch inside `nnp_xlate_mgr` to guarantee `< 160B` stack frames */
struct nnp_xlate_op_scratch {
	struct nnp_xlate46_spec s46;
	struct nnp_xlate64_spec s64;
	struct nnp_nh_spec nh6;
	struct nnp_nh_spec nh4;
	struct nnp_sdt10_xlate46_flow_val val46;
	struct nnp_sdt9_xlate64_val val64;
	uint8_t key_rw16[16];
	uint8_t key_rw28[28];
	uint8_t saved_val46[32];
	struct nnp_zcam_coord coord46;
	struct nnp_zcam_coord coord64;
	uint32_t age46;
	uint32_t age64;
	uint8_t in_ddr46;
	uint8_t in_ddr64;
	uint16_t nh_v6;
	uint16_t nh_v4;
	uint16_t k_fixed;
	uint16_t d46;
	uint16_t d64;
	uint8_t p96_mode;
	int existing;
};

#define NNP_XLATE_DDR_COOKIE_46(slot) \
	(0x584c415445000000ULL | (uint64_t)((uint32_t)(slot) & 0xffffU))
#define NNP_XLATE_DDR_COOKIE_64(slot) \
	(0x584c415446000000ULL | (uint64_t)((uint32_t)(slot) & 0xffffU))

struct nnp_xlate_ddr_ops {
	int (*upsert)(void *ctx, uint64_t ext_cookie, uint8_t sdt_no,
		      const uint8_t *key_rw, uint8_t key_bytes,
		      const uint8_t *resp_le, uint8_t row_bytes,
		      uint32_t *out_age_idx, bool *out_in_ddr);
	int (*del)(void *ctx, uint64_t ext_cookie);
	void *ctx;
};

struct nnp_xlate_mgr {
	struct nnp_xlate_ddr_ops ddr_ops;
	uint32_t timeout_ticks;
	uint32_t active_pairs;
	uint32_t active_46_legs;
	uint32_t active_64_legs;
	uint32_t total_pair_installs;
	uint32_t total_pair_deletes;
	uint32_t rollback_on_sdt9_fail;
	uint32_t age_sweeps;
	uint32_t age_keepalives;
	uint32_t aged_evictions;
	uint32_t rejected_eopnotsupp;
	uint32_t rejected_einval;
	uint32_t keepalive_bitmap[NNP_XLATE_PAIR_BITMAP_WORDS];
	struct nnp_xlate_op_scratch op_scratch;
	struct nnp_xlate_pair_entry pairs[NNP_XLATE_MAX_PAIRS];
};

/* Pure math & Decision D3 / FG-NAT46-02 / FG-LS-19 codecs */
uint16_t nnp_xlate_compute_k_fixed16(uint8_t next_hdr,
					uint32_t new_v4_sip,
					uint32_t new_v4_dip);

int nnp_xlate_classify_p96_mode(bool is_stateful_nat64,
				   uint32_t v4_sip,
				   const uint32_t local_v6[4],
				   const uint32_t prefix96[3],
				   uint8_t *out_p96_mode2);

int nnp_xlate_validate_nh_spec(const struct nnp_nh_spec *nh);

int nnp_compile_sdt10_xlate46(const struct nnp_xlate46_spec *spec,
				 uint8_t active_gen4,
				 uint8_t out_key_rw16[16],
				 struct nnp_sdt10_xlate46_flow_val *out_val_le,
				 uint8_t *out_p96_mode2,
				 uint16_t *out_l4_delta16);

int nnp_compile_sdt9_xlate64(const struct nnp_xlate64_spec *spec,
				uint8_t active_gen4, uint16_t epoch16,
				uint8_t out_key_rw28[28],
				struct nnp_sdt9_xlate64_val *out_val_le,
				uint16_t *out_k_fixed16,
				uint16_t *out_l4_delta16);

/* Silicon SE_PARSER `BIT(11)` 18-bit age strip + left-shift exact inverse verifier (`FG-LS-19`) */
int nnp_xlate_sim_unpack_aged_resp(const uint8_t packed_le[32],
				      uint8_t row_bytes,
				      uint32_t *out_age_idx18,
				      uint8_t out_restored_le[32]);

/* Pair lifecycle, Leaf-First/Root-First Cuckoo atomic transactions & Dual-AF aging */
void nnp_xlate_mgr_init(struct nnp_xlate_mgr *mgr,
			   uint32_t timeout_ticks);

int nnp_xlate_upsert_pair(struct nnp_driver *drv,
			     struct nnp_xlate_mgr *mgr,
			     const struct nnp_xlate_pair_spec *spec,
			     uint16_t *out_pair_id,
			     uint8_t *out_p96_mode2);

int nnp_xlate_upsert_46_only(struct nnp_driver *drv,
				struct nnp_xlate_mgr *mgr,
				uint8_t v4_in_port6,
				const struct nnp_xlate46_spec *s46,
				const struct nnp_nh_spec *nh_v6_egress,
				uint16_t *out_pair_id,
				uint8_t *out_p96_mode2);

int nnp_xlate_upsert_64_only(struct nnp_driver *drv,
				struct nnp_xlate_mgr *mgr,
				uint8_t v6_in_port6,
				const struct nnp_xlate64_spec *s64,
				const struct nnp_nh_spec *nh_v4_egress,
				uint16_t *out_pair_id);

int nnp_xlate_delete_pair(struct nnp_driver *drv,
			     struct nnp_xlate_mgr *mgr,
			     uint16_t pair_id);

int nnp_xlate_flush_all(struct nnp_driver *drv,
			   struct nnp_xlate_mgr *mgr);

int nnp_xlate_age_sweep(struct nnp_driver *drv,
			   struct nnp_xlate_mgr *mgr,
			   nnp_xlate_age_read_clear_fn age_read_clear,
			   void *age_ctx,
			   uint32_t *out_keepalives,
			   uint32_t *out_evictions);

void nnp_xlate_drain_keepalive_bitmap(
	struct nnp_xlate_mgr *mgr,
	uint32_t out_bitmap[NNP_XLATE_PAIR_BITMAP_WORDS]);

#endif /* NNP_XLATE_H */
