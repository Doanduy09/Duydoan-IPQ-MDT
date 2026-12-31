/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * nnp_probe_runner.c — ZWRT NNP Standalone Board Probe Verifier,
 * Offline Fixture Simulator & Locked Diagnostic Dumper (`nnp-probe-runner`).
 *
 * Pure C11, zero `libm`, zero unlocked `devmem` (`FG-V2-W2-004` / `FG-142`),
 * strictly `< 512B` AArch64 stack frame per function (`-Wframe-larger-than=512`).
 */
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "nnp_probe_fixture.h"

#define NNP_DEFAULT_DBG_DIR "/sys/kernel/debug/nnp"

static uint8_t *pr_read_file(const char *path, size_t *out_len)
{
	static const size_t max_sz = 64U * 1024U * 1024U;
	FILE *fp;
	uint8_t *buf = NULL;
	size_t len = 0U;
	size_t cap = 4096U;

	if (!path || !out_len)
		return NULL;
	fp = fopen(path, "rb");
	if (!fp)
		return NULL;
	buf = (uint8_t *)malloc(cap + 1U);
	if (!buf) {
		fclose(fp);
		return NULL;
	}
	for (;;) {
		size_t n;

		if (len == cap) {
			size_t ncap;
			uint8_t *nbuf;

			if (cap >= max_sz) {
				free(buf);
				fclose(fp);
				return NULL;
			}
			ncap = (cap > max_sz / 2U) ? max_sz : (cap * 2U);
			nbuf = (uint8_t *)realloc(buf, ncap + 1U);
			if (!nbuf) {
				free(buf);
				fclose(fp);
				return NULL;
			}
			buf = nbuf;
			cap = ncap;
		}
		n = fread(buf + len, 1U, cap - len, fp);
		len += n;
		if (n == 0U)
			break;
	}
	if (ferror(fp) || len == 0U) {
		free(buf);
		fclose(fp);
		return NULL;
	}
	buf[len] = '\0';
	fclose(fp);
	*out_len = len;
	return buf;
}

static int pr_write_file(const char *path, const void *data, size_t len)
{
	FILE *fp;
	int wr_err;

	if (!path || !data)
		return -EINVAL;
	fp = fopen(path, "wb");
	if (!fp)
		return -errno ? -errno : -EIO;
	if (len > 0U && fwrite(data, 1U, len, fp) != len) {
		fclose(fp);
		return -EIO;
	}
	wr_err = (fflush(fp) != 0 || ferror(fp) != 0) ? 1 : 0;
	if (fclose(fp) != 0 || wr_err != 0)
		return -EIO;
	return 0;
}

static int pr_parse_chip_u16(const char *s, uint16_t *out_chip)
{
	char *endp = NULL;
	unsigned long v;

	if (!s || !s[0] || !out_chip)
		return -EINVAL;
	if (strcmp(s, "zx279133") == 0 || strcmp(s, "ZX279133") == 0) {
		*out_chip = NNP_CHIP_ZX279133;
		return 0;
	}
	if (strcmp(s, "zx279132") == 0 || strcmp(s, "ZX279132") == 0) {
		*out_chip = NNP_CHIP_ZX279132;
		return 0;
	}
	errno = 0;
	v = strtoul(s, &endp, 0);
	if (errno != 0 || !endp || *endp != '\0' ||
	    (v != NNP_CHIP_ZX279133 && v != NNP_CHIP_ZX279132))
		return -EINVAL;
	*out_chip = (uint16_t)v;
	return 0;
}

