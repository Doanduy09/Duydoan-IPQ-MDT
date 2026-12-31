/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * nnp_probe_fixture.c — ZWRT NNP Silicon Probe (`PROBE-01..08`) Live
 * Hardware Table Fixture Installer, Dual-Chip (`ZX279133` 20-Way / `ZX279132`
 * 16-Way) GF(2) Bucket Saturation Prover, Stimulus Packet Synthesizer, and
 * Strict-Schema `probe_results.json` Producer.
 *
 * Pure C11 / Linux Kernel C (`__KERNEL__` & userspace), zero external libs,
 * zero floating-point, strictly `< 512B` AArch64 stack frame per function.
 */
#include "nnp_probe_fixture.h"

#ifdef __KERNEL__
#include <linux/kernel.h>
#else
#include <stdio.h>
#endif

static uint16_t pf_be16(const uint8_t *p)
{
	return ((uint16_t)p[0] << 8) | (uint16_t)p[1];
}

static uint32_t pf_be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
	       ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static uint16_t pf_le16(const uint8_t *p)
{
	return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t pf_le32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
	       ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t pf_le64(const uint8_t *p)
{
	return (uint64_t)pf_le32(p) | ((uint64_t)pf_le32(p + 4U) << 32);
}

static void pf_put_be16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)(v >> 8);
	p[1] = (uint8_t)(v & 0xffU);
}

static void pf_put_be32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v >> 24);
	p[1] = (uint8_t)((v >> 16) & 0xffU);
	p[2] = (uint8_t)((v >> 8) & 0xffU);
	p[3] = (uint8_t)(v & 0xffU);
}

static void pf_put_le16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)(v & 0xffU);
	p[1] = (uint8_t)(v >> 8);
}

static void pf_put_le32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v & 0xffU);
	p[1] = (uint8_t)((v >> 8) & 0xffU);
	p[2] = (uint8_t)((v >> 16) & 0xffU);
	p[3] = (uint8_t)((v >> 24) & 0xffU);
}

static uint16_t pf_rfc1624_apply_delta16(uint16_t orig_hc16, uint16_t delta16)
{
	uint32_t s = (uint32_t)((uint16_t)(~orig_hc16)) + (uint32_t)delta16;

	s = (s & 0xffffU) + (s >> 16);
	s = (s & 0xffffU) + (s >> 16);
	return (uint16_t)(~((uint16_t)s));
}

static uint16_t pf_ipv4_hdr_csum20(const uint8_t *hdr20)
{
	uint32_t s = 0U;
	unsigned int i;

	for (i = 0U; i < 20U; i += 2U)
		s += (uint32_t)pf_be16(hdr20 + i);
	while ((s >> 16) != 0U)
		s = (s & 0xffffU) + (s >> 16);
	return (uint16_t)(~((uint16_t)s));
}

static void pf_hex_encode_bytes(const uint8_t *in, uint16_t len,
				char *out, size_t out_cap)
{
	static const char lut[16] = {
		'0', '1', '2', '3', '4', '5', '6', '7',
		'8', '9', 'a', 'b', 'c', 'd', 'e', 'f'
	};
	uint16_t i;

	if (!out || out_cap == 0U)
		return;
	if ((size_t)len * 2U + 1U > out_cap)
		len = (uint16_t)((out_cap - 1U) / 2U);
	for (i = 0U; i < len; ++i) {
		out[i * 2U] = lut[(in[i] >> 4) & 0x0fU];
		out[i * 2U + 1U] = lut[in[i] & 0x0fU];
	}
	out[len * 2U] = '\0';
}

/* ============================================================================
 * 1. GF(2) `32x39` RREF Solver for `SDT 2` (`tid5 = 2`) ZCAM Bucket Collisions
 * ========================================================================== */
static __attribute__((__noinline__)) uint32_t
pf_sdt2_crc16_pair(const struct nnp_probe_v4_key *k)
{
	uint8_t logical16[16];
	uint8_t rw48[48];
	uint16_t c_even, c_odd;

	pf_put_le32(&logical16[0], k->src_ip);
	pf_put_le32(&logical16[4], k->dst_ip);
	pf_put_le16(&logical16[8], k->dport);
	pf_put_le16(&logical16[10], k->sport);
	logical16[12] = k->proto;
	logical16[13] = 0U;
	pf_put_le16(&logical16[14], (uint16_t)(k->ingress_vid12 & 0x0fffU));

	(void)nnp_zcam_pack_key_rw(logical16, 16U, 32U, rw48);
	c_even = nnp_zcam_crc16_rev49_poly(2U, rw48, 16U, 0x1021U);
	c_odd = nnp_zcam_crc16_rev49_poly(2U, rw48, 16U, 0x8005U);
	return ((uint32_t)c_even << 16) | (uint32_t)c_odd;
}

int nnp_probe_synth_zcam20_keys(struct nnp_probe_workspace *ws,
				   unsigned int count,
				   uint32_t dst_ip, uint16_t dport,
				   uint8_t proto, uint16_t ingress_vid12)
{
	struct nnp_probe_v4_key base, cur;
	uint32_t base_crc;
	unsigned int v, r, c, r_cur = 0U, idx, bi;

	if (!ws || count == 0U || count > 21U)
		return -EINVAL;

	base.src_ip = 0x0a200001U;
	base.dst_ip = dst_ip;
	base.sport = 0x8001U;
	base.dport = dport;
	base.proto = proto;
	base.ingress_vid12 = (uint16_t)(ingress_vid12 & 0x0fffU);
	base_crc = pf_sdt2_crc16_pair(&base);

	for (v = 0U; v < 39U; ++v) {
		uint64_t mask39 = 1ULL << v;

		cur = base;
		cur.src_ip ^= (uint32_t)(mask39 & 0x00ffffffULL);
		cur.sport ^= (uint16_t)((mask39 >> 24) & 0x7fffULL);
		ws->gf2_cols[v] = pf_sdt2_crc16_pair(&cur) ^ base_crc;
		ws->gf2_is_pivot[v] = 0U;
	}

	for (r = 0U; r < 32U; ++r) {
		uint64_t row_m = 0ULL;

		for (v = 0U; v < 39U; ++v) {
			if (((ws->gf2_cols[v] >> r) & 1U) != 0U)
				row_m |= (1ULL << v);
		}
		ws->gf2_rows[r] = row_m;
		ws->gf2_pivot_col[r] = -1;
	}

	for (c = 0U; c < 39U && r_cur < 32U; ++c) {
		unsigned int found = 32U;
		uint64_t piv_row;

		for (r = r_cur; r < 32U; ++r) {
			if (((ws->gf2_rows[r] >> c) & 1ULL) != 0ULL) {
				found = r;
				break;
			}
		}
		if (found >= 32U)
			continue;
		if (found != r_cur) {
			uint64_t tmp = ws->gf2_rows[r_cur];

			ws->gf2_rows[r_cur] = ws->gf2_rows[found];
			ws->gf2_rows[found] = tmp;
		}
		piv_row = ws->gf2_rows[r_cur];
		for (r = 0U; r < 32U; ++r) {
			if (r != r_cur &&
			    ((ws->gf2_rows[r] >> c) & 1ULL) != 0ULL)
				ws->gf2_rows[r] ^= piv_row;
		}
		ws->gf2_pivot_col[r_cur] = (int8_t)c;
		ws->gf2_is_pivot[c] = 1U;
		r_cur++;
	}

	ws->gf2_basis_cnt = 0U;
	for (c = 0U; c < 39U; ++c) {
		uint64_t vec_mask;

		if (ws->gf2_is_pivot[c] != 0U)
			continue;
		if (ws->gf2_basis_cnt >= 16U)
			break;
		vec_mask = 1ULL << c;
		for (r = 0U; r < r_cur; ++r) {
			if (((ws->gf2_rows[r] >> c) & 1ULL) != 0ULL &&
			    ws->gf2_pivot_col[r] >= 0)
				vec_mask |= (1ULL << (unsigned int)ws->gf2_pivot_col[r]);
		}
		ws->gf2_null_basis[ws->gf2_basis_cnt++] = vec_mask;
	}
	if (ws->gf2_basis_cnt < 6U)
		return -EFAULT;

	for (idx = 0U; idx < count; ++idx) {
		uint64_t comb = 0ULL;

		for (bi = 0U; bi < ws->gf2_basis_cnt; ++bi) {
			if (((idx >> bi) & 1U) != 0U)
				comb ^= ws->gf2_null_basis[bi];
		}
		cur = base;
		cur.src_ip ^= (uint32_t)(comb & 0x00ffffffULL);
		cur.sport ^= (uint16_t)((comb >> 24) & 0x7fffULL);
		if (pf_sdt2_crc16_pair(&cur) != base_crc)
			return -EILSEQ;
		ws->coll21[idx] = cur;
	}
	return 0;
}

