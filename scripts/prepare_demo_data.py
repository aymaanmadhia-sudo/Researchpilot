"""Prepare legitimate sample Computer Vision test PDFs for local demonstration.

Downloads real open-access arXiv CV papers (if network is available) and generates
a multi-page personal CV seminar/draft PDF in sample_data/ so the upload pipeline
and page-level citation extraction can be demonstrated end-to-end.
"""
from pathlib import Path
from fpdf import FPDF
import httpx

OUT_DIR = Path(__file__).resolve().parent.parent / "sample_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def create_personal_cv_draft_pdf() -> Path:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    pages = [
        (
            "Lightweight Attention-Guided Surface Defect Detection on Edge GPUs",
            [
                ("Abstract", (
                    "Automated surface defect inspection in steel manufacturing requires real-time inference on "
                    "resource-constrained edge devices. Standard Vision Transformers achieve high accuracy on COCO and "
                    "ImageNet benchmarks but exceed the memory and latency budgets of single T4 or Jetson-class GPUs. "
                    "In this technical study, we investigate combining MobileNetV3-Small backbones with lightweight "
                    "spatial channel attention and knowledge distillation on the NEU-DET steel surface defect dataset."
                )),
                ("1. Introduction", (
                    "Industrial defect detection poses distinct challenges compared to general object detection: "
                    "defects such as crazing, pitted surfaces, and rolled-in scale exhibit high intra-class variance "
                    "and low contrast against metallic textures. Undergraduate and small-lab research teams often lack "
                    "multi-GPU clusters required to train large ViT detectors from scratch."
                )),
            ],
        ),
        (
            "Methodology and Experimental Setup",
            [
                ("2. Methodology", (
                    "We propose a two-stage knowledge distillation pipeline. First, a ResNet-50 teacher model with "
                    "Feature Pyramid Network (FPN) is fine-tuned on NEU-DET (1,800 grayscale images across 6 defect classes). "
                    "Second, a MobileNetV3 student detector is trained using both focal loss for bounding box classification "
                    "and Kullback-Leibler divergence feature alignment loss over intermediate FPN feature maps."
                )),
                ("3. Datasets and Evaluation Metrics", (
                    "All experiments are evaluated on NEU-DET (60/20/20 train/val/test split) and a 500-image subset of "
                    "PASCAL VOC for transfer verification. Primary evaluation metrics are mAP@0.5, IoU, inference latency "
                    "measured in FPS on an NVIDIA T4 (16GB VRAM), and total multiply-accumulate operations (GFLOPs)."
                )),
            ],
        ),
        (
            "Results, Limitations, and Future Work",
            [
                ("4. Results", (
                    "The distilled MobileNetV3-FPN student achieves 74.8% mAP@0.5 at 68 FPS on a single T4 GPU with "
                    "only 1.9 GFLOPs, recovering 96% of the ResNet-50 teacher accuracy (77.9% mAP@0.5) while reducing "
                    "model parameters by 4.3x."
                )),
                ("5. Limitations and Future Work", (
                    "A key limitation of our current approach is that feature distillation assumes aligned spatial "
                    "resolutions between teacher and student FPN stages and struggles under severe motion blur or "
                    "unseen lighting conditions. Furthermore, NEU-DET contains only 1,800 images, which limits "
                    "generalization to multi-material industrial lines. In future work, we plan to investigate "
                    "INT8 quantization-aware training and self-supervised pretraining on unlabeled factory video frames."
                )),
            ],
        ),
    ]

    for header, sections in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 8, header)
        pdf.ln(3)
        for sec_title, body in sections:
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 7, sec_title)
            pdf.set_font("Helvetica", "", 10)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, body)
            pdf.ln(3)

    target = OUT_DIR / "personal_cv_defect_detection_draft.pdf"
    pdf.output(str(target))
    return target


def download_sample_arxiv_papers() -> list[Path]:
    # Legitimate open-access CV papers from arXiv
    targets = [
        ("https://arxiv.org/pdf/1512.02325.pdf", "arxiv_ssd_single_shot_detector.pdf"),
        ("https://arxiv.org/pdf/1704.04861.pdf", "arxiv_mobilenets_efficient_cnn.pdf"),
    ]
    saved: list[Path] = []
    for url, fname in targets:
        dest = OUT_DIR / fname
        if dest.exists() and dest.stat().st_size > 10000:
            saved.append(dest)
            continue
        try:
            resp = httpx.get(url, timeout=25.0, follow_redirects=True)
            if resp.status_code == 200 and resp.content[:5] == b"%PDF-":
                dest.write_bytes(resp.content)
                saved.append(dest)
        except Exception as exc:
            print(f"Skipping {url}: {exc}")
    return saved


if __name__ == "__main__":
    draft = create_personal_cv_draft_pdf()
    print(f"Created personal sample PDF: {draft}")
    downloaded = download_sample_arxiv_papers()
    print(f"Downloaded real arXiv CV PDFs: {[str(p) for p in downloaded]}")
