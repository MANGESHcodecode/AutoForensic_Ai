import matplotlib.pyplot as plt
import matplotlib.patches as patches
from pathlib import Path
import os
import shutil

# Output paths
OUT_DIR = Path(r"d:\2026-27\Major Project\AutoForensic_Ai\visualizations")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACT_DIR = Path(r"C:\Users\devsa\.gemini\antigravity\brain\1893b8b5-8caf-4c86-a2d3-aaee87919c19")

# Setup Matplotlib style
plt.rcParams['font.sans-serif'] = 'DejaVu Sans'
plt.rcParams['font.family'] = 'sans-serif'

# ==========================================
# 1. DFD LEVEL 0 (CONTEXT DIAGRAM)
# ==========================================
def draw_dfd_level_0():
    fig, ax = plt.subplots(figsize=(12, 7), dpi=300)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7)
    ax.axis('off')

    # Central Process
    center_circle = patches.Circle((6, 3.5), 1.3, facecolor='#E0F2FE', edgecolor='#0284C7', linewidth=2.5, zorder=3)
    ax.add_patch(center_circle)
    ax.text(6, 3.7, "0.0", fontsize=13, fontweight='bold', ha='center', va='center', color='#0369A1')
    ax.text(6, 3.3, "AutoForensic AI\nCore System", fontsize=11, fontweight='bold', ha='center', va='center', color='#0F172A')

    # External Entities (Rectangles)
    # 1. Policyholder / Claimant
    r1 = patches.FancyBboxPatch((0.5, 3.9), 2.2, 1.2, boxstyle="round,pad=0.1", facecolor='#F1F5F9', edgecolor='#475569', linewidth=2)
    ax.add_patch(r1)
    ax.text(1.6, 4.5, "Policyholder /\nClaimant", fontsize=10, fontweight='bold', ha='center', va='center', color='#1E293B')

    # 2. Insurance Surveyor
    r2 = patches.FancyBboxPatch((0.5, 1.2), 2.2, 1.2, boxstyle="round,pad=0.1", facecolor='#F1F5F9', edgecolor='#475569', linewidth=2)
    ax.add_patch(r2)
    ax.text(1.6, 1.8, "Insurance\nSurveyor", fontsize=10, fontweight='bold', ha='center', va='center', color='#1E293B')

    # 3. OEM Parts Catalog
    r3 = patches.FancyBboxPatch((9.3, 4.3), 2.2, 1.2, boxstyle="round,pad=0.1", facecolor='#F1F5F9', edgecolor='#475569', linewidth=2)
    ax.add_patch(r3)
    ax.text(10.4, 4.9, "OEM Parts &\nLabor Catalog", fontsize=10, fontweight='bold', ha='center', va='center', color='#1E293B')

    # 4. Audit & Ledger Database
    r4 = patches.FancyBboxPatch((9.3, 1.2), 2.2, 1.2, boxstyle="round,pad=0.1", facecolor='#F1F5F9', edgecolor='#475569', linewidth=2)
    ax.add_patch(r4)
    ax.text(10.4, 1.8, "Cryptographic\nAudit Ledger", fontsize=10, fontweight='bold', ha='center', va='center', color='#1E293B')

    # Arrows and Labels
    # Claimant -> System
    ax.annotate("", xy=(4.75, 4.0), xytext=(2.7, 4.7),
                arrowprops=dict(arrowstyle="->", color="#0284C7", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(3.7, 4.65, "Upload Image & Claim Details", fontsize=8.5, color='#0369A1', fontweight='semibold', rotation=18)

    # System -> Claimant
    ax.annotate("", xy=(2.7, 4.2), xytext=(4.75, 3.5),
                arrowprops=dict(arrowstyle="->", color="#059669", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(3.4, 3.65, "Claim Assessment & Estimate", fontsize=8.5, color='#047857', fontweight='semibold', rotation=18)

    # System -> Surveyor
    ax.annotate("", xy=(2.7, 2.0), xytext=(4.85, 3.0),
                arrowprops=dict(arrowstyle="->", color="#D97706", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(3.3, 2.7, "Flagged Suspicious Claims", fontsize=8.5, color='#B45309', fontweight='semibold', rotation=-22)

    # Surveyor -> System
    ax.annotate("", xy=(4.9, 2.6), xytext=(2.7, 1.5),
                arrowprops=dict(arrowstyle="->", color="#475569", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(3.8, 1.85, "Override / Approval", fontsize=8.5, color='#334155', fontweight='semibold', rotation=23)

    # System <-> OEM Catalog
    ax.annotate("", xy=(9.3, 4.8), xytext=(7.25, 4.0),
                arrowprops=dict(arrowstyle="<->", color="#2563EB", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(8.2, 4.65, "Query Parts MRP & Labor", fontsize=8.5, color='#1D4ED8', fontweight='semibold', rotation=20)

    # System -> Ledger
    ax.annotate("", xy=(9.3, 2.0), xytext=(7.15, 3.0),
                arrowprops=dict(arrowstyle="->", color="#7C3AED", lw=1.8, shrinkA=5, shrinkB=5))
    ax.text(8.0, 2.65, "Immutable SHA-256 Record", fontsize=8.5, color='#6D28D9', fontweight='semibold', rotation=-22)

    plt.title("AutoForensic AI — Data Flow Diagram (DFD Level 0: Context Diagram)", fontsize=13, fontweight='bold', pad=15, color='#0F172A')
    plt.tight_layout()
    out_file = OUT_DIR / "dfd_level_0_context.png"
    plt.savefig(out_file, bbox_inches='tight')
    plt.close()
    shutil.copy(out_file, ARTIFACT_DIR / "dfd_level_0_context.png")
    print(f"Generated {out_file}")

# ==========================================
# 2. DFD LEVEL 1 (DECOMPOSED PROCESS DIAGRAM)
# ==========================================
def draw_dfd_level_1():
    fig, ax = plt.subplots(figsize=(14, 9), dpi=300)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 9)
    ax.axis('off')

    # Color palette
    box_c = "#F8FAFC"
    border_c = "#3B82F6"

    def add_process(x, y, num, title, subtitle):
        box = patches.FancyBboxPatch((x-1.3, y-0.55), 2.6, 1.1, boxstyle="round,pad=0.08", facecolor='#EFF6FF', edgecolor=border_c, linewidth=2)
        ax.add_patch(box)
        ax.text(x, y+0.22, f"{num}  {title}", fontsize=9.5, fontweight='bold', ha='center', va='center', color='#1D4ED8')
        ax.text(x, y-0.18, subtitle, fontsize=8, ha='center', va='center', color='#475569')

    # External entity: Claimant
    claimant_box = patches.FancyBboxPatch((0.4, 7.3), 1.8, 1.0, boxstyle="round,pad=0.08", facecolor='#F1F5F9', edgecolor='#475569', linewidth=2)
    ax.add_patch(claimant_box)
    ax.text(1.3, 7.8, "Claimant", fontsize=10, fontweight='bold', ha='center', va='center', color='#0F172A')

    # Process 1.0
    add_process(4.3, 7.8, "1.0", "File Sanitization", "Magic Bytes & Re-encode")
    # Process 2.0
    add_process(8.5, 7.8, "2.0", "Cyber Forensics Gate", "EXIF, ELA, pHash, AI Noise")

    # Decision diamond
    diamond = patches.Polygon([[8.5, 5.8], [9.7, 5.0], [8.5, 4.2], [7.3, 5.0]], closed=True, facecolor='#FEF3C7', edgecolor='#D97706', linewidth=2)
    ax.add_patch(diamond)
    ax.text(8.5, 5.08, "Authenticity\nScore Gate", fontsize=8.5, fontweight='bold', ha='center', va='center', color='#92400E')

    # Rejection and Review endpoints
    reject_box = patches.FancyBboxPatch((11.4, 5.6), 2.2, 0.8, boxstyle="round,pad=0.08", facecolor='#FEE2E2', edgecolor='#EF4444', linewidth=1.8)
    ax.add_patch(reject_box)
    ax.text(12.5, 6.0, "Fraud Rejection (<40%)", fontsize=8.5, fontweight='bold', ha='center', va='center', color='#B91C1C')

    review_box = patches.FancyBboxPatch((11.4, 4.2), 2.2, 0.8, boxstyle="round,pad=0.08", facecolor='#FEF3C7', edgecolor='#F59E0B', linewidth=1.8)
    ax.add_patch(review_box)
    ax.text(12.5, 4.6, "Surveyor Review (40-69%)", fontsize=8.5, fontweight='bold', ha='center', va='center', color='#B45309')

    # Process 3.0
    add_process(4.5, 4.0, "3.0", "Damage Segmentation", "YOLOv8-Seg (Area cm²)")
    # Process 4.0
    add_process(4.5, 1.8, "4.0", "Depth Quantification", "MiDaS (Indentation Δz)")
    # Process 5.0
    add_process(8.5, 1.8, "5.0", "Cost Reasoning", "OEM Catalog & Labor")
    # Process 6.0
    add_process(12.0, 1.8, "6.0", "Audit Sealing", "SHA-256 Ledger Digest")

    # Connectors
    # Claimant -> 1.0
    ax.annotate("", xy=(3.0, 7.8), xytext=(2.2, 7.8), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(2.6, 8.0, "Image", fontsize=8, ha='center', color='#1E40AF')

    # 1.0 -> 2.0
    ax.annotate("", xy=(7.2, 7.8), xytext=(5.6, 7.8), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(6.4, 8.05, "Sanitized Stream", fontsize=8, ha='center', color='#1E40AF')

    # 2.0 -> Decision
    ax.annotate("", xy=(8.5, 5.8), xytext=(8.5, 7.25), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(8.9, 6.5, "Integrity Score", fontsize=8, color='#1E40AF')

    # Decision -> Rejection
    ax.annotate("", xy=(11.4, 6.0), xytext=(9.7, 5.3), arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.8))
    ax.text(10.5, 5.9, "< 40", fontsize=8, color='#DC2626', fontweight='bold')

    # Decision -> Review
    ax.annotate("", xy=(11.4, 4.6), xytext=(9.7, 4.7), arrowprops=dict(arrowstyle="->", color="#D97706", lw=1.8))
    ax.text(10.5, 4.4, "40 - 69", fontsize=8, color='#D97706', fontweight='bold')

    # Decision -> 3.0 (Authentic >= 70)
    ax.annotate("", xy=(5.8, 4.0), xytext=(7.5, 4.6), arrowprops=dict(arrowstyle="->", color="#059669", lw=1.8))
    ax.text(6.8, 4.5, ">= 70 (Authentic)", fontsize=8, color='#047857', fontweight='bold')

    # 3.0 -> 4.0
    ax.annotate("", xy=(4.5, 2.35), xytext=(4.5, 3.45), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(3.7, 2.9, "Damage Masks", fontsize=8, color='#1E40AF')

    # 3.0 -> 5.0 (Area & Class)
    ax.annotate("", xy=(7.2, 2.1), xytext=(5.8, 3.8), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(6.8, 3.1, "Class & Area cm²", fontsize=8, color='#1E40AF', rotation=-33)

    # 4.0 -> 5.0 (Depth)
    ax.annotate("", xy=(7.2, 1.8), xytext=(5.8, 1.8), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(6.5, 2.0, "Depth Δz", fontsize=8, ha='center', color='#1E40AF')

    # 5.0 -> 6.0
    ax.annotate("", xy=(10.7, 1.8), xytext=(9.8, 1.8), arrowprops=dict(arrowstyle="->", color="#2563EB", lw=1.8))
    ax.text(10.25, 2.05, "Cost Report", fontsize=8, ha='center', color='#1E40AF')

    plt.title("AutoForensic AI — Data Flow Diagram (DFD Level 1: Process Decomposition)", fontsize=13, fontweight='bold', pad=15, color='#0F172A')
    plt.tight_layout()
    out_file = OUT_DIR / "dfd_level_1_process.png"
    plt.savefig(out_file, bbox_inches='tight')
    plt.close()
    shutil.copy(out_file, ARTIFACT_DIR / "dfd_level_1_process.png")
    print(f"Generated {out_file}")

draw_dfd_level_0()
draw_dfd_level_1()

# ==========================================
# 3. ALGORITHM PROCESSING FLOWCHART
# ==========================================
def draw_algorithm_flowchart():
    fig, ax = plt.subplots(figsize=(11, 13), dpi=300)
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 13)
    ax.axis('off')

    def add_node(x, y, w, h, text, bg, border, shape='box'):
        if shape == 'box':
            p = patches.FancyBboxPatch((x-w/2, y-h/2), w, h, boxstyle="round,pad=0.08", facecolor=bg, edgecolor=border, linewidth=1.8)
        elif shape == 'oval':
            p = patches.FancyBboxPatch((x-w/2, y-h/2), w, h, boxstyle="round,pad=0.3", facecolor=bg, edgecolor=border, linewidth=1.8)
        ax.add_patch(p)
        ax.text(x, y, text, fontsize=9, fontweight='bold', ha='center', va='center', color='#0F172A')

    # Start
    add_node(5.5, 12.2, 3.2, 0.6, "Start: Vehicle Image Upload", '#E0F2FE', '#0284C7', 'oval')

    # Step 1: Magic Byte
    add_node(5.5, 11.0, 4.8, 0.7, "Step 1: File Validator & Sanitizer\n(Magic-Byte Check & Pillow Re-encode)", '#F1F5F9', '#475569')

    # Decision: Valid?
    diamond1 = patches.Polygon([[5.5, 10.1], [6.8, 9.6], [5.5, 9.1], [4.2, 9.6]], closed=True, facecolor='#FEF3C7', edgecolor='#D97706', linewidth=1.8)
    ax.add_patch(diamond1)
    ax.text(5.5, 9.6, "Header Valid?", fontsize=8.5, fontweight='bold', ha='center', va='center', color='#92400E')

    # Reject Malformed
    add_node(9.3, 9.6, 2.5, 0.6, "Abort: Malformed File", '#FEE2E2', '#EF4444', 'oval')

    # Step 2: 4 Forensic Tests in parallel box
    add_node(5.5, 8.1, 6.2, 0.9, "Step 2: 4-Tier Forensics Evaluation\n• EXIF Analyzer • ELA Disparity Heatmap\n• pHash Duplicate Check • Spectral AI Detector", '#EFF6FF', '#2563EB')

    # Decision: Score Gate
    diamond2 = patches.Polygon([[5.5, 6.9], [7.0, 6.2], [5.5, 5.5], [4.0, 6.2]], closed=True, facecolor='#FEF3C7', edgecolor='#D97706', linewidth=1.8)
    ax.add_patch(diamond2)
    ax.text(5.5, 6.2, "Authenticity\nScore Evaluation", fontsize=8.5, fontweight='bold', ha='center', va='center', color='#92400E')

    # Branches from Score
    add_node(9.4, 6.7, 2.6, 0.6, "Fraud Rejection (<40)", '#FEE2E2', '#EF4444', 'oval')
    add_node(9.4, 5.7, 2.6, 0.6, "Manual Review (40-69)", '#FEF3C7', '#F59E0B', 'oval')

    # Step 3: YOLOv8-Seg
    add_node(5.5, 4.4, 5.2, 0.7, "Step 3: YOLOv8-Seg Instance Segmentation\n(6 Damage Classes & Surface Area cm²)", '#FAF5FF', '#9333EA')

    # Step 4: MiDaS
    add_node(5.5, 3.2, 5.2, 0.7, "Step 4: MiDaS Relative Depth Estimation\n(Indentation Depth Δz & Structural Severity)", '#FAF5FF', '#9333EA')

    # Step 5: OEM Cost Estimator
    add_node(5.5, 2.0, 5.2, 0.7, "Step 5: Actuarial Cost Reasoning Engine\n(OEM Spare Parts MRP + Labor Rates)", '#F0FDF4', '#16A34A')

    # Step 6: SHA-256 Ledger
    add_node(5.5, 0.8, 4.2, 0.6, "Step 6: Cryptographic SHA-256 Ledger\n(Sealed Audit Certificate)", '#F0FDF4', '#16A34A', 'oval')

    # Arrows
    def arrow(x1, y1, x2, y2, label="", color="#334155", offset=(0,0)):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color=color, lw=1.6))
        if label:
            ax.text((x1+x2)/2 + offset[0], (y1+y2)/2 + offset[1], label, fontsize=8, color=color, fontweight='bold', ha='center')

    arrow(5.5, 11.9, 5.5, 11.35)
    arrow(5.5, 10.65, 5.5, 10.1)
    arrow(6.8, 9.6, 8.05, 9.6, label="No", color="#DC2626", offset=(0, 0.15))
    arrow(5.5, 9.1, 5.5, 8.55, label="Yes", color="#059669", offset=(0.25, 0))
    arrow(5.5, 7.65, 5.5, 6.9)
    arrow(7.0, 6.4, 8.1, 6.7, label="< 40", color="#DC2626", offset=(0, 0.15))
    arrow(7.0, 6.0, 8.1, 5.7, label="40-69", color="#D97706", offset=(0, -0.15))
    arrow(5.5, 5.5, 5.5, 4.75, label=">= 70 (Authentic)", color="#059669", offset=(1.1, 0))
    arrow(5.5, 4.05, 5.5, 3.55)
    arrow(5.5, 2.85, 5.5, 2.35)
    arrow(5.5, 1.65, 5.5, 1.1)

    plt.title("AutoForensic AI — End-to-End Processing Flowchart", fontsize=13, fontweight='bold', pad=15, color='#0F172A')
    plt.tight_layout()
    out_file = OUT_DIR / "algorithm_processing_flowchart.png"
    plt.savefig(out_file, bbox_inches='tight')
    plt.close()
    shutil.copy(out_file, ARTIFACT_DIR / "algorithm_processing_flowchart.png")
    print(f"Generated {out_file}")

draw_algorithm_flowchart()