static __attribute__((__noinline__)) void
pr_print_eval_report(const struct nnp_probe_suite *golden,
		     const struct nnp_probe_eval_report *rep)
{
	uint16_t i;

	for (i = 0U; i < rep->total_probes; ++i) {
		const struct nnp_probe_item_report *it = &rep->items[i];
		const char *title = golden->cases[i].title[0] ?
				    golden->cases[i].title : "probe";

		if (it->passed) {
			printf("[PASS] %-8s %-40s verdict=%s len=%u gem=0x%04x\n",
			       it->id, title,
			       nnp_probe_verdict_name(it->obs_verdict),
			       it->obs_tx_len, it->obs_gem_id);
		} else {
			printf("[FAIL] %-8s %-40s fail_mask=0x%04x exp=(%s,len=%u,gem=0x%04x) obs=(%s,len=%u,gem=0x%04x)\n",
			       it->id, title, it->fail_mask,
			       nnp_probe_verdict_name(it->exp_verdict),
			       it->exp_tx_len, it->exp_gem_id,
			       nnp_probe_verdict_name(it->obs_verdict),
			       it->obs_tx_len, it->obs_gem_id);
		}
	}
	printf("SUMMARY: passed=%u/%u failed=%u result=%s\n",
	       rep->passed_probes, rep->total_probes, rep->failed_probes,
	       rep->all_passed ? "PASS" : "FAIL");
}

static __attribute__((__noinline__)) int
cmd_verify_probe_fw(int argc, char **argv)
{
	struct nnp_driver *drv = NULL;
	struct nnp_probe_suite *gold = NULL;
	uint8_t *fw_buf = NULL, *gold_buf = NULL;
	size_t fw_len = 0U, gold_len = 0U;
	uint16_t chip = 0U, i;
	char sha_hex[65];
	int rc, exit_code = 1;

	if (argc != 2 && !(argc == 4 && strcmp(argv[2], "--chip") == 0)) {
		fprintf(stderr,
			"usage: nnp-probe-runner verify-probe-fw <nnp-probe-v2.bin> <golden.json> [--chip 0x9133|0x9132]\n");
		return 2;
	}
	if (argc == 4 && pr_parse_chip_u16(argv[3], &chip) != 0)
		return 2;

	fw_buf = pr_read_file(argv[0], &fw_len);
	gold_buf = pr_read_file(argv[1], &gold_len);
	drv = (struct nnp_driver *)calloc(1U, sizeof(*drv));
	gold = (struct nnp_probe_suite *)calloc(1U, sizeof(*gold));
	if (!fw_buf || !gold_buf || !drv || !gold) {
		fprintf(stderr, "error: failed to read probe firmware or golden JSON\n");
		goto out;
	}

	rc = nnp_probe_audit_firmware_and_golden(
		fw_buf, fw_len, (const char *)gold_buf, gold_len,
		chip, drv, gold);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] verify-probe-fw audit failed (%d)\n", rc);
		goto out;
	}

	nnp_hex_encode32(drv->manifest.probe_info.golden_json_sha256,
			    sha_hex);
	printf("[PASS] probe_fw chip=0x%04x end_pc=%u adapter_pc=%u probes=%u golden_sha256=%s\n",
	       drv->manifest.hdr.chip_id,
	       drv->manifest.hdr.pipeline_end_pc,
	       drv->manifest.hdr.adapter_start_pc,
	       gold->probe_count, sha_hex);
	for (i = 0U; i < gold->probe_count; ++i) {
		const struct nnp_probe_case *c = &gold->cases[i];

		printf("  [%2u] %-8s verdict=%-10s port=%2u qid=%3u len=%4u gem=0x%04x\n",
		       i, c->id, nnp_probe_verdict_name(c->verdict),
		       c->hw_out_port, c->qid9, c->tx_pkt_len,
		       c->pon_gem_id16);
	}
	exit_code = 0;

out:
	free(gold);
	free(drv);
	free(gold_buf);
	free(fw_buf);
	return exit_code;
}

/*
 * `CP-DBG-03` Fix: Trigger `load_probe_fw <relpath>` (NEVER `load_fw`) so
 * production `allow_probe_fw=0` modules accept the controlled debugfs probe
 * transaction and install the `PROBE-01..08` fixture automatically!
 */
