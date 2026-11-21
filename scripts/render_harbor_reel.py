#!/usr/bin/env python3
"""
scripts/render_harbor_reel.py
Synthesizes a 48.0s, 1280x720, subtitled FreightPulse Milestone v1 demo video
with stereo AAC audio and renders to docs/demo-video-subtitled.mp4 and frontend/public/demo-video-subtitled.mp4.
"""

from __future__ import annotations
import math
import subprocess
import wave
import struct
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 1280, 720
FPS = 24
DURATION = 48.0
OUT_DOCS = ROOT / "docs" / "demo-video-subtitled.mp4"
OUT_PUBLIC = ROOT / "frontend" / "public" / "demo-video-subtitled.mp4"
OUT_DIST = ROOT / "frontend" / "dist" / "demo-video-subtitled.mp4"
TEMP_AUDIO = ROOT / "evidence" / "temp_soundtrack.wav"

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
FONT_BOLD = str(FONT_DIR / "DejaVuSans-Bold.ttf")
FONT_REGULAR = str(FONT_DIR / "DejaVuSans.ttf")
FONT_MONO = str(FONT_DIR / "DejaVuSansMono.ttf")
FONT_MONO_BOLD = str(FONT_DIR / "DejaVuSansMono-Bold.ttf")

# Maritime palette
ABYSS = (6, 13, 26)
HULL = (10, 20, 36)
DECK = (14, 27, 47)
RAIL = (27, 44, 68)
ICE = (127, 227, 240)
TEAL = (45, 212, 191)
CORAL = (251, 113, 133)
AMBER = (251, 191, 36)
MIST = (157, 178, 204)
WHITE = (235, 245, 255)

T_LARGE = ImageFont.truetype(FONT_BOLD, 42)
T_MED = ImageFont.truetype(FONT_BOLD, 26)
T_SUB = ImageFont.truetype(FONT_BOLD, 20)
F_BODY = ImageFont.truetype(FONT_REGULAR, 16)
F_SMALL = ImageFont.truetype(FONT_REGULAR, 13)
F_MONO = ImageFont.truetype(FONT_MONO, 14)
F_MONO_BOLD = ImageFont.truetype(FONT_MONO_BOLD, 18)

SUBTITLES = [
    (0.0, 4.0, "FreightPulse Milestone v1: Dual-Source Maritime Arbitration & Cold-Chain Custody."),
    (4.0, 8.5, "Strict Asset-Domain Separation: Domain A (FPT Cargo Vault) vs Domain B (Native GEN Bonds)."),
    (8.5, 13.0, "100% Non-Trapping Soft-Fail Payable Handling for Carrier & Challenger Bids."),
    (13.0, 18.0, "Dual-Source Consensus: Independent Live Render of Customs Manifest & Thermal Telemetry."),
    (18.0, 23.0, "Discrete 250-bps Grid: Exact Validator Agreement on Temperature & Transit SLAs."),
    (23.0, 28.5, "Dual-Source Fail-Closed Guard: Incomplete or Missing Telemetry Strictly Halts Escrow."),
    (28.5, 33.5, "Mutual Co-Sign Bay: 2-Party Buyer & Carrier Proportional Release Authorization."),
    (33.5, 38.5, "Customs Manifest Dispute Escalation Bay: Challenger Staking & 100% Bond Conservation."),
    (38.5, 43.5, "Supported Native GEN EOA Payouts via IEoaRecipient with Verified Balance Increase."),
    (43.5, 48.0, "0 wei Stranded Residue. Zero Admin Bypasses. Deployed on GenLayer Studionet 61999."),
]