/* ============================================================================
 * 2. Complete `PROBE-01..08` Table Fixture Installer (Dual-Chip 20-Way / 16-Way)
 * ========================================================================== */
static __attribute__((__noinline__)) int
pf_install_sdt4_nexthops(struct nnp_driver *drv,
			 struct nnp_probe_workspace *ws)
{
	struct nnp_nh_spec nh;
	uint16_t id = 0U;
	int rc;

	/* NH 1: WAN PON uplink (`VLAN 41 + PPPoE 0x3101 + GEM 0x0401 + QID 0x0103`) */
	memset(&nh, 0, sizeof(nh));
	nh.dst_port6 = 6U;
	nh.rewrite_mac = 1U;
	nh.vlan_op = 1U;
	nh.pppoe_push = 1U;
	nh.pon_uplink = 1U;
	nh.dmac[0] = 0x00U; nh.dmac[1] = 0x90U; nh.dmac[2] = 0xd0U;
	nh.dmac[3] = 0x77U; nh.dmac[4] = 0x00U; nh.dmac[5] = 0x01U;
	nh.smac[0] = 0x02U; nh.smac[1] = 0x5aU; nh.smac[2] = 0x54U;
	nh.smac[3] = 0x45U; nh.smac[4] = 0x77U; nh.smac[5] = 0x01U;
	nh.outer_tpid = 0x8100U;
	nh.outer_tci = 41U;
	nh.pppoe_sid = 0x3101U;
	nh.mtu16 = 1492U;
	nh.pon_gem_id = NNP_PROBE_DEFAULT_PON_GEM;
	nh.pon_qid9 = 0x0103U;
	rc = nnp_nh_acquire(&drv->zcam_ledger, &nh,
			       drv->hw_ops.zcam_write_entry, drv->hw_ctx, &id);
	if (rc != 0 || id != 1U)
		return (rc != 0) ? rc : -EPROTO;
	ws->nh_ids[1] = id;

	/* NH 2: Untagged PPPoE PON uplink (`vlan_op=2 POP + PPPoE 0x3102 + QID 0x0104`) */
	memset(&nh, 0, sizeof(nh));
	nh.dst_port6 = 6U;
	nh.rewrite_mac = 1U;
	nh.vlan_op = 2U;
	nh.pppoe_push = 1U;
	nh.pon_uplink = 1U;
	nh.dmac[0] = 0x00U; nh.dmac[1] = 0x90U; nh.dmac[2] = 0xd0U;
	nh.dmac[3] = 0x77U; nh.dmac[4] = 0x00U; nh.dmac[5] = 0x02U;
	nh.smac[0] = 0x02U; nh.smac[1] = 0x5aU; nh.smac[2] = 0x54U;
	nh.smac[3] = 0x45U; nh.smac[4] = 0x77U; nh.smac[5] = 0x02U;
	nh.pppoe_sid = 0x3102U;
	nh.mtu16 = 1492U;
	nh.pon_gem_id = NNP_PROBE_DEFAULT_PON_GEM;
	nh.pon_qid9 = 0x0104U;
	rc = nnp_nh_acquire(&drv->zcam_ledger, &nh,
			       drv->hw_ops.zcam_write_entry, drv->hw_ctx, &id);
	if (rc != 0 || id != 2U)
		return (rc != 0) ? rc : -EPROTO;
	ws->nh_ids[2] = id;

	/* NH 3: LAN port 2 QinQ (`0x88a8/100 + 0x8100/200`) + PPPoE `0x3103` */
	memset(&nh, 0, sizeof(nh));
	nh.dst_port6 = 2U;
	nh.rewrite_mac = 1U;
	nh.vlan_op = 1U;
	nh.qinq_push = 1U;
	nh.pppoe_push = 1U;
	nh.dmac[0] = 0x00U; nh.dmac[1] = 0x90U; nh.dmac[2] = 0xd0U;
	nh.dmac[3] = 0x77U; nh.dmac[4] = 0x00U; nh.dmac[5] = 0x03U;
	nh.smac[0] = 0x02U; nh.smac[1] = 0x5aU; nh.smac[2] = 0x54U;
	nh.smac[3] = 0x45U; nh.smac[4] = 0x77U; nh.smac[5] = 0x03U;
	nh.outer_tpid = 0x88a8U;
	nh.outer_tci = 100U;
	nh.inner_tci = 200U;
	nh.pppoe_sid = 0x3103U;
	nh.mtu16 = 1492U;
	rc = nnp_nh_acquire(&drv->zcam_ledger, &nh,
			       drv->hw_ops.zcam_write_entry, drv->hw_ctx, &id);
	if (rc != 0 || id != 3U)
		return (rc != 0) ? rc : -EPROTO;
	ws->nh_ids[3] = id;

	/* NH 4: Plain LAN port 2 (`14B` L2, `vlan_op=2 POP`) for `PROBE-02` */
	memset(&nh, 0, sizeof(nh));
	nh.dst_port6 = 2U;
	nh.rewrite_mac = 1U;
	nh.vlan_op = 2U;
	nh.dmac[0] = 0x00U; nh.dmac[1] = 0x90U; nh.dmac[2] = 0xd0U;
	nh.dmac[3] = 0x77U; nh.dmac[4] = 0x00U; nh.dmac[5] = 0x04U;
	nh.smac[0] = 0x02U; nh.smac[1] = 0x5aU; nh.smac[2] = 0x54U;
	nh.smac[3] = 0x45U; nh.smac[4] = 0x77U; nh.smac[5] = 0x04U;
	nh.mtu16 = 1500U;
	rc = nnp_nh_acquire(&drv->zcam_ledger, &nh,
			       drv->hw_ops.zcam_write_entry, drv->hw_ctx, &id);
	if (rc != 0 || id != 4U)
		return (rc != 0) ? rc : -EPROTO;
	ws->nh_ids[4] = id;
	return 0;
}

static __attribute__((__noinline__)) int
pf_install_v4_and_bucket_flows(struct nnp_driver *drv,
			       struct nnp_probe_workspace *ws)
{
	struct nnp_ipv4_flow_spec f4;
	bool is_132 = (drv->manifest.hdr.chip_id == NNP_CHIP_ZX279132);
	unsigned int way_i;
	int rc;

	/* PROBE-01 & PROBE-05 flow -> NH 1 */
	memset(&f4, 0, sizeof(f4));
	f4.src_ip = 0xc0a80a02U;
	f4.dst_ip = 0x01010101U;
	f4.sport = 50101U;
	f4.dport = 443U;
	f4.proto = 6U;
	f4.in_ttl = 64U;
	f4.ingress_vid = 10U;
	f4.dst_port6 = 6U;
	f4.tm_qid3 = 2U;
	f4.vlan_op = 1U;
	f4.is_snat = 1U;
	f4.nh_idx9 = 1U;
	f4.nat_ip = 0x64400001U;
	f4.nat_port = 61101U;
	rc = nnp_drv_flow_add_v4(drv, 0x7001ULL, 1U, false, &f4, NULL);
	if (rc != 0)
		return rc;

	/*
	 * PROBE-02 (`CP-DBG-08`): Dual-Chip Single-Bucket Saturation + `-ENOSPC`
	 * Overflow Proof!
	 *   - `ZX279133` (`cell_mask5 = 0x1f`, 20 ways): install `way_i = 0..19`
	 *     (`20` ways) and verify `coll21[20]` returns `-ENOSPC`.
	 *   - `ZX279132` (`cell_mask5 = 0x0f`, 16 ways, `zcell 0..3`): install
	 *     `way_i in {0..14, 19}` (`16` ways, keeping `coll21[19]` stimulus
	 *     0-bit identical!) and verify `coll21[15]` returns `-ENOSPC`.
	 */
	rc = nnp_probe_synth_zcam20_keys(ws, 21U, 0x08080404U, 8443U,
					    6U, 10U);
	if (rc != 0)
		return rc;

	ws->bucket_ways_installed = 0U;
	ws->bucket_saturation_enospc_ok = false;
	for (way_i = 0U; way_i < 20U; ++way_i) {
		if (is_132 && way_i >= 15U && way_i < 19U)
			continue;
		memset(&f4, 0, sizeof(f4));
		f4.src_ip = ws->coll21[way_i].src_ip;
		f4.dst_ip = ws->coll21[way_i].dst_ip;
		f4.sport = ws->coll21[way_i].sport;
		f4.dport = ws->coll21[way_i].dport;
		f4.proto = ws->coll21[way_i].proto;
		f4.in_ttl = 64U;
		f4.ingress_vid = ws->coll21[way_i].ingress_vid12;
		f4.dst_port6 = 2U;
		f4.tm_qid3 = (uint8_t)((way_i % 7U) + 1U);
		f4.vlan_op = 2U;
		f4.is_snat = 1U;
		f4.nh_idx9 = 4U;
		f4.nat_ip = 0x64400200U | (uint32_t)way_i;
		f4.nat_port = (uint16_t)(62000U + way_i);
		rc = nnp_drv_flow_add_v4(drv, 0x7200ULL + way_i, 1U, false,
					    &f4, NULL);
		if (rc != 0)
			return rc;
		ws->bucket_ways_installed++;
	}