static __attribute__((__noinline__)) int
pr_trigger_debugfs_load(const char *dbg_dir, const char *relpath)
{
	char *path_buf;
	size_t dlen = strlen(dbg_dir);
	FILE *fp;
	int wr_err;

	if (!relpath || !relpath[0] || relpath[0] == '/' ||
	    strstr(relpath, "..") != NULL)
		return -EINVAL;
	path_buf = (char *)malloc(dlen + 32U);
	if (!path_buf)
		return -ENOMEM;

	snprintf(path_buf, dlen + 32U, "%s/ctl", dbg_dir);
	fp = fopen(path_buf, "wb");
	if (!fp) {
		free(path_buf);
		return -ENOENT;
	}
	if (fprintf(fp, "load_probe_fw %s\n", relpath) < 0) {
		fclose(fp);
		free(path_buf);
		return -EIO;
	}
	wr_err = (fflush(fp) != 0 || ferror(fp) != 0) ? 1 : 0;
	if (fclose(fp) != 0 || wr_err != 0) {
		free(path_buf);
		return -EIO;
	}
	free(path_buf);
	return 0;
}

static __attribute__((__noinline__)) int cmd_run_probes(int argc, char **argv)
{
	const char *fw_path = NULL, *gold_path = NULL, *obs_path = NULL;
	const char *dbg_dir = NNP_DEFAULT_DBG_DIR, *load_rel = NULL;
	char *def_obs_path = NULL;
	struct nnp_driver *drv = NULL;
	struct nnp_probe_suite *gold = NULL, *obs = NULL;
	struct nnp_probe_eval_report *rep = NULL;
	uint8_t *fw_buf = NULL, *gold_buf = NULL, *obs_buf = NULL;
	size_t fw_len = 0U, gold_len = 0U, obs_len = 0U;
	uint16_t chip = 0U;
	int i, rc, exit_code = 1;

	if ((argc & 1) != 0 || argc < 4) {
		fprintf(stderr,
			"usage: nnp-probe-runner run-probes --fw <nnp-probe-v2.bin> --golden <golden.json> [--observed <obs.json>] [--load-relpath <rel>] [--debugfs-dir <dir>] [--chip 0x9133|0x9132]\n");
		return 2;
	}
	for (i = 0; i + 1 < argc; i += 2) {
		if (strcmp(argv[i], "--fw") == 0)
			fw_path = argv[i + 1];
		else if (strcmp(argv[i], "--golden") == 0)
			gold_path = argv[i + 1];
		else if (strcmp(argv[i], "--observed") == 0)
			obs_path = argv[i + 1];
		else if (strcmp(argv[i], "--debugfs-dir") == 0)
			dbg_dir = argv[i + 1];
		else if (strcmp(argv[i], "--load-relpath") == 0)
			load_rel = argv[i + 1];
		else if (strcmp(argv[i], "--chip") == 0) {
			if (pr_parse_chip_u16(argv[i + 1], &chip) != 0)
				return 2;
		} else {
			return 2;
		}
	}
	if (!fw_path || !gold_path)
		return 2;

	fw_buf = pr_read_file(fw_path, &fw_len);
	gold_buf = pr_read_file(gold_path, &gold_len);
	drv = (struct nnp_driver *)calloc(1U, sizeof(*drv));
	gold = (struct nnp_probe_suite *)calloc(1U, sizeof(*gold));
	obs = (struct nnp_probe_suite *)calloc(1U, sizeof(*obs));
	rep = (struct nnp_probe_eval_report *)calloc(1U, sizeof(*rep));
	if (!fw_buf || !gold_buf || !drv || !gold || !obs || !rep) {
		fprintf(stderr, "error: failed to load probe inputs\n");
		goto out;
	}

	rc = nnp_probe_audit_firmware_and_golden(
		fw_buf, fw_len, (const char *)gold_buf, gold_len,
		chip, drv, gold);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] probe firmware / golden SHA-256 audit failed (%d)\n",
			rc);
		goto out;
	}

	if (load_rel) {
		rc = pr_trigger_debugfs_load(dbg_dir, load_rel);
		if (rc != 0) {
			fprintf(stderr, "[FAIL] debugfs load_probe_fw '%s' failed (%d)\n",
				load_rel, rc);
			goto out;
		}
	}

	if (!obs_path) {
		size_t dlen = strlen(dbg_dir);

		def_obs_path = (char *)malloc(dlen + 32U);
		if (!def_obs_path)
			goto out;
		snprintf(def_obs_path, dlen + 32U, "%s/probe_results.json",
			 dbg_dir);
		obs_path = def_obs_path;
	}

	obs_buf = pr_read_file(obs_path, &obs_len);
	if (!obs_buf) {
		fprintf(stderr, "error: cannot read observed probe telemetry '%s'\n",
			obs_path);
		goto out;
	}
	rc = nnp_probe_parse_suite_json((const char *)obs_buf, obs_len, obs);
	if (rc != 0) {
		fprintf(stderr, "error: malformed observed probe JSON (%d)\n", rc);
		goto out;
	}

	rc = nnp_probe_compare_suite(gold, obs, rep);
	pr_print_eval_report(gold, rep);
	exit_code = (rc == 0) ? 0 : 1;