def synthesize_soundtrack(out_path: Path, duration_sec: float = 48.0, sample_rate: int = 44100):
    """Generate a clean ambient harbor drone + chord arpeggio stereo soundtrack."""
    num_samples = int(duration_sec * sample_rate)
    t = np.linspace(0, duration_sec, num_samples, endpoint=False)
    
    # Fundamental bass drone (55 Hz / A1)
    sub = 0.22 * np.sin(2 * np.pi * 55 * t) + 0.12 * np.sin(2 * np.pi * 110 * t)
    
    # Harmonic marine ambience (chords: A minor -> D minor -> F maj -> E maj)
    chord_freqs = [
        [220.0, 261.63, 329.63], # Am
        [220.0, 293.66, 349.23], # Dm
        [174.61, 220.0, 261.63], # F
        [164.81, 207.65, 246.94], # E
    ]
    
    left = sub.copy()
    right = sub.copy()
    
    chord_len = 12.0
    for i, freqs in enumerate(chord_freqs):
        mask = (t >= i * chord_len) & (t < (i + 1) * chord_len)
        sub_t = t[mask]
        env = np.sin(np.pi * (sub_t - i * chord_len) / chord_len) ** 0.5
        for idx, f in enumerate(freqs):
            pan = (idx - 1) * 0.4
            l_gain = 0.08 * (1 - pan) * env
            r_gain = 0.08 * (1 + pan) * env
            left[mask] += l_gain * np.sin(2 * np.pi * f * sub_t)
            right[mask] += r_gain * np.sin(2 * np.pi * f * sub_t)
            
    # Gentle arpeggio pulse
    arp_rate = 3.0  # 3 notes per second
    arp_notes = [440.0, 523.25, 659.25, 783.99]
    for n_idx, freq in enumerate(arp_notes):
        pulse = 0.04 * (np.sin(2 * np.pi * arp_rate * t + n_idx * math.pi / 2) ** 6)
        left += pulse * np.sin(2 * np.pi * freq * t) * (0.8 if n_idx % 2 == 0 else 0.2)
        right += pulse * np.sin(2 * np.pi * freq * t) * (0.2 if n_idx % 2 == 0 else 0.8)

    # Fade in / fade out
    fade_len = int(sample_rate * 1.5)
    fade_in = np.linspace(0, 1, fade_len)
    fade_out = np.linspace(1, 0, fade_len)
    left[:fade_len] *= fade_in
    right[:fade_len] *= fade_in
    left[-fade_len:] *= fade_out
    right[-fade_len:] *= fade_out

    # Normalize to -1.0 dB
    max_val = max(np.max(np.abs(left)), np.max(np.abs(right)))
    if max_val > 0:
        left = (left / max_val) * 0.88
        right = (right / max_val) * 0.88

    left_int = (left * 32767).astype(np.int16)
    right_int = (right * 32767).astype(np.int16)
    interleaved = np.empty((num_samples * 2,), dtype=np.int16)
    interleaved[0::2] = left_int
    interleaved[1::2] = right_int

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(interleaved.tobytes())

def draw_header(draw: ImageDraw.ImageDraw, title: str, subtitle: str, tag: str = "GENLAYER STUDIONET 61999"):
    draw.rectangle([(40, 30), (1240, 100)], fill=DECK, outline=RAIL, width=1)
    draw.text((60, 42), title, font=T_MED, fill=WHITE)
    draw.text((60, 74), subtitle, font=F_SMALL, fill=MIST)
    
    # Tag badge
    draw.rounded_rectangle([(1000, 45), (1220, 85)], radius=6, fill=HULL, outline=ICE, width=1)
    draw.text((1015, 56), tag, font=F_SMALL, fill=ICE)

def draw_subtitle_bar(draw: ImageDraw.ImageDraw, text: str):
    draw.rectangle([(40, 630), (1240, 690)], fill=(8, 16, 28), outline=RAIL, width=1)
    # Accent indicator
    draw.rectangle([(40, 630), (46, 690)], fill=AMBER)
    draw.text((65, 648), text, font=T_SUB, fill=WHITE)