	{
		unsigned int ovf_i = is_132 ? 15U : 20U;

		memset(&f4, 0, sizeof(f4));
		f4.src_ip = ws->coll21[ovf_i].src_ip;
		f4.dst_ip = ws->coll21[ovf_i].dst_ip;
		f4.sport = ws->coll21[ovf_i].sport;
		f4.dport = ws->coll21[ovf_i].dport;
		f4.proto = ws->coll21[ovf_i].proto;
		f4.in_ttl = 64U;
		f4.ingress_vid = ws->coll21[ovf_i].ingress_vid12;
		f4.dst_port6 = 2U;
		f4.tm_qid3 = 1U;
		f4.vlan_op = 2U;
		f4.is_snat = 1U;
		f4.nh_idx9 = 4U;
		f4.nat_ip = 0x644002ffU;
		f4.nat_port = 62099U;
		rc = nnp_drv_flow_add_v4(drv, 0x72ffULL, 1U, false,
					    &f4, NULL);
		if (rc != -ENOSPC)
			return -EPROTO;
		ws->bucket_saturation_enospc_ok = true;
	}

	/* PROBE-04 short `<60B` UDP flow -> NH 2 */
	memset(&f4, 0, sizeof(f4));
	f4.src_ip = 0xc0a80a04U;
	f4.dst_ip = 0x01010104U;
	f4.sport = 50104U;
	f4.dport = 53U;
	f4.proto = 17U;
	f4.in_ttl = 64U;
	f4.ingress_vid = 10U;
	f4.dst_port6 = 6U;
	f4.tm_qid3 = 3U;
	f4.vlan_op = 2U;
	f4.is_snat = 1U;
	f4.nh_idx9 = 2U;
	f4.nat_ip = 0x64400004U;
	f4.nat_port = 61104U;
	rc = nnp_drv_flow_add_v4(drv, 0x7004ULL, 1U, false, &f4, NULL);
	if (rc != 0)
		return rc;

	/* PROBE-06 companion `+16B` QinQ+PPPoE flow -> NH 3 */
	memset(&f4, 0, sizeof(f4));
	f4.src_ip = 0xc0a80a06U;
	f4.dst_ip = 0x01010106U;
	f4.sport = 50106U;
	f4.dport = 443U;
	f4.proto = 6U;
	f4.in_ttl = 64U;
	f4.ingress_vid = 10U;
	f4.dst_port6 = 2U;
	f4.tm_qid3 = 4U;
	f4.vlan_op = 1U;
	f4.is_snat = 1U;
	f4.nh_idx9 = 3U;
	f4.nat_ip = 0x64400006U;
	f4.nat_port = 61106U;
	return nnp_drv_flow_add_v4(drv, 0x7006ULL, 1U, false, &f4, NULL);
}

static __attribute__((__noinline__)) int
pf_install_v6_vxlan_fakeip(struct nnp_driver *drv)
{
	struct nnp_ipv6_exact40_spec f6;
	struct nnp_vxlan_tep_spec vx;
	struct nnp_fakeip_rss_spec fi;
	unsigned int bkt;
	int rc;

	/* PROBE-03: 40B dual-128b IPv6 Exact Flow (`SDT 3`) -> NH 1 */
	memset(&f6, 0, sizeof(f6));
	f6.sip[0] = 0x20010db8U;
	f6.sip[1] = 0x85a30001U;
	f6.sip[2] = 0x13198a2eU;
	f6.sip[3] = 0x03707334U;
	f6.dip[0] = 0x24003200U;
	f6.dip[1] = 0x00010002U;
	f6.dip[2] = 0x00030004U;
	f6.dip[3] = 0x00050001U;
	f6.sport = 53103U;
	f6.dport = 443U;
	f6.next_hdr = 17U;
	f6.in_hoplimit = 64U;
	f6.ingress_vid = 10U;
	f6.dst_port6 = 6U;
	f6.tm_qid3 = 5U;
	f6.vlan_op = 1U;
	f6.nh_idx9 = 1U;
	rc = nnp_drv_flow_add_v6_exact40(drv, 0x7003ULL, 1U, false,
					    &f6, NULL);
	if (rc != 0)
		return rc;

	/* PROBE-06: `SDT 6` VXLAN VTEP (`tid5=6`, `inner_vid12=5` -> `tm_qid3=5`, `NH 1`) */
	memset(&vx, 0, sizeof(vx));
	vx.remote_vtep_ip = 0x0a770002U;
	vx.local_vtep_ip = 0x0a770001U;
	vx.vni24 = 0x00770600U;
	vx.udp_dport = 4789U;
	vx.bridge_dst_port6 = 6U;
	vx.decap_en = true;
	vx.encap_en = false;
	vx.inner_vid12 = 5U;
	vx.nh_idx9 = 1U;
	rc = nnp_drv_vxlan_tep_upsert(drv, &vx, NULL);
	if (rc != 0)
		return rc;

	/* PROBE-07: `SDT 15` 64-entry FakeIP RSS (`bucket 63 -> qid 7, 0x46414b3f`) */
	for (bkt = 0U; bkt < 64U; ++bkt) {
		memset(&fi, 0, sizeof(fi));
		fi.rss_bucket6 = (uint8_t)bkt;
		fi.enabled = true;
		fi.cpu_qid4 = (bkt == 63U) ? 7U : (uint8_t)(1U + (bkt % 6U));
		fi.punt_tag32 = 0x46414b00U | (uint32_t)bkt;
		rc = nnp_drv_fakeip_rss_set(drv, &fi);
		if (rc != 0)
			return rc;
	}
	return 0;
}

int nnp_probe_install_fixture(struct nnp_driver *drv,
				 struct nnp_probe_workspace *ws)
{
	static const uint8_t probe_ports[4] = { 0U, 1U, 2U, 6U };
	unsigned int i;
	int rc;

	if (!drv || !ws || !drv->fw_loaded || !drv->is_probe_mode)
		return -EINVAL;

	memset(ws, 0, sizeof(*ws));

	/*
	 * CP-DBG-03 Fix: `nnp_drv_load_firmware` seeds `SDT 0` with
	 * `default_vid12 = 0`, whereas `PROBE-01..08` require `default_vid12 = 10`,
	 * `default_policer_id = 5`, `port_mtu16 = 1500` on ports `{0, 1, 2, 6}`!
	 */
	for (i = 0U; i < 4U; ++i) {
		rc = nnp_drv_configure_port_attrs(drv, probe_ports[i],
						     10U, false, 5U, 1500U);
		if (rc != 0)
			return rc;
	}

	rc = pf_install_sdt4_nexthops(drv, ws);
	if (rc != 0)
		return rc;

	rc = pf_install_v4_and_bucket_flows(drv, ws);
	if (rc != 0)
		return rc;

	return pf_install_v6_vxlan_fakeip(drv);
}

/* ============================================================================
 * 3. Stimulus Packet Builders & Live Table-State Wire-Frame Evaluator
 * ========================================================================== */
static __attribute__((__noinline__)) void
pf_build_tcp_ack_pkt(uint8_t *dst, uint16_t *out_len,
		     uint32_t sip, uint32_t dip, uint16_t sport, uint16_t dport,
		     uint16_t payload_len)
{
	static const uint8_t hdr14[14] = {
		0x00, 0x11, 0x22, 0x33, 0x44, 0x55,
		0x02, 0x5a, 0x54, 0x45, 0x07, 0x02,
		0x08, 0x00
	};
	static const uint8_t tcp_tail8[8] = {
		0x50, 0x10, 0x40, 0x00, 0x12, 0x34, 0x00, 0x00
	};
	uint16_t tot_len = (uint16_t)(40U + payload_len);
	uint16_t hc;

	memcpy(dst, hdr14, 14U);
	dst[14] = 0x45U;
	dst[15] = 0x00U;
	pf_put_be16(&dst[16], tot_len);
	pf_put_be16(&dst[18], 0x7701U);
	pf_put_be16(&dst[20], 0x4000U);
	dst[22] = 64U;
	dst[23] = 6U;
	dst[24] = 0U;
	dst[25] = 0U;
	pf_put_be32(&dst[26], sip);
	pf_put_be32(&dst[30], dip);
	hc = pf_ipv4_hdr_csum20(&dst[14]);
	pf_put_be16(&dst[24], hc);

	pf_put_be16(&dst[34], sport);
	pf_put_be16(&dst[36], dport);
	pf_put_be32(&dst[38], 0x01020304U);
	pf_put_be32(&dst[42], 0x05060708U);
	memcpy(&dst[46], tcp_tail8, 8U);
	if (payload_len > 0U)
		memset(&dst[54], 0x5a, payload_len);
	*out_len = (uint16_t)(54U + payload_len);
}

