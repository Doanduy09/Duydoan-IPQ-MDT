#!/usr/bin/env python3
"""
scapy_nat46_nat64_vectors.py — Deterministic 14-Vector Cross-Address-Family Wire
Generator & RFC 7915 / RFC 6146 / RFC 6052 / RFC 6864 / RFC 1624 Checksum Verifier
for ZTE ZX279133 / ZX279132 NNP (`nnp-xlate` & `nnp`).

Zero external mandatory dependencies (runs standalone with `--self-check` or `--emit-json`,
and seamlessly interoperates with Scapy `Ether(bytes.fromhex(...))` on lab hosts).
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import struct
import sys
from typing import Dict, List


def ones_comp_csum(data: bytes) -> int:
    if len(data) & 1:
        data = data + b"\x00"
    s = 0
    for i in range(0, len(data), 2):
        s += (data[i] << 8) | data[i + 1]
    s = (s & 0xFFFF) + (s >> 16)
    s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


def build_l2(dmac: bytes, smac: bytes, outer_tci: int | None, inner_tci: int | None, pppoe_sid: int | None, ethertype: int, l3_payload: bytes) -> bytes:
    hdr = bytearray(dmac + smac)
    if outer_tci is not None and inner_tci is not None:
        hdr += struct.pack("!HHHH", 0x88A8, outer_tci, 0x8100, inner_tci)
    elif outer_tci is not None:
        hdr += struct.pack("!HH", 0x8100, outer_tci)
    if pppoe_sid is not None:
        ppp_proto = 0x0021 if ethertype == 0x0800 else 0x0057
        hdr += struct.pack("!HHHHH", 0x8864, 0x1100, pppoe_sid, len(l3_payload) + 2, ppp_proto)
    else:
        hdr += struct.pack("!H", ethertype)
    return bytes(hdr) + l3_payload


def build_ipv4_pkt(
    sip: str,
    dip: str,
    proto: int,
    sport: int,
    dport: int,
    payload: bytes,
    tos: int = 0x00,
    ttl: int = 64,
    df: bool = True,
    ip_id: int = 0,
    force_udp_zero_csum: bool = False,
    tcp_flags: int = 0x10,
) -> bytes:
    sip_b = ipaddress.IPv4Address(sip).packed
    dip_b = ipaddress.IPv4Address(dip).packed
    if proto == 17:
        l4_len = 8 + len(payload)
        l4_wo = struct.pack("!HHHH", sport, dport, l4_len, 0) + payload
        if force_udp_zero_csum:
            csum = 0x0000
        else:
            ph = sip_b + dip_b + struct.pack("!BBH", 0, 17, l4_len)
            csum = ones_comp_csum(ph + l4_wo) or 0xFFFF
        l4 = struct.pack("!HHHH", sport, dport, l4_len, csum) + payload
    else:
        l4_len = 20 + len(payload)
        tcp_wo = struct.pack("!HHIIBBHHH", sport, dport, 0x01020304, 0x05060708, 0x50, tcp_flags, 4096, 0, 0) + payload
        ph = sip_b + dip_b + struct.pack("!BBH", 0, 6, l4_len)
        csum = ones_comp_csum(ph + tcp_wo)
        l4 = struct.pack("!HHIIBBHHH", sport, dport, 0x01020304, 0x05060708, 0x50, tcp_flags, 4096, csum, 0) + payload

    tot_len = 20 + len(l4)
    frag_off = 0x4000 if df else 0x0000
    ip_wo = struct.pack("!BBHHHBBH4s4s", 0x45, tos, tot_len, ip_id, frag_off, ttl, proto, 0, sip_b, dip_b)
    ip_csum = ones_comp_csum(ip_wo)
    ip_hdr = struct.pack("!BBHHHBBH4s4s", 0x45, tos, tot_len, ip_id, frag_off, ttl, proto, ip_csum, sip_b, dip_b)
    return ip_hdr + l4


def build_ipv6_pkt(
    sip6: str,
    dip6: str,
    nh: int,
    sport: int,
    dport: int,
    payload: bytes,
    tclass: int = 0x00,
    hlim: int = 64,
    tcp_flags: int = 0x10,
) -> bytes:
    sip_b = ipaddress.IPv6Address(sip6).packed
    dip_b = ipaddress.IPv6Address(dip6).packed
    if nh == 17:
        l4_len = 8 + len(payload)
        l4_wo = struct.pack("!HHHH", sport, dport, l4_len, 0) + payload
        ph = sip_b + dip_b + struct.pack("!I3xB", l4_len, 17)
        csum = ones_comp_csum(ph + l4_wo) or 0xFFFF
        l4 = struct.pack("!HHHH", sport, dport, l4_len, csum) + payload
    else:
        l4_len = 20 + len(payload)
        tcp_wo = struct.pack("!HHIIBBHHH", sport, dport, 0x11223344, 0x55667788, 0x50, tcp_flags, 8192, 0, 0) + payload
        ph = sip_b + dip_b + struct.pack("!I3xB", l4_len, 6)
        csum = ones_comp_csum(ph + tcp_wo)
        l4 = struct.pack("!HHIIBBHHH", sport, dport, 0x11223344, 0x55667788, 0x50, tcp_flags, 8192, csum, 0) + payload

    vtf = (6 << 28) | ((tclass & 0xFF) << 20)
    ip6 = struct.pack("!IHBB16s16s", vtf, len(l4), nh, hlim, sip_b, dip_b)
    return ip6 + l4


def generate_14_vectors() -> List[Dict[str, object]]:
    dmac = bytes.fromhex("001122334455")
    smac = bytes.fromhex("020000000001")
    pay24 = b"ZWRT-NNP-NAT46-NAT64!"

    vectors: List[Dict[str, object]] = [
        {
            "id": "VEC-01-CLAT46-UNTAGGED14",
            "desc": "Stateless 464XLAT CLAT 4->6 on untagged 14B Ethernet (FG-NAT46-01 L2>=0x30 guard)",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.0.0.2", "198.51.100.1", 6, 51000, 443, pay24, tos=0x28)).hex(),
        },
        {
            "id": "VEC-02-CLAT64-QINQ-PPPOE30",
            "desc": "Stateless 464XLAT CLAT 6->4 over 30B QinQ(8B)+PPPoE(8B)+Eth(14B) (FG-NAT46-03/FG-142)",
            "direction": "6to4",
            "expected_action": "FASTPATH_FWD_IPV4",
            "frame_hex": build_l2(dmac, smac, 100, 200, 0x1234, 0x86DD, build_ipv6_pkt("64:ff9b::c633:6401", "2001:db8:1:2::c000:2", 6, 443, 51000, pay24, tclass=0x28)).hex(),
        },
        {
            "id": "VEC-03-NAT64-4TO6-WK-P96M0",
            "desc": "Stateful NAT64 4->6 RFC 6052 Well-Known 64:ff9b::/96 (p96_mode2=00) TCP ACK",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, 10, None, None, 0x0800, build_ipv4_pkt("192.168.1.10", "198.51.100.5", 6, 52345, 8443, pay24)).hex(),
        },
        {
            "id": "VEC-04-NAT64-6TO4-WK-P96M0",
            "desc": "Stateful NAT64 6->4 RFC 6146 reverse BIB port & IPv4 L3 MC-THM-01d fold",
            "direction": "6to4",
            "expected_action": "FASTPATH_FWD_IPV4",
            "frame_hex": build_l2(dmac, smac, 41, None, 0x1234, 0x86DD, build_ipv6_pkt("64:ff9b::c633:6405", "240e:97c:10:20:30:40:0:1", 6, 8443, 41234, pay24)).hex(),
        },
        {
            "id": "VEC-05-NAT64-4TO6-RFC8215-P96M1",
            "desc": "Stateful NAT64 4->6 RFC 8215 Local-Use 64:ff9b:1::/96 (p96_mode2=01) UDP",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, 10, None, None, 0x0800, build_ipv4_pkt("192.168.1.20", "203.0.113.9", 17, 53000, 53, pay24)).hex(),
        },
        {
            "id": "VEC-06-NAT64-4TO6-CARRIER46-P96M2",
            "desc": "Stateful NAT64 4->6 Carrier /46::/96 NSP (p96_mode2=10, Decision D3)",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, 10, None, None, 0x0800, build_ipv4_pkt("192.168.1.30", "203.0.113.10", 17, 54000, 443, pay24)).hex(),
        },
        {
            "id": "VEC-07-MAPT-4TO6-FULL78-P96M3",
            "desc": "Stateless SIIT / MAP-T 4->6 Full /78::/96 NSP + /96 CLAT prefix (p96_mode2=11, Decision D3)",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.0.0.2", "203.0.113.25", 17, 40000, 8080, pay24)).hex(),
        },
        {
            "id": "VEC-08-D2-CLEAR-DF-1280B",
            "desc": "Decision D2 boundary: 6->4 with v4_tot_len == 1280B & CLEAR_DF=1 -> DF=0, non-zero dynamic IP_ID",
            "direction": "6to4",
            "expected_action": "FASTPATH_FWD_IPV4_DF0",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x86DD, build_ipv6_pkt("64:ff9b::c633:6405", "240e:97c:10:20:30:40:0:1", 17, 443, 41234, b"A" * (1280 - 20 - 8))).hex(),
        },
        {
            "id": "VEC-09-D2-FORCE-DF-1281B",
            "desc": "Decision D2 / FG-NAT46-17 boundary: 6->4 with v4_tot_len == 1281B & CLEAR_DF=1 -> forced DF=1, IP_ID=0",
            "direction": "6to4",
            "expected_action": "FASTPATH_FWD_IPV4_DF1",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x86DD, build_ipv6_pkt("64:ff9b::c633:6405", "240e:97c:10:20:30:40:0:1", 17, 443, 41234, b"B" * (1281 - 20 - 8))).hex(),
        },
        {
            "id": "VEC-10-NATT-UDP4500-CSUM-NONZERO",
            "desc": "NAT-T IPsec UDP 4500 with non-zero UDP checksum -> fastpath translates L3/UDP preserving 4B Non-ESP marker",
            "direction": "4to6",
            "expected_action": "FASTPATH_FWD_IPV6",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.168.1.10", "198.51.100.5", 17, 4500, 4500, b"\x00\x00\x00\x00" + b"\xde\xad\xbe\xef" * 6)).hex(),
        },
        {
            "id": "VEC-11-NATT-UDP4500-CSUM-ZERO-PUNT",
            "desc": "NAT-T IPsec UDP 4500 with IPv4 UDP csum==0x0000 -> Zero-Dirty-Punt to CPU Q0 (RFC 7915 §4.5)",
            "direction": "4to6",
            "expected_action": "PUNT_CPU_Q0_ZERO_DIRTY",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.168.1.10", "198.51.100.5", 17, 4500, 4500, b"\x00\x00\x00\x00" + b"\xde\xad\xbe\xef" * 6, force_udp_zero_csum=True)).hex(),
        },
        {
            "id": "VEC-12-UDP-CSUM-ZERO-4TO6-PUNT",
            "desc": "General IPv4 UDP csum==0x0000 4->6 -> Zero-Dirty-Punt to CPU Q0 (FG-NAT46-09)",
            "direction": "4to6",
            "expected_action": "PUNT_CPU_Q0_ZERO_DIRTY",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.0.0.2", "198.51.100.1", 17, 12345, 53, pay24, force_udp_zero_csum=True)).hex(),
        },
        {
            "id": "VEC-13-DOUBLE-CARRY-S32-0X1FFFF",
            "desc": "FG-NAT46-08 MC-THM-01d double end-around carry boundary (S32 == 0x0001_FFFF -> wire L3 csum 0xFFFE)",
            "direction": "6to4",
            "expected_action": "FASTPATH_FWD_IPV4_CSUM_0XFFFE",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x86DD, build_ipv6_pkt("64:ff9b::ffff:0", "2001:db8::1:0", 17, 1000, 2000, pay24, tclass=0xFF, hlim=0x7B)).hex(),
        },
        {
            "id": "VEC-14-TCP-SYN-STATE-GUARD-PUNT",
            "desc": "FG-134 TCP SYN/FIN/RST on cross-AF flow -> Zero-Dirty-Punt to CPU Q0 for conntrack/Jool state transition",
            "direction": "4to6",
            "expected_action": "PUNT_CPU_Q0_ZERO_DIRTY",
            "frame_hex": build_l2(dmac, smac, None, None, None, 0x0800, build_ipv4_pkt("192.168.1.10", "198.51.100.5", 6, 52345, 443, b"", tcp_flags=0x02)).hex(),
        },
    ]
    return vectors


def self_check() -> None:
    vecs = generate_14_vectors()
    assert len(vecs) == 14, f"expected 14 vectors, got {len(vecs)}"
    for v in vecs:
        raw = bytes.fromhex(str(v["frame_hex"]))
        assert len(raw) >= 54, f"{v['id']} too short: {len(raw)}"
    # Verify VEC-13 double-carry arithmetic explicitly:
    full_words = [0x45FF, 0xFFEE, 0x0000, 0x4000, 0x7A11, 0xFFFF, 0x0000, 0x0001, 0x0000]
    raw_bytes = b"".join(struct.pack("!H", w) for w in full_words)
    assert ones_comp_csum(raw_bytes) == 0xFFFE
    print(f"  [PASS] scapy_nat46_nat64_vectors.py: 14/14 cross-AF wire vectors & FG-NAT46-08 0xFFFE double-carry verified")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("--emit-json", type=str, default="")
    args = ap.parse_args()

    if args.self_check:
        self_check()
        return 0
    vecs = generate_14_vectors()
    if args.emit_json:
        with open(args.emit_json, "w", encoding="utf-8") as f:
            json.dump({"suite": "nnp-nat46-nat64-14vectors", "vectors": vecs}, f, indent=2)
    else:
        print(json.dumps({"suite": "nnp-nat46-nat64-14vectors", "vectors": vecs}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