out:
	free(def_obs_path);
	free(rep);
	free(obs);
	free(gold);
	free(drv);
	free(obs_buf);
	free(gold_buf);
	free(fw_buf);
	return exit_code;
}

static __attribute__((__noinline__)) int
cmd_run_fixture_sim(int argc, char **argv)
{
	const char *out_json_path = NULL;
	struct nnp_driver *drv = NULL;
	struct nnp_probe_workspace *ws = NULL;
	struct nnp_probe_suite *gold = NULL, *obs = NULL;
	struct nnp_probe_eval_report *rep = NULL;
	struct nnp_hw_ops ops;
	uint8_t *fw_buf = NULL, *gold_buf = NULL;
	char *jbuf = NULL;
	size_t fw_len = 0U, gold_len = 0U, jlen = 0U;
	uint16_t chip = 0U;
	int i, rc, exit_code = 1;

	if (argc < 2 || ((argc - 2) & 1) != 0) {
		fprintf(stderr,
			"usage: nnp-probe-runner run-fixture-sim <nnp-probe-v2.bin> <golden.json> [--out <obs.json>] [--chip 0x9133|0x9132]\n");
		return 2;
	}
	for (i = 2; i + 1 < argc; i += 2) {
		if (strcmp(argv[i], "--out") == 0)
			out_json_path = argv[i + 1];
		else if (strcmp(argv[i], "--chip") == 0) {
			if (pr_parse_chip_u16(argv[i + 1], &chip) != 0)
				return 2;
		} else {
			return 2;
		}
	}

	fw_buf = pr_read_file(argv[0], &fw_len);
	gold_buf = pr_read_file(argv[1], &gold_len);
	drv = (struct nnp_driver *)calloc(1U, sizeof(*drv));
	ws = (struct nnp_probe_workspace *)calloc(1U, sizeof(*ws));
	gold = (struct nnp_probe_suite *)calloc(1U, sizeof(*gold));
	obs = (struct nnp_probe_suite *)calloc(1U, sizeof(*obs));
	rep = (struct nnp_probe_eval_report *)calloc(1U, sizeof(*rep));
	jbuf = (char *)malloc(16384U);
	if (!fw_buf || !gold_buf || !drv || !ws || !gold || !obs || !rep || !jbuf)
		goto out;

	rc = nnp_probe_audit_firmware_and_golden(
		fw_buf, fw_len, (const char *)gold_buf, gold_len,
		chip, drv, gold);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] cryptographic audit failed (%d)\n", rc);
		goto out;
	}

	memset(&ops, 0, sizeof(ops));
	rc = nnp_drv_init(drv, drv->manifest.hdr.chip_id, &ops, NULL);
	if (rc == 0)
		rc = nnp_drv_load_firmware(drv, fw_buf, fw_len, true);
	if (rc == 0)
		rc = nnp_probe_install_fixture(drv, ws);
	if (rc == 0)
		rc = nnp_probe_execute_suite(drv, fw_buf, fw_len, ws, NULL,
						jbuf, 16384U, &jlen);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] fixture execute failed (%d)\n", rc);
		goto out;
	}
	if (out_json_path && pr_write_file(out_json_path, jbuf, jlen) != 0) {
		fprintf(stderr, "error: cannot write '%s'\n", out_json_path);
		goto out;
	}
	rc = nnp_probe_parse_suite_json(jbuf, jlen, obs);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] produced JSON parse failed (%d)\n", rc);
		goto out;
	}
	rc = nnp_probe_compare_suite(gold, obs, rep);
	pr_print_eval_report(gold, rep);
	exit_code = (rc == 0) ? 0 : 1;