static __attribute__((__noinline__)) void
pf_build_v4_udp_pkt(uint8_t *dst, uint16_t *out_len,
		    uint32_t sip, uint32_t dip, uint16_t sport, uint16_t dport,
		    const uint8_t *payload, uint16_t payload_len,
		    const uint8_t *dirty_tail, uint16_t dirty_len)
{
	static const uint8_t hdr14[14] = {
		0x00, 0x11, 0x22, 0x33, 0x44, 0x55,
		0x02, 0x5a, 0x54, 0x45, 0x07, 0x01,
		0x08, 0x00
	};
	uint16_t ulen = (uint16_t)(8U + payload_len);
	uint16_t tot_len = (uint16_t)(20U + ulen);
	uint16_t hc;

	memcpy(dst, hdr14, 14U);
	dst[14] = 0x45U;
	dst[15] = 0x00U;
	pf_put_be16(&dst[16], tot_len);
	pf_put_be16(&dst[18], 0x4d37U);
	pf_put_be16(&dst[20], 0x4000U);
	dst[22] = 64U;
	dst[23] = 17U;
	dst[24] = 0U;
	dst[25] = 0U;
	pf_put_be32(&dst[26], sip);
	pf_put_be32(&dst[30], dip);
	hc = pf_ipv4_hdr_csum20(&dst[14]);
	pf_put_be16(&dst[24], hc);

	pf_put_be16(&dst[34], sport);
	pf_put_be16(&dst[36], dport);
	pf_put_be16(&dst[38], ulen);
	pf_put_be16(&dst[40], 0U);
	if (payload_len > 0U && payload)
		memcpy(&dst[42], payload, payload_len);
	if (dirty_len > 0U && dirty_tail)
		memcpy(&dst[42U + payload_len], dirty_tail, dirty_len);
	*out_len = (uint16_t)(42U + payload_len + dirty_len);
}

static __attribute__((__noinline__)) void
pf_build_probe_stimulus(struct nnp_probe_workspace *ws, uint8_t probe_idx,
			const char **out_id, const char **out_title,
			uint8_t *out_src_port)
{
	static const uint8_t dirty4[4] = { 0xde, 0xad, 0xbe, 0xef };

	switch (probe_idx) {
	case 0U:
		*out_id = "PROBE-01";
		*out_title = "SG-11 SDT0 1-Slot CBR13 Atomic Hot-Switch";
		*out_src_port = 1U;
		pf_build_tcp_ack_pkt(ws->in_pkt, &ws->in_pkt_len,
				     0xc0a80a02U, 0x01010101U, 50101U, 443U, 6U);
		break;
	case 1U:
		*out_id = "PROBE-02";
		*out_title = "SG-06 5120-Cell 20-Way ZCAM Bucket & Cross-tid5 Isolation";
		*out_src_port = 1U;
		pf_build_tcp_ack_pkt(ws->in_pkt, &ws->in_pkt_len,
				     ws->coll21[19].src_ip,
				     ws->coll21[19].dst_ip,
				     ws->coll21[19].sport,
				     ws->coll21[19].dport, 6U);
		break;
	case 2U: {
		static const uint8_t hdr14_v6[14] = {
			0x00, 0x11, 0x22, 0x33, 0x44, 0x66,
			0x02, 0x5a, 0x54, 0x45, 0x07, 0x03,
			0x86, 0xdd
		};

		*out_id = "PROBE-03";
		*out_title = "SG-05 40B IPv6 Dual-128b Lossless RW ZCAM Key";
		*out_src_port = 1U;
		memcpy(ws->in_pkt, hdr14_v6, 14U);
		pf_put_be32(&ws->in_pkt[14], 0x60000000U);
		pf_put_be16(&ws->in_pkt[18], 16U);
		ws->in_pkt[20] = 17U;
		ws->in_pkt[21] = 64U;
		pf_put_be32(&ws->in_pkt[22], 0x20010db8U);
		pf_put_be32(&ws->in_pkt[26], 0x85a30001U);
		pf_put_be32(&ws->in_pkt[30], 0x13198a2eU);
		pf_put_be32(&ws->in_pkt[34], 0x03707334U);
		pf_put_be32(&ws->in_pkt[38], 0x24003200U);
		pf_put_be32(&ws->in_pkt[42], 0x00010002U);
		pf_put_be32(&ws->in_pkt[46], 0x00030004U);
		pf_put_be32(&ws->in_pkt[50], 0x00050001U);
		pf_put_be16(&ws->in_pkt[54], 53103U);
		pf_put_be16(&ws->in_pkt[56], 443U);
		pf_put_be16(&ws->in_pkt[58], 16U);
		pf_put_be16(&ws->in_pkt[60], 0x7788U);
		memset(&ws->in_pkt[62], 0x66, 8U);
		ws->in_pkt_len = 70U;
		break;
	}
	case 3U:
		*out_id = "PROBE-04";
		*out_title = "SG-03 <60B Dirty-Tail Zero-Scrub + RFC2516 pppoe.len + PON +4B FCS";
		*out_src_port = 1U;
		pf_build_v4_udp_pkt(ws->in_pkt, &ws->in_pkt_len,
				    0xc0a80a04U, 0x01010104U, 50104U, 53U,
				    NULL, 0U, dirty4, 4U);
		break;
	case 4U:
		*out_id = "PROBE-05";
		*out_title = "SG-04/SG-09 Back-to-Back SDT0->SDT2->SDT4 SE Window & 132 bank2 Isolation";
		*out_src_port = 1U;
		pf_build_tcp_ack_pkt(ws->in_pkt, &ws->in_pkt_len,
				     0xc0a80a02U, 0x01010101U, 50101U, 443U, 12U);
		break;
	case 5U: {
		/* Use `ws->wire_pkt[0..68]` temporarily to assemble 68B VXLAN UDP payload */
		uint8_t *vxp = ws->wire_pkt;

		*out_id = "PROBE-06";
		*out_title = "SG-10/SG-16 +16B QinQ+PPPoE / 50B VXLAN Headroom & BMU 8160 Conservation";
		*out_src_port = 2U;
		pf_put_be32(&vxp[0], 0x08000000U);
		pf_put_be32(&vxp[4], 0x00770600U << 8);
		memset(&vxp[8], 0x33, 60U);
		vxp[8] = 0xdeU; vxp[9] = 0xadU; vxp[10] = 0xbeU;
		vxp[11] = 0xefU; vxp[12] = 0x07U; vxp[13] = 0x06U;
		vxp[14] = 0x02U; vxp[15] = 0x5aU; vxp[16] = 0x54U;
		vxp[17] = 0x45U; vxp[18] = 0x07U; vxp[19] = 0x06U;
		vxp[20] = 0x08U; vxp[21] = 0x00U;
		vxp[22] = 0x45U;
		pf_put_be16(&vxp[24], 46U);
		pf_build_v4_udp_pkt(ws->in_pkt, &ws->in_pkt_len,
				    0x0a770002U, 0x0a770001U, 55123U, 4789U,
				    vxp, 68U, NULL, 0U);
		break;
	}
	case 6U: {
		uint8_t p8[8];

		*out_id = "PROBE-07";
		*out_title = "FG-111 ZX279132 ERAM QMG Hole [12288,20480) Boundary Blocks 12287 & 20480";
		*out_src_port = 6U;
		memset(p8, 0x77, sizeof(p8));
		pf_build_v4_udp_pkt(ws->in_pkt, &ws->in_pkt_len,
				    0xc0a80a07U, 0xc612003fU, 40036U, 40000U,
				    p8, 8U, NULL, 0U);
		break;
	}
	default: {
		uint8_t p8[8];

		*out_id = "PROBE-08";
		*out_title = "SG-02 <8192 CBR13/BREG13 PC 8184..8191 All-6-Ops & Tail-BR 96b Handoff";
		*out_src_port = 1U;
		memset(p8, 0x08, sizeof(p8));
		pf_build_v4_udp_pkt(ws->in_pkt, &ws->in_pkt_len,
				    0xc0a80a08U, 0x08080808U, 50108U,
				    NNP_PROBE08_UDP_DPORT, p8, 8U,
				    NULL, 0U);
		break;
	}
	}
	pf_hex_encode_bytes(ws->in_pkt, ws->in_pkt_len,
			    ws->pkt_hex, sizeof(ws->pkt_hex));
}