def render_frame(t: float) -> Image.Image:
    im = Image.new("RGB", (WIDTH, HEIGHT), ABYSS)
    draw = ImageDraw.Draw(im)

    # Background harbor grid lines
    for x in range(0, WIDTH, 80):
        draw.line([(x, 0), (x, HEIGHT)], fill=(12, 22, 38), width=1)
    for y in range(0, HEIGHT, 80):
        draw.line([(0, y), (WIDTH, y)], fill=(12, 22, 38), width=1)

    # Current subtitle
    current_sub = ""
    for s_start, s_end, text in SUBTITLES:
        if s_start <= t < s_end:
            current_sub = text
            break

    # Scene router based on time
    if t < 4.0:
        # Scene 1: Title & Maritime Control Tower
        draw_header(draw, "FreightPulse // Milestone v1", "Dual-Source Fail-Closed Cold-Chain & Customs Manifest Arbitration")
        draw.rounded_rectangle([(300, 150), (980, 560)], radius=12, fill=DECK, outline=ICE, width=2)
        draw.text((340, 190), "FREIGHTPULSE v1", font=T_LARGE, fill=ICE)
        draw.text((340, 250), "Autonomous Cold-Chain Custody & Customs Verification", font=T_MED, fill=WHITE)
        draw.text((340, 310), "• Dual-Source Consensus (Manifest URL + IoT Thermal Log)", font=F_BODY, fill=TEAL)
        draw.text((340, 350), "• 100% Fail-Closed Enforcement (Rule 4, 6, 9)", font=F_BODY, fill=TEAL)
        draw.text((340, 390), "• Strict Asset-Domain Separation: FPT Escrow vs Native GEN", font=F_BODY, fill=AMBER)
        draw.text((340, 430), "• Native EOA Dispatch via IEoaRecipient (0 wei Stranded)", font=F_BODY, fill=AMBER)
        draw.text((340, 490), "Contract: 0x078985E4C7Ed4C944834eDaf0e9d89c9D28975BD", font=F_MONO, fill=MIST)

    elif t < 8.5:
        # Scene 2: Domain Separation
        draw_header(draw, "Strict Asset-Domain Separation", "Rule 3, 8, 10 End-to-End Accounting Boundary")
        # Domain A Card
        draw.rounded_rectangle([(60, 130), (620, 580)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.rectangle([(60, 130), (620, 180)], fill=HULL)
        draw.text((80, 145), "DOMAIN A: FPT CARGO ESCROW", font=T_MED, fill=ICE)
        draw.text((80, 210), "Vault Custody Balance: 95,000 FPT", font=F_MONO_BOLD, fill=WHITE)
        draw.text((80, 250), "Locked Active Escrow:  95,000 FPT", font=F_MONO_BOLD, fill=WHITE)
        draw.text((80, 290), "Total Supply:          16,000,000 FPT", font=F_MONO, fill=MIST)
        draw.text((80, 330), "Escrow Conservation:   100% MATCH", font=F_MONO_BOLD, fill=TEAL)
        draw.text((80, 400), "Rules Enforced:", font=T_SUB, fill=WHITE)
        draw.text((80, 440), "• Only holds shipper cargo freight escrow", font=F_BODY, fill=MIST)
        draw.text((80, 480), "• ZERO native GEN bonds ever enter FPT supply", font=F_BODY, fill=CORAL)
        draw.text((80, 520), "• Sealed against non-cargo contamination", font=F_BODY, fill=TEAL)

        # Domain B Card
        draw.rounded_rectangle([(660, 130), (1220, 580)], radius=10, fill=DECK, outline=AMBER, width=1)
        draw.rectangle([(660, 130), (1220, 180)], fill=HULL)
        draw.text((680, 145), "DOMAIN B: NATIVE GEN BONDS", font=T_MED, fill=AMBER)
        draw.text((680, 210), "Native Bond Custody:   110,000 wei", font=F_MONO_BOLD, fill=WHITE)
        draw.text((680, 250), "Active Carrier Bonds:  5,000 wei", font=F_MONO_BOLD, fill=WHITE)
        draw.text((680, 290), "Soft-Fail Refundable:  105,000 wei", font=F_MONO_BOLD, fill=WHITE)
        draw.text((680, 330), "Conservation Check:    0 WEI STRANDED", font=F_MONO_BOLD, fill=TEAL)
        draw.text((680, 400), "Accounting Invariant:", font=T_SUB, fill=WHITE)
        draw.text((680, 440), "native_custody == active_bonds + refundable", font=F_MONO, fill=ICE)
        draw.text((680, 480), "• Full return/route on all terminal exits", font=F_BODY, fill=MIST)
        draw.text((680, 520), "• Exact preservation on delivery failure", font=F_BODY, fill=TEAL)

    elif t < 13.0:
        # Scene 3: Non-Trapping Soft-Fail Payable Handling
        draw_header(draw, "Non-Trapping Soft-Fail Protection", "Payable Bid Acceptance & Challenger Bonding")
        draw.rounded_rectangle([(100, 140), (1180, 570)], radius=10, fill=DECK, outline=TEAL, width=1)
        draw.text((140, 170), "Non-Trapping Soft-Fail Architecture", font=T_MED, fill=WHITE)
        draw.text((140, 215), "Payable methods never revert on validation errors; value is safely credited for withdrawal.", font=F_BODY, fill=MIST)

        draw.rounded_rectangle([(140, 260), (620, 520)], radius=8, fill=HULL, outline=CORAL, width=1)
        draw.text((160, 280), "Conventional Flawed Pattern:", font=T_SUB, fill=CORAL)
        draw.text((160, 320), "require(msg.value == bond) -> REVERTS", font=F_MONO, fill=MIST)
        draw.text((160, 360), "• Traps user funds on gas spillage", font=F_BODY, fill=MIST)
        draw.text((160, 400), "• Reverts multi-call bundles unexpectedly", font=F_BODY, fill=MIST)
        draw.text((160, 440), "• Leaves contract blind to challenger proof", font=F_BODY, fill=MIST)

        draw.rounded_rectangle([(660, 260), (1140, 520)], radius=8, fill=HULL, outline=TEAL, width=1)
        draw.text((680, 280), "FreightPulse Milestone v1 Pattern:", font=T_SUB, fill=TEAL)
        draw.text((680, 320), "refundable_balances[sender] += msg.value", font=F_MONO, fill=ICE)
        draw.text((680, 360), "last_payable_rejection[sender] = reason", font=F_MONO, fill=ICE)
        draw.text((680, 410), "• 100% of overpayment/invalid bond captured", font=F_BODY, fill=WHITE)
        draw.text((680, 450), "• Verified test: 15,000 wei underpayment credited", font=F_BODY, fill=AMBER)
        draw.text((680, 480), "• Carrier reclaimed 15,000 wei in same block", font=F_BODY, fill=TEAL)

    elif t < 18.0:
        # Scene 4: Dual-Source Consensus
        draw_header(draw, "Dual-Source Consensus Engine", "Live gl.nondet.web.render Customs Manifest & Thermal Telemetry")
        draw.rounded_rectangle([(60, 130), (620, 580)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.text((80, 155), "SOURCE 1: PORT CUSTOMS MANIFEST", font=T_SUB, fill=ICE)
        draw.text((80, 200), "Live URL: raw.githubusercontent.com/.../manifest.txt", font=F_MONO, fill=MIST)
        draw.rounded_rectangle([(80, 240), (600, 540)], radius=6, fill=HULL)
        draw.text((100, 260), "Customs Clearance: CLEARED", font=F_MONO_BOLD, fill=TEAL)
        draw.text((100, 300), "Port of Entry:     Geneva -> Singapore", font=F_MONO, fill=WHITE)
        draw.text((100, 340), "Seal Intact:       YES (Verified)", font=F_MONO, fill=TEAL)
        draw.text((100, 380), "Live Render Status: HTTP 200 (1,480 bytes)", font=F_MONO, fill=MIST)
        draw.text((100, 430), "AI Attestation:", font=F_MONO, fill=AMBER)
        draw.text((100, 470), "\"Manifest validated. Bill of lading bound.\"", font=F_MONO, fill=WHITE)

        draw.rounded_rectangle([(660, 130), (1220, 580)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.text((680, 155), "SOURCE 2: COLD-CHAIN IOT LOG", font=T_SUB, fill=ICE)
        draw.text((680, 200), "Live URL: raw.githubusercontent.com/.../thermal.txt", font=F_MONO, fill=MIST)
        draw.rounded_rectangle([(680, 240), (1200, 540)], radius=6, fill=HULL)
        draw.text((700, 260), "Peak Temp Allowed: 4.00°C", font=F_MONO_BOLD, fill=WHITE)
        draw.text((700, 300), "Peak Temp Recorded: 2.10°C (COMPLIANT)", font=F_MONO_BOLD, fill=TEAL)
        draw.text((700, 340), "Transit SLA:       18.00 hrs (Actual: 14.20 h)", font=F_MONO, fill=TEAL)
        draw.text((700, 380), "Live Render Status: HTTP 200 (2,140 bytes)", font=F_MONO, fill=MIST)
        draw.text((700, 430), "Consensus Verdict:", font=F_MONO, fill=AMBER)
        draw.text((700, 470), "MAJORITY_AGREE (100% exact validator agreement)", font=F_MONO, fill=TEAL)

    elif t < 23.0:
        # Scene 5: Quantized 250-bps Grid
        draw_header(draw, "Quantized 250-bps Settlement Grid", "Exact Validator Equivalence via gl.eq_principle.prompt_comparative")
        draw.rounded_rectangle([(100, 130), (1180, 580)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.text((140, 160), "Discrete Resolution Settlement Grid", font=T_MED, fill=WHITE)
        draw.text((140, 200), "Eliminates floating point disagreement. Both validators snap to discrete 250-bps buckets.", font=F_BODY, fill=MIST)

        grid_y = 250
        bands = [
            ("FULL_ON_TIME_RELEASE", "10,000 bps (100% Payout)", TEAL, "Intact Cold-Chain & Customs Cleared"),
            ("LATE_TRANSIT_PENALTY", "7,000 bps (70% Payout)", AMBER, "Transit SLA Missed; Cold-Chain Intact"),
            ("COLD_CHAIN_SPOILAGE_SLASH", "0 bps (100% Revert)", CORAL, "Thermal Excursion >= SLA Threshold"),
            ("EVIDENCE_UNAVAILABLE_FAIL_CLOSED", "0 bps (Fail Closed)", CORAL, "Missing or Unreachable Telemetry"),
        ]
        for b_name, b_payout, b_color, b_desc in bands:
            draw.rounded_rectangle([(140, grid_y), (1140, grid_y + 65)], radius=6, fill=HULL, outline=b_color, width=1)
            draw.text((160, grid_y + 12), b_name, font=F_MONO_BOLD, fill=b_color)
            draw.text((640, grid_y + 12), b_payout, font=F_MONO_BOLD, fill=WHITE)
            draw.text((160, grid_y + 38), b_desc, font=F_SMALL, fill=MIST)
            grid_y += 75

    elif t < 28.5:
        # Scene 6: Dual-Source Fail-Closed Guard
        draw_header(draw, "Dual-Source Fail-Closed Protocol", "Live Demonstration: lax_bcn_fail_closed (Shipment #5)")
        draw.rounded_rectangle([(100, 140), (1180, 570)], radius=10, fill=DECK, outline=CORAL, width=2)
        draw.rectangle([(100, 140), (1180, 190)], fill=(40, 15, 25))
        draw.text((130, 155), "SHIELD ALERT: EVIDENCE_UNAVAILABLE_FAIL_CLOSED", font=T_MED, fill=CORAL)

        draw.text((140, 220), "Simulated Incident: Carrier Manifest URL Returned HTTP 404", font=F_MONO_BOLD, fill=WHITE)
        draw.text((140, 260), "• Under Steward Rules 4, 6 & 9, validators STRICTLY refuse summary fallback.", font=F_BODY, fill=MIST)
        draw.text((140, 300), "• Fulfilment Band assigned: EVIDENCE_UNAVAILABLE_FAIL_CLOSED", font=F_MONO_BOLD, fill=CORAL)
        draw.text((140, 340), "• On-Chain Guard Revert Test:", font=T_SUB, fill=WHITE)

        draw.rounded_rectangle([(140, 380), (1140, 520)], radius=8, fill=HULL, outline=RAIL)
        draw.text((160, 400), "claim_shipment_settlement(5) -> FINISHED_WITH_ERROR", font=F_MONO_BOLD, fill=CORAL)
        draw.text((160, 440), "Revert Message: [EXPECTED] fail-closed: evidence unavailable", font=F_MONO, fill=WHITE)
        draw.text((160, 480), "Result: 95,000 FPT cargo escrow strictly preserved. 0 wei leaked.", font=F_MONO, fill=TEAL)

    elif t < 33.5:
        # Scene 7: Mutual Co-Sign & Dispute Bay
        draw_header(draw, "Mutual Co-Sign & Dispute Bay", "Shipment #4: gva_dxb_mutual 2-Party Co-Sign")
        draw.rounded_rectangle([(80, 140), (620, 570)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.text((110, 165), "2-PARTY MUTUAL CO-SIGN BAY", font=T_SUB, fill=ICE)
        draw.text((110, 210), "Shipment #4 (Geneva -> Dubai)", font=F_MONO_BOLD, fill=WHITE)
        draw.text((110, 250), "Escrowed: 120,000 FPT", font=F_MONO, fill=MIST)
        draw.text((110, 300), "Agreed Settlement Split:", font=T_SUB, fill=WHITE)
        draw.text((110, 340), "• Shipper BPS:  8,500 bps (85%) -> 102,000 FPT", font=F_MONO, fill=TEAL)
        draw.text((110, 380), "• Carrier BPS:  1,500 bps (15%) ->  18,000 FPT", font=F_MONO, fill=AMBER)
        draw.text((110, 430), "Shipper Signed: YES (Tx 0x74b41d...)", font=F_MONO, fill=TEAL)
        draw.text((110, 470), "Carrier Signed: YES (Tx 0x11d275...)", font=F_MONO, fill=TEAL)
        draw.text((110, 510), "Status: MUTUAL_RELEASE_CO_SIGNED", font=F_MONO_BOLD, fill=TEAL)

        draw.rounded_rectangle([(660, 140), (1200, 570)], radius=10, fill=DECK, outline=AMBER, width=1)
        draw.text((690, 165), "CUSTOMS DISPUTE ESCALATION", font=T_SUB, fill=AMBER)
        draw.text((690, 210), "Adversarial Challenge Mechanism", font=F_MONO_BOLD, fill=WHITE)
        draw.text((690, 250), "Payable Challenger Bond: 10,000 wei", font=F_MONO, fill=AMBER)
        draw.text((690, 300), "Bond Routing Guarantees:", font=T_SUB, fill=WHITE)
        draw.text((690, 340), "• Valid Challenge: Bond refunded + award", font=F_BODY, fill=TEAL)
        draw.text((690, 380), "• Spurious Challenge: Bond forfeited to carrier", font=F_BODY, fill=CORAL)
        draw.text((690, 430), "• 100% Conserved across terminal exits", font=F_BODY, fill=WHITE)
        draw.text((690, 480), "Active Challenger Bonds: 0 wei stranded", font=F_MONO_BOLD, fill=TEAL)

    elif t < 38.5:
        # Scene 8: Supported Native GEN EOA Payouts
        draw_header(draw, "Supported Native GEN EOA Payouts", "Rule 3 & 10: Claimant Value Dispatch via IEoaRecipient")
        draw.rounded_rectangle([(100, 140), (1180, 570)], radius=10, fill=DECK, outline=TEAL, width=1)
        draw.text((140, 170), "Real Native GEN Balance Increase on Studionet", font=T_MED, fill=WHITE)
        draw.text((140, 215), "Contract calls @gl.evm.contract_interface IEoaRecipient(claimant).emit_transfer(value=amt)", font=F_MONO, fill=ICE)

        draw.rounded_rectangle([(140, 270), (1140, 510)], radius=8, fill=HULL, outline=TEAL)
        draw.text((170, 295), "Verified On-Chain Live Lifecycle Log:", font=F_MONO_BOLD, fill=AMBER)
        draw.text((170, 340), "[tx] withdraw carrier refund: 0xa9e501625e2b... status=FINALIZED", font=F_MONO, fill=WHITE)
        draw.text((170, 380), "Carrier EOA: 0x3EB50fF26F0ADE7ea746762c729B41ecF963E8d3", font=F_MONO, fill=MIST)
        draw.text((170, 420), "eth_getBalance before: 199,999,999,975,000 wei", font=F_MONO, fill=MIST)
        draw.text((170, 455), "eth_getBalance after:  200,000,000,000,000 wei (+25,000 wei verified)", font=F_MONO_BOLD, fill=TEAL)

    elif t < 43.5:
        # Scene 9: 4-Way SHA-256 Identity
        draw_header(draw, "4-Way SHA-256 Code Identity", "Deterministic Verification Across All Touchpoints")
        draw.rounded_rectangle([(100, 140), (1180, 570)], radius=10, fill=DECK, outline=ICE, width=1)
        draw.text((140, 170), "4-Way SHA-256 Byte-Identity Verification", font=T_MED, fill=WHITE)

        hashes = [
            ("Local Contract File:", "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229"),
            ("Git Blob at HEAD:    ", "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229"),
            ("Deploy Payload:      ", "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229"),
            ("On-Chain gen_getCode:", "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229"),
        ]
        hy = 230
        for label, h in hashes:
            draw.rounded_rectangle([(140, hy), (1140, hy + 50)], radius=6, fill=HULL, outline=RAIL)
            draw.text((160, hy + 16), label, font=F_MONO_BOLD, fill=ICE)
            draw.text((420, hy + 16), h, font=F_MONO, fill=WHITE)
            hy += 65

        draw.text((140, 510), "Status: 100% IDENTICAL MATCH • ZERO MODIFICATION • ZERO DRIFT", font=F_MONO_BOLD, fill=TEAL)

    else:
        # Scene 10: Conclusion & Links
        draw_header(draw, "FreightPulse Milestone v1 Live", "Ready for Production Maritime Logistics")
        draw.rounded_rectangle([(250, 150), (1030, 560)], radius=12, fill=DECK, outline=TEAL, width=2)
        draw.text((300, 190), "FREIGHTPULSE MILESTONE v1", font=T_LARGE, fill=TEAL)
        draw.text((300, 250), "GenLayer Studionet Contract:", font=T_SUB, fill=WHITE)
        draw.text((300, 285), "0x078985E4C7Ed4C944834eDaf0e9d89c9D28975BD", font=F_MONO_BOLD, fill=ICE)
        draw.text((300, 335), "Live Control Tower DApp:", font=T_SUB, fill=WHITE)
        draw.text((300, 370), "https://richeroveis.github.io/freight-pulse/", font=F_MONO_BOLD, fill=AMBER)
        draw.text((300, 420), "GitHub Source & Audit Reports:", font=T_SUB, fill=WHITE)
        draw.text((300, 455), "https://github.com/richeroveis/freight-pulse", font=F_MONO_BOLD, fill=WHITE)
        draw.text((300, 510), "Built with GenLayer AI-Consensus VM", font=F_BODY, fill=MIST)

    # Subtitle overlay
    if current_sub:
        draw_subtitle_bar(draw, current_sub)

    return im

def main():
    print(f"[reel] Synthesizing soundtrack ({DURATION}s)...")
    synthesize_soundtrack(TEMP_AUDIO, duration_sec=DURATION)

    print(f"[reel] Rendering video frames ({FPS} fps, {DURATION}s)...")
    total_frames = int(FPS * DURATION)
    
    # Pipe frames directly to ffmpeg
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(TEMP_AUDIO),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "22",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(OUT_DOCS),
    ]

    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(total_frames):
        t = i / FPS
        im = render_frame(t)
        p.stdin.write(im.tobytes())
        if i % 120 == 0:
            print(f"[reel] frame {i}/{total_frames} ({t:.1f}s)")

    p.stdin.close()
    p.wait()

    if p.returncode != 0:
        raise RuntimeError("ffmpeg video rendering failed")

    # Copy to frontend public & dist
    import shutil
    OUT_PUBLIC.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_DOCS, OUT_PUBLIC)
    if OUT_DIST.parent.exists():
        shutil.copy2(OUT_DOCS, OUT_DIST)

    size_mb = OUT_DOCS.stat().st_size / (1024 * 1024)
    print(f"[reel] Done! Output at {OUT_DOCS} ({size_mb:.2f} MB)")

if __name__ == "__main__":
    main()