out:
	free(jbuf);
	free(rep);
	free(obs);
	free(gold);
	free(ws);
	free(drv);
	free(gold_buf);
	free(fw_buf);
	return exit_code;
}

static __attribute__((__noinline__)) int
pr_append_dbg_file(FILE *out_fp, const char *dbg_dir, const char *leaf,
		   bool optional_quiet)
{
	char *path_buf, *io_buf;
	size_t dlen = strlen(dbg_dir), n;
	FILE *in_fp;

	path_buf = (char *)malloc(dlen + strlen(leaf) + 8U);
	io_buf = (char *)malloc(1024U);
	if (!path_buf || !io_buf) {
		free(io_buf);
		free(path_buf);
		return -ENOMEM;
	}
	snprintf(path_buf, dlen + strlen(leaf) + 8U, "%s/%s", dbg_dir, leaf);
	in_fp = fopen(path_buf, "rb");
	if (!in_fp) {
		if (!optional_quiet)
			fprintf(out_fp, "=== [%s] ===\n<unavailable: %s>\n",
				leaf, path_buf);
		free(io_buf);
		free(path_buf);
		return -ENOENT;
	}
	fprintf(out_fp, "=== [%s] ===\n", leaf);
	while ((n = fread(io_buf, 1U, 1024U, in_fp)) > 0U)
		(void)fwrite(io_buf, 1U, n, out_fp);
	fclose(in_fp);
	free(io_buf);
	free(path_buf);
	return 0;
}

static __attribute__((__noinline__)) int cmd_dump_diag(int argc, char **argv)
{
	const char *dbg_dir = NNP_DEFAULT_DBG_DIR;
	const char *out_path = NULL;
	FILE *out_fp = stdout;
	int i, ok_cnt = 0, wr_err = 0;

	if ((argc & 1) != 0) {
		fprintf(stderr,
			"usage: nnp-probe-runner dump-diag [--debugfs-dir <dir>] [--out <snapshot.txt>]\n");
		return 2;
	}
	for (i = 0; i + 1 < argc; i += 2) {
		if (strcmp(argv[i], "--debugfs-dir") == 0)
			dbg_dir = argv[i + 1];
		else if (strcmp(argv[i], "--out") == 0)
			out_path = argv[i + 1];
		else
			return 2;
	}

	if (out_path) {
		out_fp = fopen(out_path, "wb");
		if (!out_fp) {
			fprintf(stderr, "error: cannot open '%s'\n", out_path);
			return 1;
		}
	}

	if (pr_append_dbg_file(out_fp, dbg_dir, "status", false) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "tables", false) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "hw_snapshot", false) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "me_stats", true) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "ft_stats", true) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "probe_hw_diag", true) == 0)
		ok_cnt++;
	if (pr_append_dbg_file(out_fp, dbg_dir, "probe_results.json", true) == 0)
		ok_cnt++;

	if (out_path) {
		wr_err = (fflush(out_fp) != 0 || ferror(out_fp) != 0) ? 1 : 0;
		if (fclose(out_fp) != 0 || wr_err != 0)
			return 1;
	}
	return (ok_cnt > 0) ? 0 : 1;
}