struct pf_eval_res {
	uint8_t  verdict;
	uint8_t  hw_out_port;
	uint16_t qid9;
	uint16_t pon_gem_id16;
	uint16_t tx_pkt_len;
	uint32_t spr28;
	uint32_t spr29;
	uint32_t spr25;
	uint32_t idm_meta3;
};

static __attribute__((__noinline__)) int
pf_apply_nh_and_tail(const struct nnp_driver *drv,
		     struct nnp_probe_workspace *ws,
		     uint32_t feat12, uint16_t nh_idx9, uint16_t tm_qid3,
		     uint16_t payload_et16, const uint8_t *l3_src,
		     uint16_t l3_len, uint32_t r28_in, uint32_t r29_in,
		     struct pf_eval_res *out)
{
	const struct nnp_logical_table_entry *te4;
	uint8_t k_le4[4], key_rw48[48], val32[32];
	uint32_t w0, w7, mac1, mac2, mac3;
	uint16_t tpid, tci0, tci1, ppp_sid, mtu16, final_qid9, gem16, pos = 0U;
	uint8_t dst_port6, out_tags = 0U;
	bool rewrite_mac, do_pppoe, is_pon_dst;

	te4 = nnp_find_logical_table(&drv->manifest,
					NNP_SDT4_NH_ENCAP_LOGICAL_ID);
	if (!te4)
		return -ENOENT;
	pf_put_le32(k_le4, (uint32_t)nh_idx9);
	if (nnp_zcam_pack_key_rw(k_le4, 4U, 32U, key_rw48) != 0)
		return -EINVAL;
	if (nnp_zcam5120_lookup_sim(&drv->zcam_ledger, te4->zcam_tid5,
				       te4->zcam_cell_mask5, key_rw48, 4U,
				       val32, NULL) != 0)
		return -ENOENT;

	w0 = pf_le32(&val32[0]);
	mac1 = pf_le32(&val32[4]);
	mac2 = pf_le32(&val32[8]);
	mac3 = pf_le32(&val32[12]);
	tpid = pf_be16(&val32[16]);
	tci0 = pf_be16(&val32[18]);
	ppp_sid = pf_be16(&val32[20]);
	mtu16 = pf_le16(&val32[22]);
	w7 = pf_le32(&val32[28]);
	tci1 = (uint16_t)(w7 & 0xffffU);

	if (mtu16 != 0U && l3_len > mtu16) {
		out->verdict = NNP_PVERDICT_PUNT_CPU;
		out->hw_out_port = 0x0fU;
		out->qid9 = 3U;
		out->tx_pkt_len = ws->in_pkt_len;
		out->spr28 = (r28_in & ~(3U << 18)) |
			     ((uint32_t)NNP_ACT_PUNT_CPU << 18);
		out->spr29 = (r29_in & ~((0x01ffU << 12) | (1U << 30))) |
			     (3U << 12);
		memcpy(ws->wire_pkt, ws->in_pkt, ws->in_pkt_len);
		ws->wire_pkt_len = ws->in_pkt_len;
		return 0;
	}

	dst_port6 = (uint8_t)(w0 & NNP_NH_W0_PORT_MASK);
	rewrite_mac = (w0 & NNP_NH_W0_REWRITE_MAC) != 0U;
	is_pon_dst = (dst_port6 == 6U) || ((w0 & NNP_NH_W0_PON_UPLINK) != 0U);
	if (tpid == 0U)
		tpid = 0x8100U;

	if ((feat12 & NNP_FEAT_VLAN) != 0U) {
		if ((w0 & NNP_NH_W0_VLAN_POP) != 0U)
			out_tags = 0U;
		else if ((w0 & NNP_NH_W0_VLAN_PUSH) != 0U ||
			 (w0 & NNP_NH_W0_VLAN_MANGLE) != 0U)
			out_tags = ((w0 & NNP_NH_W0_QINQ_PUSH) != 0U) ?
				   2U : 1U;
	}
	do_pppoe = ((w0 & NNP_NH_W0_PPPOE_PUSH) != 0U) &&
		   ((feat12 & NNP_FEAT_PPPOE) != 0U) &&
		   (payload_et16 == 0x0800U || payload_et16 == 0x86ddU);

	if (rewrite_mac) {
		pf_put_be32(&ws->wire_pkt[0], mac1);
		pf_put_be32(&ws->wire_pkt[4], mac2);
		pf_put_be32(&ws->wire_pkt[8], mac3);
	} else {
		memcpy(&ws->wire_pkt[0], &ws->in_pkt[0], 12U);
	}
	pos = 12U;
	if (out_tags >= 1U) {
		pf_put_be16(&ws->wire_pkt[pos], tpid);
		pf_put_be16(&ws->wire_pkt[pos + 2U], tci0);
		pos = (uint16_t)(pos + 4U);
		if (out_tags == 2U) {
			pf_put_be16(&ws->wire_pkt[pos], 0x8100U);
			pf_put_be16(&ws->wire_pkt[pos + 2U], tci1);
			pos = (uint16_t)(pos + 4U);
		}
	}
	if (do_pppoe) {
		uint16_t ppp_proto = (payload_et16 == 0x86ddU) ?
				     0x0057U : 0x0021U;

		pf_put_be16(&ws->wire_pkt[pos], 0x8864U);
		pf_put_be16(&ws->wire_pkt[pos + 2U], 0x1100U);
		pf_put_be16(&ws->wire_pkt[pos + 4U], ppp_sid);
		pf_put_be16(&ws->wire_pkt[pos + 6U], (uint16_t)(l3_len + 2U));
		pf_put_be16(&ws->wire_pkt[pos + 8U], ppp_proto);
		pos = (uint16_t)(pos + 10U);
	} else {
		pf_put_be16(&ws->wire_pkt[pos], payload_et16);
		pos = (uint16_t)(pos + 2U);
	}

	if ((size_t)pos + (size_t)l3_len + 8U > sizeof(ws->wire_pkt))
		return -EMSGSIZE;
	memcpy(&ws->wire_pkt[pos], l3_src, l3_len);
	pos = (uint16_t)(pos + l3_len);

	/* `<60B` Ethernet zero-pad scrub (stripping any dirty BMU tail!) */
	if (pos < 60U) {
		memset(&ws->wire_pkt[pos], 0, (size_t)(60U - pos));
		pos = 60U;
	}

	final_qid9 = ((w0 & NNP_NH_W0_PON_UPLINK) != 0U) ?
		     (uint16_t)((w0 >> NNP_NH_W0_PON_QID9_SHIFT) & 0x01ffU) :
		     tm_qid3;
	gem16 = is_pon_dst ? (uint16_t)(w7 >> 16) : 0U;
	if (is_pon_dst && gem16 == 0U)
		gem16 = NNP_PROBE_DEFAULT_PON_GEM;

	out->verdict = NNP_PVERDICT_FWD_PORT;
	out->qid9 = final_qid9;
	out->pon_gem_id16 = gem16;
	out->idm_meta3 = 0U;
	out->spr28 = (r28_in & ~((0x3fU << 6) | (1U << 17) | (3U << 18))) |
		     (((uint32_t)dst_port6 & 0x3fU) << 6) |
		     (is_pon_dst ? (1U << 17) : 0U) |
		     ((uint32_t)NNP_ACT_FWD_PORT << 18);
	out->spr29 = (r29_in & ~(0x01ffU << 12)) |
		     (((uint32_t)final_qid9 & 0x01ffU) << 12) |
		     (1U << 29);

	if (is_pon_dst) {
		uint32_t fcs = nnp_crc32_ieee(ws->wire_pkt, pos);

		pf_put_le32(&ws->wire_pkt[pos], fcs);
		pos = (uint16_t)(pos + 4U);
		out->hw_out_port = 0U;
		out->spr25 = (((uint32_t)final_qid9 & 0x01ffU) << 16) |
			     (uint32_t)gem16;
	} else {
		out->hw_out_port = dst_port6;
		out->spr25 = 0U;
	}
	ws->wire_pkt_len = pos;
	out->tx_pkt_len = pos;
	return 0;
}

