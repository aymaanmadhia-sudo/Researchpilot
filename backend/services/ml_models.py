"""Lazy-loaded AI/ML model registry for ResearchPilot.

Models:
- SentenceTransformers: sentence-transformers/all-MiniLM-L6-v2 (384-d embeddings)
- Cross-Encoder Reranker: cross-encoder/ms-marco-MiniLM-L-6-v2
- NLI Verification: cross-encoder/nli-deberta-v3-small
- SciBERT: allenai/scibert_scivocab_uncased (scientific role encoding)
- spaCy: en_core_web_sm + scientific entity ruler
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Any, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.config import settings

logger = logging.getLogger("researchpilot.ml")

SCIBERT_ROLE_PROTOTYPES = {
    "research_problem": "This paper addresses the challenging problem and motivation of solving an open task.",
    "methodology": "We propose a novel neural network architecture, loss function, and training pipeline.",
    "dataset": "Experiments are evaluated on benchmark datasets with training and validation splits.",
    "evaluation": "Performance is measured using evaluation metrics such as accuracy, mAP, F1, IoU, and latency.",
    "results": "Experimental results demonstrate state-of-the-art quantitative improvements over baselines.",
    "limitations": "A key limitation of our method is high computational cost, failure cases, or poor generalization.",
    "future_work": "In future work, we plan to extend this approach to broader domains and real-time deployment.",
}

DOMAIN_ENTITIES = [
    ("MODEL", ["ResNet", "ResNet-50", "ViT", "Vision Transformer", "YOLO", "YOLOv5", "YOLOv8", "MobileNet",
               "MobileNetV2", "MobileNetV3", "EfficientNet", "Faster R-CNN", "Mask R-CNN", "DETR",
               "Deformable DETR", "Swin Transformer", "ConvNeXt", "U-Net", "CLIP", "SAM", "BERT", "SciBERT"]),
    ("DATASET", ["COCO", "MS COCO", "ImageNet", "CIFAR-10", "CIFAR-100", "PASCAL VOC", "Cityscapes",
                 "ADE20K", "KITTI", "NEU-DET", "MNIST", "Places365", "OpenImages", "Objects365"]),
    ("METRIC", ["mAP", "mAP@0.5", "AP50", "IoU", "mIoU", "F1-score", "F1", "FPS", "FLOPs", "GFLOPs",
                "MACs", "top-1 accuracy", "PSNR", "SSIM", "precision", "recall", "latency"]),
    ("METHOD", ["knowledge distillation", "quantization", "pruning", "self-attention", "multi-head attention",
                "feature pyramid network", "FPN", "contrastive learning", "data augmentation",
                "transfer learning", "anchor-free", "depthwise separable convolution", "focal loss"]),
]


class ModelRegistry:
    def __init__(self) -> None:
        self._embedder: Any = None
        self._reranker: Any = None
        self._nli: Any = None
        self._scibert_tokenizer: Any = None
        self._scibert_model: Any = None
        self._scibert_proto_vecs: Optional[dict[str, np.ndarray]] = None
        self._spacy_nlp: Any = None
        self.status: dict[str, str] = {}

    # --- SentenceTransformers ---
    def get_embedder(self) -> Any:
        if self._embedder is not None:
            return self._embedder
        try:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer(settings.embedding_model_name)
            self.status["embedder"] = f"loaded:{settings.embedding_model_name}"
        except Exception as exc:
            logger.warning("SentenceTransformer unavailable (%s); using TF-IDF dense fallback", exc)
            self._embedder = None
            self.status["embedder"] = f"fallback_tfidf:{type(exc).__name__}"
        return self._embedder

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        embedder = self.get_embedder()
        if embedder is not None:
            vecs = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return np.asarray(vecs, dtype=np.float32)

        # Deterministic 384-d hashed TF-IDF projection fallback if torch/ST cannot load
        from sklearn.feature_extraction.text import HashingVectorizer

        hv = HashingVectorizer(n_features=384, alternate_sign=False, norm="l2")
        mat = hv.transform(texts).toarray().astype(np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True) + 1e-12
        return mat / norms

    # --- Cross-Encoder Reranker ---
    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        if self._reranker is None and "reranker" not in self.status:
            try:
                from sentence_transformers import CrossEncoder

                self._reranker = CrossEncoder(settings.cross_encoder_model_name)
                self.status["reranker"] = f"loaded:{settings.cross_encoder_model_name}"
            except Exception as exc:
                logger.warning("CrossEncoder unavailable (%s); using embedding similarity fallback", exc)
                self._reranker = None
                self.status["reranker"] = f"fallback_cosine:{type(exc).__name__}"

        if self._reranker is not None:
            pairs = [(query, p) for p in passages]
            scores = self._reranker.predict(pairs)
            return [float(s) for s in scores]

        # Cosine fallback
        q_vec = self.embed_texts([query])[0]
        p_vecs = self.embed_texts(passages)
        return [float(np.dot(p_vecs[i], q_vec)) for i in range(len(passages))]

    # --- NLI Evidence Verification ---
    def verify_nli(self, premise: str, hypothesis: str) -> tuple[str, float]:
        """Returns (label in {'entailment', 'contradiction', 'neutral'}, confidence)."""
        if not premise.strip() or not hypothesis.strip():
            return "neutral", 0.0

        if self._nli is None and "nli" not in self.status:
            try:
                from sentence_transformers import CrossEncoder

                self._nli = CrossEncoder(settings.nli_model_name)
                self.status["nli"] = f"loaded:{settings.nli_model_name}"
            except Exception as exc:
                logger.warning("NLI CrossEncoder unavailable (%s); using lexical+cosine verifier", exc)
                self._nli = None
                self.status["nli"] = f"fallback_cosine:{type(exc).__name__}"

        if self._nli is not None:
            logits = self._nli.predict([(premise[:1200], hypothesis[:512])])[0]
            logits_arr = np.asarray(logits, dtype=np.float32)
            probs = np.exp(logits_arr - np.max(logits_arr))
            probs = probs / np.sum(probs)

            id2label = getattr(getattr(self._nli, "model", None), "config", None)
            label_map = getattr(id2label, "id2label", None) or {0: "contradiction", 1: "entailment", 2: "neutral"}
            best_idx = int(np.argmax(probs))
            raw_label = str(label_map.get(best_idx, "neutral")).lower()
            if "entail" in raw_label:
                norm_label = "entailment"
            elif "contrad" in raw_label:
                norm_label = "contradiction"
            else:
                norm_label = "neutral"
            return norm_label, round(float(probs[best_idx]), 4)

        # Lexical + semantic similarity fallback
        vecs = self.embed_texts([premise[:1200], hypothesis[:512]])
        sim = float(np.dot(vecs[0], vecs[1]))
        neg_words = {"not", "no", "contradict", "however", "fails", "outperform", "contrary"}
        hyp_tokens = set(re.findall(r"[a-z0-9]+", hypothesis.lower()))
        prem_tokens = set(re.findall(r"[a-z0-9]+", premise.lower()))
        overlap = len(hyp_tokens & prem_tokens) / max(len(hyp_tokens), 1)
        if sim >= 0.55 or overlap >= 0.45:
            return "entailment", round(min(0.95, max(sim, overlap)), 4)
        if len(neg_words & prem_tokens) >= 2 and sim < 0.3:
            return "contradiction", round(0.55, 4)
        return "neutral", round(max(0.3, sim), 4)

    # --- SciBERT Role Classification ---
    def _ensure_scibert(self) -> bool:
        if self._scibert_model is not None:
            return True
        if "scibert" in self.status:
            return False
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self._scibert_tokenizer = AutoTokenizer.from_pretrained(settings.scibert_model_name)
            self._scibert_model = AutoModel.from_pretrained(settings.scibert_model_name)
            self._scibert_model.eval()
            self._scibert_proto_vecs = {
                role: self._encode_scibert_single(text)
                for role, text in SCIBERT_ROLE_PROTOTYPES.items()
            }
            self.status["scibert"] = f"loaded:{settings.scibert_model_name}"
            return True
        except Exception as exc:
            logger.warning("SciBERT unavailable (%s); using section/keyword scientific classifier", exc)
            self.status["scibert"] = f"fallback_rules:{type(exc).__name__}"
            return False

    def _encode_scibert_single(self, text: str) -> np.ndarray:
        import torch

        inputs = self._scibert_tokenizer(
            text[:512], return_tensors="pt", truncation=True, max_length=256, padding=True
        )
        with torch.no_grad():
            outputs = self._scibert_model(**inputs)
            vec = outputs.last_hidden_state.mean(dim=1).squeeze(0).cpu().numpy()
        norm = np.linalg.norm(vec) + 1e-12
        return (vec / norm).astype(np.float32)

    def classify_scientific_role(self, text: str, section_name: str = "") -> str:
        sec_low = section_name.lower()
        text_low = text.lower()
        if "limitation" in sec_low or "limitation" in text_low or "drawback" in text_low or "failure case" in text_low:
            return "limitations"
        if "future" in sec_low or "future work" in text_low or "future direction" in text_low:
            return "future_work"
        if "dataset" in sec_low or any(d.lower() in text_low for d in ["coco", "imagenet", "dataset", "benchmark"]):
            if "method" not in sec_low:
                return "dataset"

        if self._ensure_scibert() and self._scibert_proto_vecs is not None:
            vec = self._encode_scibert_single(text[:600])
            best_role = max(
                self._scibert_proto_vecs.items(),
                key=lambda kv: float(np.dot(vec, kv[1])),
            )[0]
            return best_role

        if any(k in text_low for k in ["we propose", "architecture", "module", "loss function", "algorithm"]):
            return "methodology"
        if any(k in text_low for k in ["accuracy", "map", "f1", "iou", "outperforms", "table "]):
            return "results"
        return "research_problem"

    # --- spaCy + Domain Entity Extraction ---
    def _ensure_spacy(self) -> Any:
        if self._spacy_nlp is not None:
            return self._spacy_nlp
        if "spacy" in self.status:
            return None
        try:
            import spacy

            try:
                nlp = spacy.load(settings.spacy_model_name)
            except Exception:
                nlp = spacy.blank("en")
            self._spacy_nlp = nlp
            self.status["spacy"] = f"loaded:{nlp.meta.get('name', 'blank_en')}"
        except Exception as exc:
            logger.warning("spaCy unavailable (%s); using domain entity matcher", exc)
            self._spacy_nlp = None
            self.status["spacy"] = f"fallback_regex:{type(exc).__name__}"
        return self._spacy_nlp

    def extract_entities(self, text: str) -> list[dict[str, str]]:
        found: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()

        for ent_type, terms in DOMAIN_ENTITIES:
            for term in terms:
                if re.search(rf"\b{re.escape(term)}\b", text, flags=re.IGNORECASE):
                    key = (term, ent_type)
                    if key not in seen:
                        seen.add(key)
                        found.append({"text": term, "label": ent_type})

        nlp = self._ensure_spacy()
        if nlp is not None and nlp.has_pipe("ner"):
            doc = nlp(text[:4000])
            for ent in doc.ents:
                if ent.label_ in {"ORG", "PRODUCT", "WORK_OF_ART"} and len(ent.text.strip()) >= 3:
                    key = (ent.text.strip(), ent.label_)
                    if key not in seen:
                        seen.add(key)
                        found.append({"text": ent.text.strip(), "label": ent.label_})
        return found[:25]


ml_registry = ModelRegistry()