static __attribute__((__noinline__)) int
cmd_emit_sample_probe(int argc, char **argv)
{
	uint16_t chip = 0U;
	char *gbuf = NULL;
	uint8_t *fw_buf = NULL;
	size_t glen = 0U, fw_len = 0U;
	int rc = 1;

	if (argc != 3 || pr_parse_chip_u16(argv[0], &chip) != 0) {
		fprintf(stderr,
			"usage: nnp-probe-runner emit-sample-probe <zx279133|zx279132> <out-fw.bin> <out-golden.json>\n");
		return 2;
	}

	gbuf = (char *)malloc(8192U);
	if (!gbuf)
		return 1;
	if (nnp_probe_format_canonical_golden_json(chip, gbuf, 8192U,
						      &glen) != 0)
		goto out;
	fw_buf = nnp_probe_build_synthetic_fw(chip, gbuf, glen, 8U, &fw_len);
	if (!fw_buf)
		goto out;

	if (pr_write_file(argv[1], fw_buf, fw_len) != 0 ||
	    pr_write_file(argv[2], gbuf, glen) != 0)
		goto out;

	printf("[PASS] emitted sample probe chip=0x%04x fw=%s (%zu B) golden=%s (%zu B)\n",
	       chip, argv[1], fw_len, argv[2], glen);
	rc = 0;

out:
	free(fw_buf);
	free(gbuf);
	return rc;
}

static __attribute__((__noinline__)) int
selftest_one_chip(uint16_t chip_id)
{
	char *gbuf = NULL;
	uint8_t *fw_buf = NULL;
	struct nnp_driver *drv = NULL;
	struct nnp_probe_workspace *ws = NULL;
	struct nnp_probe_suite *gold = NULL, *obs = NULL;
	struct nnp_probe_eval_report *rep = NULL;
	struct nnp_hw_ops ops;
	size_t glen = 0U, fw_len = 0U;
	int rc = -ENOMEM;

	gbuf = (char *)malloc(8192U);
	drv = (struct nnp_driver *)calloc(1U, sizeof(*drv));
	ws = (struct nnp_probe_workspace *)calloc(1U, sizeof(*ws));
	gold = (struct nnp_probe_suite *)calloc(1U, sizeof(*gold));
	obs = (struct nnp_probe_suite *)calloc(1U, sizeof(*obs));
	rep = (struct nnp_probe_eval_report *)calloc(1U, sizeof(*rep));
	if (!gbuf || !drv || !ws || !gold || !obs || !rep)
		goto out;

	rc = nnp_probe_format_canonical_golden_json(chip_id, gbuf, 8192U,
						       &glen);
	if (rc != 0)
		goto out;
	fw_buf = nnp_probe_build_synthetic_fw(chip_id, gbuf, glen, 8U,
						 &fw_len);
	if (!fw_buf) {
		rc = -ENOMEM;
		goto out;
	}

	/* 1. Positive cryptographic + 8-probe golden match */
	rc = nnp_probe_audit_firmware_and_golden(fw_buf, fw_len, gbuf, glen,
						    chip_id, drv, gold);
	if (rc != 0)
		goto out;
	*obs = *gold;
	rc = nnp_probe_compare_suite(gold, obs, rep);
	if (rc != 0 || !rep->all_passed || rep->passed_probes != 8U) {
		rc = -EFAULT;
		goto out;
	}

	/* 1b. Live C11 GF(2) bucket saturation & table fixture verification */
	memset(&ops, 0, sizeof(ops));
	rc = nnp_drv_init(drv, chip_id, &ops, NULL);
	if (rc == 0)
		rc = nnp_drv_load_firmware(drv, fw_buf, fw_len, true);
	if (rc == 0)
		rc = nnp_probe_install_fixture(drv, ws);
	if (rc != 0 || !ws->bucket_saturation_enospc_ok ||
	    ws->bucket_ways_installed !=
	    (chip_id == NNP_CHIP_ZX279132 ? 16U : 20U)) {
		rc = -EFAULT;
		goto out;
	}

	/* 2. Negative: 1-byte tamper in golden JSON MUST fail with `-EBADMSG` */
	gbuf[glen - 4U] ^= 1;
	if (nnp_probe_audit_firmware_and_golden(fw_buf, fw_len, gbuf, glen,
						   chip_id, drv, gold) !=
	    -EBADMSG) {
		rc = -EPROTO;
		goto out;
	}
	gbuf[glen - 4U] ^= 1;

	/* 3. Negative: BMU leak (`bmu_free_delta = -1`) MUST fail PROBE-07 */
	*obs = *gold;
	obs->cases[6].bmu_free_delta = -1;
	if (nnp_probe_compare_suite(gold, obs, rep) == 0 ||
	    (rep->items[6].fail_mask & NNP_PFAIL_BMU_LEAK) == 0U) {
		rc = -EPROTO;
		goto out;
	}

	/* 4. Negative: PON `<64B` runt (`pon_runt_tx_140 = 1`) MUST fail PROBE-04 */
	*obs = *gold;
	obs->cases[3].pon_runt_tx_140 = 1U;
	if (nnp_probe_compare_suite(gold, obs, rep) == 0 ||
	    (rep->items[3].fail_mask & NNP_PFAIL_PON_RUNT_140) == 0U) {
		rc = -EPROTO;
		goto out;
	}

	/* 5. Negative: SDT0 `word1..3` clobber (`0`) & runtime IRAM write (`1`) MUST fail PROBE-02 */
	*obs = *gold;
	obs->cases[1].sdt0_word1_3_preserved = 0U;
	obs->cases[1].iram_writes_runtime = 1U;
	if (nnp_probe_compare_suite(gold, obs, rep) == 0 ||
	    (rep->items[1].fail_mask &
	     (NNP_PFAIL_SDT0_CLOBBER | NNP_PFAIL_RUNTIME_IRAM_WRITE)) !=
	    (NNP_PFAIL_SDT0_CLOBBER | NNP_PFAIL_RUNTIME_IRAM_WRITE)) {
		rc = -EPROTO;
		goto out;
	}

	rc = 0;

out:
	free(rep);
	free(obs);
	free(gold);
	free(ws);
	free(drv);
	free(fw_buf);
	free(gbuf);
	return rc;
}