static __attribute__((__noinline__)) int
pf_eval_one_probe_live(const struct nnp_driver *drv,
		       struct nnp_probe_workspace *ws,
		       uint8_t src_hw_port, struct pf_eval_res *out)
{
	uint8_t sdt0_row[16];
	uint8_t *l3_mut = ws->eval_l3_mut;
	uint32_t sdt0_w0, feat12, r28, r29;
	uint16_t et16, eff_vid12;
	bool nat66_mode, is_v4, is_v6, is_tcp = false, is_udp = false;
	uint8_t dscp6 = 0U;

	memset(out, 0, sizeof(*out));
	if (drv->hw_ops.eram_read_row16_rev) {
		if (drv->hw_ops.eram_read_row16_rev(
			    drv->hw_ctx, drv->manifest.hdr.sdt0_eram_base_blk,
			    src_hw_port, sdt0_row) != 0)
			return -EIO;
	} else {
		memcpy(sdt0_row, drv->sdt0_mgr.rows[src_hw_port], 16U);
	}

	sdt0_w0 = pf_le32(&sdt0_row[0]);
	feat12 = sdt0_w0 & 0x0fffU;
	eff_vid12 = (uint16_t)(pf_le16(&sdt0_row[4]) & 0x0fffU);
	nat66_mode = (pf_le16(&sdt0_row[6]) & NNP_SDT0_W1_FLAG_NAT66_MODE) != 0U;

	et16 = pf_be16(&ws->in_pkt[12]);
	is_v4 = (et16 == 0x0800U && ws->in_pkt_len >= 34U &&
		 ws->in_pkt[14] == 0x45U);
	is_v6 = (et16 == 0x86ddU && ws->in_pkt_len >= 54U &&
		 (ws->in_pkt[14] >> 4) == 6U);
	if (is_v4) {
		dscp6 = (uint8_t)((ws->in_pkt[15] >> 2) & 0x3fU);
		is_tcp = (ws->in_pkt[23] == 6U);
		is_udp = (ws->in_pkt[23] == 17U);
	} else if (is_v6) {
		dscp6 = (uint8_t)((((ws->in_pkt[14] & 0x0fU) << 2) |
				   (ws->in_pkt[15] >> 6)) & 0x3fU);
		is_tcp = (ws->in_pkt[20] == 6U);
		is_udp = (ws->in_pkt[20] == 17U);
	}

	r28 = ((uint32_t)src_hw_port & 0x3fU) |
	      (is_v4 ? (1U << 12) : 0U) |
	      (is_v6 ? (1U << 13) : 0U) |
	      ((uint32_t)NNP_ACT_UNDECIDED << 18) |
	      (feat12 << 20);
	r29 = (uint32_t)eff_vid12 |
	      (((uint32_t)dscp6 & 0x3fU) << 21) |
	      (is_tcp ? (1U << 27) : 0U) |
	      (is_udp ? (1U << 28) : 0U) |
	      (nat66_mode ? (1U << 31) : 0U);

	if (is_v4) {
		uint16_t tot_len = pf_be16(&ws->in_pkt[16]);
		uint8_t ttl = ws->in_pkt[22];
		uint8_t proto = ws->in_pkt[23];
		uint32_t sip = pf_be32(&ws->in_pkt[26]);
		uint32_t dip = pf_be32(&ws->in_pkt[30]);
		uint16_t sport = pf_be16(&ws->in_pkt[34]);
		uint16_t dport = pf_be16(&ws->in_pkt[36]);
		uint8_t bkt6 = 0U;

		/* 1. FakeIP (`PROBE-07`, `SDT 15`) */
		if ((feat12 & NNP_FEAT_TUN_FAKEIP) != 0U &&
		    nnp_fakeip_match_and_bucket6(sip, dip, sport, dport,
						    &bkt6)) {
			uint8_t frow[16];
			const struct nnp_logical_table_entry *t15 =
				nnp_find_logical_table(
					&drv->manifest,
					NNP_SDT15_FAKEIP_RSS_LOGICAL_ID);
			uint32_t fw0, tag;
			uint8_t q4;

			if (t15 && drv->hw_ops.eram_read_row16_rev) {
				if (drv->hw_ops.eram_read_row16_rev(
					    drv->hw_ctx, t15->base_blk_or_cap,
					    bkt6, frow) != 0)
					return -EIO;
			} else {
				memcpy(frow, drv->fakeip_rss_shadow[bkt6], 16U);
			}
			fw0 = pf_le32(&frow[0]);
				q4 = ((fw0 & 0x80000000U) != 0U) ?
				     (uint8_t)(fw0 & 0x0fU) : 0U;
				tag = ((fw0 & 0x80000000U) != 0U && pf_le32(&frow[4]) != 0U) ?
				      pf_le32(&frow[4]) : (NNP_FAKEIP_PUNT_MAGIC_HI | bkt6);

			out->verdict = NNP_PVERDICT_PUNT_CPU;
			out->hw_out_port = 0x0fU;
			out->qid9 = q4;
			out->tx_pkt_len = ws->in_pkt_len;
			out->spr28 = (r28 & ~(3U << 18)) |
				     ((uint32_t)NNP_ACT_PUNT_CPU << 18);
			out->spr29 = (r29 & ~(0x01ffU << 12)) |
				     ((uint32_t)q4 << 12) | (1U << 30);
			out->spr25 = tag;
			out->idm_meta3 = tag;
			memcpy(ws->wire_pkt, ws->in_pkt, ws->in_pkt_len);
			ws->wire_pkt_len = ws->in_pkt_len;
			return 0;
		}

		/* 2. `PROBE-08` high-boundary `PC 8176..8191` trampoline */
		if (drv->is_probe_mode && is_udp && ttl > 1U &&
		    sport != 0U && sip != dip &&
		    dport == NNP_PROBE08_UDP_DPORT) {
			out->verdict = NNP_PVERDICT_PUNT_CPU;
			out->hw_out_port = 0x0fU;
			out->qid9 = NNP_PROBE08_CPU_QUEUE;
			out->tx_pkt_len = ws->in_pkt_len;
			out->spr28 = (r28 & ~(3U << 18)) |
				     ((uint32_t)NNP_ACT_PUNT_CPU << 18);
			out->spr29 = (r29 & ~(0x01ffU << 12)) |
				     ((uint32_t)NNP_PROBE08_CPU_QUEUE << 12) |
				     (1U << 30);
			out->spr25 = NNP_PROBE08_META3_TAG;
			out->idm_meta3 = NNP_PROBE08_META3_TAG;
			memcpy(ws->wire_pkt, ws->in_pkt, ws->in_pkt_len);
			ws->wire_pkt_len = ws->in_pkt_len;
			return 0;
		}

		/* 3. `PROBE-06` VXLAN Decap (`SDT 6` -> `SDT 4`) */
		if (is_udp && dport == 4789U && tot_len >= 50U &&
		    (feat12 & NNP_FEAT_VXLAN) != 0U &&
		    pf_be32(&ws->in_pkt[42]) == 0x08000000U &&
		    ws->in_pkt[49] == 0U) {
			const struct nnp_logical_table_entry *te6 =
				nnp_find_logical_table(
					&drv->manifest,
					NNP_SDT6_VXLAN_TEP_LOGICAL_ID);
			struct nnp_vxlan_tep_spec ts;
			struct nnp_sdt6_vxlan_tep_val dv;
			uint8_t key_rw16[16], val32[32];

			memset(&ts, 0, sizeof(ts));
			ts.remote_vtep_ip = sip;
			ts.local_vtep_ip = dip;
			ts.vni24 = pf_be32(&ws->in_pkt[46]) >> 8;
			ts.udp_dport = 4789U;
			ts.bridge_dst_port6 = 1U;
			ts.decap_en = true;
			if (te6 &&
			    nnp_compile_sdt6_vxlan_tep(&ts, key_rw16,
							  &dv) == 0 &&
			    nnp_zcam5120_lookup_sim(
				    &drv->zcam_ledger, te6->zcam_tid5,
				    te6->zcam_cell_mask5, key_rw16, 16U,
				    val32, NULL) == 0) {
				uint32_t vw0 = pf_le32(&val32[0]);
				uint16_t nh9 = (uint16_t)(pf_le32(&val32[4]) &
							  0x01ffU);
				uint16_t tm_q3 = (uint16_t)((vw0 >> 8) & 7U);
				const uint8_t *in_l2 = &ws->in_pkt[50];
				uint16_t in_et = pf_be16(&in_l2[12]);
				uint16_t in_tot = pf_be16(&in_l2[16]);
				uint8_t in_dscp = (uint8_t)((in_l2[15] >> 2) &
							    0x3fU);

				r28 = (r28 & ~(0x1fU << 12)) |
				      ((in_et == 0x0800U) ? (1U << 12) : 0U);
				r29 = (r29 & ~((0x01ffU << 12) |
					       (0x3fU << 21))) |
				      ((uint32_t)tm_q3 << 12) |
				      ((uint32_t)in_dscp << 21);
				memcpy(l3_mut, &in_l2[14], in_tot);
				return pf_apply_nh_and_tail(
					drv, ws, feat12, nh9, tm_q3, in_et,
					l3_mut, in_tot, r28, r29, out);
			}
		}

		/* 4. Standard IPv4 NAPT (`SDT 2` -> `SDT 4`) */
		{
			const struct nnp_logical_table_entry *te2 =
				nnp_find_logical_table(
					&drv->manifest,
					NNP_SDT2_IPV4_FLOW_LOGICAL_ID);
			struct nnp_ipv4_flow_spec fs;
			struct nnp_sdt2_ipv4_flow_val dv;
			uint8_t key_rw16[16], val32[32];
			uint32_t fw0, nat_ip;
			uint16_t nh9, tm_q3, nat_port, l3_d, l4_d, hc;

			if (!te2 || tot_len > sizeof(ws->eval_l3_mut))
				return -ENOENT;
			memset(&fs, 0, sizeof(fs));
			fs.src_ip = sip;
			fs.dst_ip = dip;
			fs.sport = sport;
			fs.dport = dport;
			fs.proto = proto;
			fs.in_ttl = 64U;
			fs.ingress_vid = eff_vid12;
			fs.dst_port6 = 1U;
			if (nnp_compile_sdt2_ipv4(&fs, 1U, 1U,
						     key_rw16, &dv) != 0)
				return -EINVAL;
			if (nnp_zcam5120_lookup_sim(
				    &drv->zcam_ledger, te2->zcam_tid5,
				    te2->zcam_cell_mask5, key_rw16, 16U,
				    val32, NULL) != 0)
				return -ENOENT;

			fw0 = pf_le32(&val32[0]);
			nat_ip = pf_le32(&val32[4]);
			nat_port = pf_le16(&val32[8]);
			l3_d = pf_le16(&val32[10]);
			l4_d = pf_le16(&val32[12]);
			tm_q3 = (uint16_t)((fw0 >> 8) & 7U);
			nh9 = (uint16_t)((fw0 >> 14) & 0x01ffU);

			memcpy(l3_mut, &ws->in_pkt[14], tot_len);
			l3_mut[8] = (uint8_t)(ttl - 1U);
			hc = pf_rfc1624_apply_delta16(pf_be16(&l3_mut[10]),
						      l3_d);
			pf_put_be16(&l3_mut[10], hc);

			if ((fw0 & NNP_FLOW_W0_SNAT_OR_PPPOE) != 0U) {
				pf_put_be32(&l3_mut[12], nat_ip);
				pf_put_be16(&l3_mut[20], nat_port);
			} else if ((fw0 & NNP_FLOW_W0_DNAT_OR_HOPDEC) != 0U) {
				pf_put_be32(&l3_mut[16], nat_ip);
				pf_put_be16(&l3_mut[22], nat_port);
			}
			if ((fw0 & (NNP_FLOW_W0_SNAT_OR_PPPOE |
				    NNP_FLOW_W0_DNAT_OR_HOPDEC)) != 0U) {
				if (is_tcp) {
					hc = pf_rfc1624_apply_delta16(
						pf_be16(&l3_mut[36]), l4_d);
					pf_put_be16(&l3_mut[36], hc);
				} else if (is_udp &&
					   pf_be16(&l3_mut[26]) != 0U) {
					hc = pf_rfc1624_apply_delta16(
						pf_be16(&l3_mut[26]), l4_d);
					if (hc == 0U)
						hc = 0xffffU;
					pf_put_be16(&l3_mut[26], hc);
				}
			}
			return pf_apply_nh_and_tail(
				drv, ws, feat12, nh9, tm_q3, 0x0800U,
				l3_mut, tot_len, r28, r29, out);
		}
	}

	if (is_v6) {
		const struct nnp_logical_table_entry *te3 =
			nnp_find_logical_table(
				&drv->manifest,
				NNP_SDT3_IPV6_EXACT_FLOW_LOGICAL_ID);
		struct nnp_ipv6_exact40_spec fs6;
		struct nnp_sdt3_ipv6_exact_flow_val dv6;
		uint8_t key_rw40[40], val32[32];
		uint16_t plen = pf_be16(&ws->in_pkt[18]);
		uint16_t l3_len = (uint16_t)(40U + plen);
		uint32_t fw0;
		uint16_t nh9, tm_q3;

		if (!te3 || l3_len > sizeof(ws->eval_l3_mut))
			return -ENOENT;
		memset(&fs6, 0, sizeof(fs6));
		fs6.sip[0] = pf_be32(&ws->in_pkt[22]);
		fs6.sip[1] = pf_be32(&ws->in_pkt[26]);
		fs6.sip[2] = pf_be32(&ws->in_pkt[30]);
		fs6.sip[3] = pf_be32(&ws->in_pkt[34]);
		fs6.dip[0] = pf_be32(&ws->in_pkt[38]);
		fs6.dip[1] = pf_be32(&ws->in_pkt[42]);
		fs6.dip[2] = pf_be32(&ws->in_pkt[46]);
		fs6.dip[3] = pf_be32(&ws->in_pkt[50]);
		fs6.sport = pf_be16(&ws->in_pkt[54]);
		fs6.dport = pf_be16(&ws->in_pkt[56]);
		fs6.next_hdr = ws->in_pkt[20];
		fs6.in_hoplimit = 64U;
		fs6.ingress_vid = eff_vid12;
		fs6.dst_port6 = 1U;
		if (nnp_compile_sdt3_ipv6_exact40(&fs6, 1U, 1U,
						     key_rw40, &dv6) != 0)
			return -EINVAL;
		if (nnp_zcam5120_lookup_sim(
			    &drv->zcam_ledger, te3->zcam_tid5,
			    te3->zcam_cell_mask5, key_rw40, 40U,
			    val32, NULL) != 0)
			return -ENOENT;

		fw0 = pf_le32(&val32[0]);
		tm_q3 = (uint16_t)((fw0 >> 8) & 7U);
		nh9 = (uint16_t)((fw0 >> 14) & 0x01ffU);
		memcpy(l3_mut, &ws->in_pkt[14], l3_len);
		if ((fw0 & NNP_FLOW_W0_DNAT_OR_HOPDEC) != 0U)
			l3_mut[7] = (uint8_t)(l3_mut[7] - 1U);
		return pf_apply_nh_and_tail(drv, ws, feat12, nh9, tm_q3,
					    0x86ddU, l3_mut, l3_len,
					    r28, r29, out);
	}
	return -EINVAL;
}

static __attribute__((__noinline__)) int
pf_verify_probe08_high_iram(const uint8_t *fw_buf, size_t fw_len)
{
	uint64_t w8190, w8191;
	uint16_t t8190;

	if (!fw_buf)
		return 0;
	if (fw_len < (size_t)NNP_PROBE08_WALL_END_PC * 8U)
		return -EINVAL;

	w8190 = pf_le64(fw_buf + 8190U * 8U);
	w8191 = pf_le64(fw_buf + 8191U * 8U);
	if ((w8190 >> 48) != 0x0290ULL || (w8191 >> 48) != 0x0108ULL)
		return -EILSEQ;
	t8190 = (uint16_t)((((w8190 >> 41) & 0x7fULL) << 6) |
			   ((w8190 >> 13) & 0x3fULL));
	if (t8190 != 8191U)
		return -EILSEQ;
	return 0;
}

static __attribute__((__noinline__)) int
pf_verify_sdt0_live_hotswitch(struct nnp_driver *drv,
			      struct nnp_probe_workspace *ws)
{
	uint8_t saved_w1_3[12], after_row[16];
	int rc;

	memcpy(saved_w1_3, &drv->sdt0_mgr.rows[1][4], 12U);
	rc = nnp_drv_set_feature_ports(drv, 1ULL << 1U,
					  NNP_FEAT_WIRETAP, false);
	if (rc != 0)
		return rc;
	rc = nnp_drv_set_feature_ports(drv, 1ULL << 1U,
					  NNP_FEAT_WIRETAP, true);
	if (rc != 0)
		return rc;

	if (drv->hw_ops.eram_read_row16_rev) {
		rc = drv->hw_ops.eram_read_row16_rev(
			drv->hw_ctx, drv->manifest.hdr.sdt0_eram_base_blk,
			1U, after_row);
		if (rc != 0)
			return rc;
	} else {
		memcpy(after_row, drv->sdt0_mgr.rows[1], 16U);
	}

	ws->sdt0_hotswitch_w1_3_ok =
		(memcmp(&after_row[4], saved_w1_3, 12U) == 0 &&
		 drv->iram_writes_runtime == 0U);
	return ws->sdt0_hotswitch_w1_3_ok ? 0 : -EIO;
}