static __attribute__((__noinline__)) int cmd_selftest(void)
{
	int rc;

	rc = selftest_one_chip(NNP_CHIP_ZX279133);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] nnp-probe-runner --selftest (0x9133) rc=%d\n",
			rc);
		return 1;
	}
	rc = selftest_one_chip(NNP_CHIP_ZX279132);
	if (rc != 0) {
		fprintf(stderr, "[FAIL] nnp-probe-runner --selftest (0x9132) rc=%d\n",
			rc);
		return 1;
	}
	printf("[PASS] nnp-probe-runner --selftest (ZX279133 20-way + ZX279132 16-way PROBE-01..08 + 0x0303 SHA-256 lock + BMU/runt/SDT0 fault rejections)\n");
	return 0;
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr,
			"usage: nnp-probe-runner <verify-probe-fw|run-probes|run-fixture-sim|dump-diag|emit-sample-probe|--selftest> ...\n");
		return 2;
	}
	if (strcmp(argv[1], "--selftest") == 0)
		return (argc == 2) ? cmd_selftest() : 2;
	if (strcmp(argv[1], "verify-probe-fw") == 0)
		return cmd_verify_probe_fw(argc - 2, argv + 2);
	if (strcmp(argv[1], "run-probes") == 0)
		return cmd_run_probes(argc - 2, argv + 2);
	if (strcmp(argv[1], "run-fixture-sim") == 0)
		return cmd_run_fixture_sim(argc - 2, argv + 2);
	if (strcmp(argv[1], "dump-diag") == 0)
		return cmd_dump_diag(argc - 2, argv + 2);
	if (strcmp(argv[1], "emit-sample-probe") == 0)
		return cmd_emit_sample_probe(argc - 2, argv + 2);

	fprintf(stderr, "error: unknown subcommand '%s'\n", argv[1]);
	return 2;
}