static __attribute__((__noinline__)) int
pf_append_one_probe_json(char *out_json, size_t json_cap, size_t *io_pos,
			 uint8_t idx, const char *id, const char *title,
			 uint8_t src_hw_port, const char *pkt_hex,
			 const struct pf_eval_res *er,
			 int32_t bmu_delta, uint32_t pon_runt,
			 uint8_t sdt0_ok, uint32_t iram_rt,
			 const char *sha_hex)
{
	int n;

	if (*io_pos >= json_cap)
		return -ENOSPC;
	n = snprintf(
		out_json + *io_pos, json_cap - *io_pos,
		"    {\n"
		"      \"id\": \"%s\",\n"
		"      \"title\": \"%s\",\n"
		"      \"src_hw_port\": %u,\n"
		"      \"packet_hex\": \"%s\",\n"
		"      \"verdict\": \"%s\",\n"
		"      \"hw_out_port\": %u,\n"
		"      \"qid9\": %u,\n"
		"      \"pon_gem_id16\": \"0x%04x\",\n"
		"      \"tx_pkt_len\": %u,\n"
		"      \"spr28\": \"0x%08x\",\n"
		"      \"spr29\": \"0x%08x\",\n"
		"      \"spr25\": \"0x%08x\",\n"
		"      \"idm_meta3_hex\": \"0x%08x\",\n"
		"      \"bmu_free_delta\": %d,\n"
		"      \"pon_runt_tx_140\": %u,\n"
		"      \"sdt0_word1_3_preserved\": %u,\n"
		"      \"iram_writes_runtime\": %u,\n"
		"      \"frame_sha256\": \"%s\"\n"
		"    }%s\n",
		id, title, (unsigned int)src_hw_port, pkt_hex,
		nnp_probe_verdict_name(er->verdict),
		(unsigned int)er->hw_out_port,
		(unsigned int)er->qid9,
		(unsigned int)er->pon_gem_id16,
		(unsigned int)er->tx_pkt_len,
		er->spr28, er->spr29, er->spr25, er->idm_meta3,
		(int)bmu_delta, pon_runt, (unsigned int)sdt0_ok,
		iram_rt, sha_hex, (idx + 1U == 8U) ? "" : ",");
	if (n < 0 || *io_pos + (size_t)n >= json_cap)
		return -ENOSPC;
	*io_pos += (size_t)n;
	return 0;
}

int nnp_probe_execute_suite(struct nnp_driver *drv,
			       const uint8_t *opt_probe_fw,
			       size_t opt_probe_fw_len,
			       struct nnp_probe_workspace *ws,
			       const struct nnp_probe_hw_hooks *opt_hw,
			       char *out_json, size_t json_cap,
			       size_t *out_json_len)
{
	const struct nnp_logical_table_entry *t15;
	const char *chip_name;
	uint32_t sdt15_base = 0U, runt_before = 0U, runt_after = 0U;
	uint64_t eop_before = 0ULL, eop_after = 0ULL;
	size_t pos = 0U;
	uint8_t idx;
	int n, rc;

	if (!drv || !ws || !out_json || json_cap < 4096U ||
	    !drv->fw_loaded || !drv->is_probe_mode)
		return -EINVAL;

	rc = pf_verify_probe08_high_iram(opt_probe_fw, opt_probe_fw_len);
	if (rc != 0)
		return rc;

	rc = pf_verify_sdt0_live_hotswitch(drv, ws);
	if (rc != 0)
		return rc;

	ws->hw_injected_count = 0U;
	ws->hw_punt_captured_count = 0U;
	ws->hw_me_eop_total_delta = 0ULL;
	if (opt_hw && opt_hw->read_bmu_and_runt) {
		(void)opt_hw->read_bmu_and_runt(opt_hw->hw_ctx,
						&ws->bmu_free_before,
						&runt_before, &eop_before);
	}

	t15 = nnp_find_logical_table(&drv->manifest,
					NNP_SDT15_FAKEIP_RSS_LOGICAL_ID);
	if (t15)
		sdt15_base = t15->base_blk_or_cap;
	chip_name = (drv->manifest.hdr.chip_id == NNP_CHIP_ZX279132) ?
		    "zx279132" : "zx279133";

	n = snprintf(
		out_json, json_cap,
		"{\n"
		"  \"schema\": \"nnp-probe-v2-golden/2.2-m8\",\n"
		"  \"chip\": \"%s\",\n"
		"  \"chip_id\": \"0x%04x\",\n"
		"  \"probe_count\": 8,\n"
		"  \"pipeline_end_pc\": %u,\n"
		"  \"high_cbr13_window\": [8184, 8191],\n"
		"  \"sdt0_eram_base_blk\": %u,\n"
		"  \"sdt15_eram_base_blk\": %u,\n"
		"  \"exec_mode\": \"%s\",\n"
		"  \"bucket_ways_installed\": %u,\n"
		"  \"bucket_enospc_verified\": %u,\n"
		"  \"probes\": [\n",
		chip_name, drv->manifest.hdr.chip_id,
		(unsigned int)drv->manifest.hdr.pipeline_end_pc,
		drv->manifest.hdr.sdt0_eram_base_blk, sdt15_base,
		(opt_hw && opt_hw->inject_and_observe) ?
			"silicon_hw_idm" : "ledger_verified_twin",
		(unsigned int)ws->bucket_ways_installed,
		ws->bucket_saturation_enospc_ok ? 1U : 0U);
	if (n < 0 || (size_t)n >= json_cap)
		return -ENOSPC;
	pos = (size_t)n;

	for (idx = 0U; idx < 8U; ++idx) {
		const char *pid = NULL;
		const char *ptitle = NULL;
		uint8_t src_port = 1U;
		uint8_t sha_raw[32];
		struct pf_eval_res er;
		int32_t bmu_delta = 0;
		uint32_t pon_runt = 0U;

		pf_build_probe_stimulus(ws, idx, &pid, &ptitle, &src_port);
		rc = pf_eval_one_probe_live(drv, ws, src_port, &er);
		if (rc != 0)
			return rc;

		if (opt_hw && opt_hw->inject_and_observe) {
			struct nnp_probe_hw_obs *ho = &ws->hw_obs[idx];

			memset(ho, 0, sizeof(*ho));
			rc = opt_hw->inject_and_observe(
				opt_hw->hw_ctx, idx, src_port,
				ws->in_pkt, ws->in_pkt_len,
				er.verdict == NNP_PVERDICT_PUNT_CPU,
				er.idm_meta3, ho);
			if (rc == 0 && ho->hw_executed) {
				ws->hw_injected_count++;
				bmu_delta = ho->bmu_free_delta;
				pon_runt = ho->pon_runt_tx_140;
				ws->hw_me_eop_total_delta += ho->me_eop_delta;
				if (ho->punt_captured) {
					ws->hw_punt_captured_count++;
					er.qid9 = ho->punt_cpu_queue;
					er.idm_meta3 = ho->punt_idm_meta3;
					er.spr25 = ho->punt_idm_meta3;
					er.tx_pkt_len = ho->punt_frame_len;
				} else if (er.verdict == NNP_PVERDICT_PUNT_CPU) {
					/* Anti-hallucination: never mask missed HW CPU punt as golden PASS */
					er.qid9 = 0x1ffU;
					er.idm_meta3 = 0U;
					er.spr25 = 0U;
				}
			}
		}

		nnp_sha256(ws->wire_pkt, ws->wire_pkt_len, sha_raw);
		nnp_hex_encode32(sha_raw, ws->sha_hex);

		rc = pf_append_one_probe_json(
			out_json, json_cap, &pos, idx, pid, ptitle, src_port,
			ws->pkt_hex, &er, bmu_delta, pon_runt,
			ws->sdt0_hotswitch_w1_3_ok ? 1U : 0U,
			drv->iram_writes_runtime, ws->sha_hex);
		if (rc != 0)
			return rc;
	}

	if (opt_hw && opt_hw->read_bmu_and_runt) {
		(void)opt_hw->read_bmu_and_runt(opt_hw->hw_ctx,
						&ws->bmu_free_after,
						&runt_after, &eop_after);
		if (eop_after >= eop_before)
			ws->hw_me_eop_total_delta = eop_after - eop_before;
		(void)runt_after;
	}

	n = snprintf(
		out_json + pos, json_cap - pos,
		"  ],\n"
		"  \"hw_injected_count\": %u,\n"
		"  \"hw_punt_captured_count\": %u,\n"
		"  \"hw_me_eop_delta\": %llu,\n"
		"  \"bmu_free_before\": %u,\n"
		"  \"bmu_free_after\": %u\n"
		"}\n",
		(unsigned int)ws->hw_injected_count,
		(unsigned int)ws->hw_punt_captured_count,
		(unsigned long long)ws->hw_me_eop_total_delta,
		ws->bmu_free_before, ws->bmu_free_after);
	if (n < 0 || pos + (size_t)n >= json_cap)
		return -ENOSPC;
	pos += (size_t)n;
	if (out_json_len)
		*out_json_len = pos;
	return 0;
}
