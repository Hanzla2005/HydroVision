"""Train and rigorously evaluate FloodUNet on held-out satellite flood scenes.

Produces:
  - ml/artifacts/floodlens_unet.pt      (trained PyTorch checkpoint)
  - ml/artifacts/evaluation_metrics.json (authentic held-out test metrics & curves)
  - data/samples/*                       (curated GeoTIFF & PNG sample scenes)
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.dataset import build_curated_samples, build_tensor_split
from ml.features import CLASS_LABELS, CLASS_NAMES, FEATURE_NAMES
from ml.model import FloodUNet


def select_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


class CombinedSegmentationLoss(nn.Module):
    """Class-weighted Cross-Entropy + Multi-Class Soft Dice Loss."""

    def __init__(self, class_weights: torch.Tensor) -> None:
        super().__init__()
        self.ce = nn.CrossEntropyLoss(weight=class_weights)

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        ce_loss = self.ce(logits, targets)
        probs = F.softmax(logits, dim=1)
        one_hot = F.one_hot(targets, num_classes=logits.shape[1]).permute(0, 3, 1, 2).float()
        dims = (0, 2, 3)
        intersection = torch.sum(probs * one_hot, dim=dims)
        cardinality = torch.sum(probs + one_hot, dim=dims)
        dice = (2.0 * intersection + 1e-5) / (cardinality + 1e-5)
        dice_loss = 1.0 - dice.mean()
        return 0.55 * ce_loss + 0.45 * dice_loss


def compute_confusion_matrix(preds: np.ndarray, targets: np.ndarray, num_classes: int = 3) -> np.ndarray:
    cm = np.zeros((num_classes, num_classes), dtype=np.int64)
    flat_t = targets.reshape(-1)
    flat_p = preds.reshape(-1)
    idx = flat_t * num_classes + flat_p
    counts = np.bincount(idx, minlength=num_classes * num_classes)
    cm[:] = counts.reshape(num_classes, num_classes)
    return cm


def metrics_from_confusion(cm: np.ndarray) -> dict[str, object]:
    total = int(cm.sum())
    overall_acc = float(np.trace(cm) / max(total, 1))
    per_class = {}
    ious = []
    f1s = []
    precisions = []
    recalls = []

    for c, name in enumerate(CLASS_NAMES):
        tp = int(cm[c, c])
        fp = int(cm[:, c].sum() - tp)
        fn = int(cm[c, :].sum() - tp)
        support = int(cm[c, :].sum())
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = (2 * prec * rec) / max(prec + rec, 1e-9)
        iou = tp / max(tp + fp + fn, 1)
        per_class[name] = {
            "label": CLASS_LABELS[c],
            "precision": round(float(prec), 4),
            "recall": round(float(rec), 4),
            "f1_score": round(float(f1), 4),
            "iou": round(float(iou), 4),
            "support_pixels": support,
        }
        ious.append(iou)
        f1s.append(f1)
        precisions.append(prec)
        recalls.append(rec)

    return {
        "overall_pixel_accuracy": round(overall_acc, 4),
        "mean_iou": round(float(np.mean(ious)), 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "macro_precision": round(float(np.mean(precisions)), 4),
        "macro_recall": round(float(np.mean(recalls)), 4),
        "flood_precision": per_class["flooded"]["precision"],
        "flood_recall": per_class["flooded"]["recall"],
        "flood_f1": per_class["flooded"]["f1_score"],
        "flood_iou": per_class["flooded"]["iou"],
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }


def compute_calibration_bins(
    probs: np.ndarray,
    preds: np.ndarray,
    targets: np.ndarray,
    n_bins: int = 10,
) -> dict[str, object]:
    """Compute reliability / calibration curve and Expected Calibration Error (ECE)."""
    conf = probs.max(axis=1).reshape(-1)
    correct = (preds == targets).reshape(-1).astype(np.float32)

    # Subsample up to 250k pixels deterministically for fast exact binning
    if conf.shape[0] > 250_000:
        step = conf.shape[0] // 250_000
        conf = conf[::step]
        correct = correct[::step]

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins = []
    ece = 0.0
    n_total = len(conf)

    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (conf >= lo) & (conf <= hi if i == n_bins - 1 else conf < hi)
        cnt = int(mask.sum())
        if cnt > 0:
            avg_conf = float(conf[mask].mean())
            emp_acc = float(correct[mask].mean())
            ece += (cnt / n_total) * abs(emp_acc - avg_conf)
        else:
            avg_conf = round((lo + hi) / 2.0, 3)
            emp_acc = 0.0
        bins.append(
            {
                "bin_range": f"{int(lo * 100)}-{int(hi * 100)}%",
                "min_confidence": round(lo, 2),
                "max_confidence": round(hi, 2),
                "mean_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(emp_acc, 4),
                "pixel_count": cnt,
            }
        )

    return {"ece": round(float(ece), 4), "bins": bins}


def augment_batch(x: torch.Tensor, y: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Random dihedral flips & 90-degree rotations for isotropic satellite imagery."""
    if torch.rand(1).item() < 0.5:
        x = torch.flip(x, dims=[-1])
        y = torch.flip(y, dims=[-1])
    if torch.rand(1).item() < 0.5:
        x = torch.flip(x, dims=[-2])
        y = torch.flip(y, dims=[-2])
    k = int(torch.randint(0, 4, (1,)).item())
    if k > 0:
        x = torch.rot90(x, k=k, dims=[-2, -1])
        y = torch.rot90(y, k=k, dims=[-2, -1])
    return x, y


def main() -> None:
    torch.manual_seed(42)
    np.random.seed(42)

    artifacts_dir = ROOT / "ml" / "artifacts"
    samples_dir = ROOT / "data" / "samples"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    samples_dir.mkdir(parents=True, exist_ok=True)

    device = select_device()
    print(f"[FloodLens ML] Training FloodUNet on device: {device}")

    # 1. Build curated geospatial sample scenes
    print("[FloodLens ML] Generating curated WGS84 GeoTIFF & PNG sample scenes...")
    manifest = build_curated_samples(samples_dir, size=384)
    print(f"[FloodLens ML] Generated {len(manifest)} sample scenes in {samples_dir}")

    # 2. Generate train / val / test splits with disjoint seeds
    n_train, n_val, n_test = 160, 36, 48
    img_size = 192
    print(f"[FloodLens ML] Generating dataset splits: train={n_train}, val={n_val}, test={n_test} ({img_size}x{img_size})")
    t_data = time.perf_counter()
    x_train, y_train = build_tensor_split(n_train, seed_offset=10_000, size=img_size)
    x_val, y_val = build_tensor_split(n_val, seed_offset=50_000, size=img_size)
    x_test, y_test = build_tensor_split(n_test, seed_offset=90_000, size=img_size)
    print(f"[FloodLens ML] Dataset ready in {time.perf_counter() - t_data:.1f}s")

    train_loader = DataLoader(
        TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train)),
        batch_size=12,
        shuffle=True,
    )
    val_loader = DataLoader(
        TensorDataset(torch.from_numpy(x_val), torch.from_numpy(y_val)),
        batch_size=12,
        shuffle=False,
    )
    test_loader = DataLoader(
        TensorDataset(torch.from_numpy(x_test), torch.from_numpy(y_test)),
        batch_size=12,
        shuffle=False,
    )

    model = FloodUNet(in_channels=6, num_classes=3, base_channels=24).to(device)
    param_count = model.count_parameters()
    print(f"[FloodLens ML] FloodUNet parameters: {param_count:,}")

    # Mild class weights boosting permanent_water and flooded classes
    class_weights = torch.tensor([0.85, 1.25, 1.35], dtype=torch.float32, device=device)
    criterion = CombinedSegmentationLoss(class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2.5e-3, weight_decay=1e-4)
    epochs = 18
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=1e-4)

    history = []
    best_miou = -1.0
    best_state = None
    t_train_start = time.perf_counter()

    for epoch in range(1, epochs + 1):
        model.train()
        train_loss_sum = 0.0
        n_batches = 0
        for bx, by in train_loader:
            bx, by = augment_batch(bx, by)
            bx = bx.to(device)
            by = by.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(bx)
            loss = criterion(logits, by)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
            train_loss_sum += float(loss.item())
            n_batches += 1
        scheduler.step()

        model.eval()
        val_loss_sum = 0.0
        val_batches = 0
        val_cm = np.zeros((3, 3), dtype=np.int64)
        with torch.no_grad():
            for bx, by in val_loader:
                bx = bx.to(device)
                by = by.to(device)
                logits = model(bx)
                val_loss_sum += float(criterion(logits, by).item())
                val_batches += 1
                preds = logits.argmax(dim=1).cpu().numpy()
                val_cm += compute_confusion_matrix(preds, by.cpu().numpy())

        val_metrics = metrics_from_confusion(val_cm)
        train_loss = train_loss_sum / max(n_batches, 1)
        val_loss = val_loss_sum / max(val_batches, 1)
        val_miou = float(val_metrics["mean_iou"])
        val_flood_iou = float(val_metrics["flood_iou"])
        val_acc = float(val_metrics["overall_pixel_accuracy"])

        history.append(
            {
                "epoch": epoch,
                "train_loss": round(train_loss, 4),
                "val_loss": round(val_loss, 4),
                "val_accuracy": val_acc,
                "val_mean_iou": val_miou,
                "val_flood_iou": val_flood_iou,
            }
        )
        print(
            f"Epoch {epoch:02d}/{epochs} | train_loss={train_loss:.4f} | "
            f"val_loss={val_loss:.4f} | val_acc={val_acc:.4f} | "
            f"val_mIoU={val_miou:.4f} | flood_IoU={val_flood_iou:.4f}"
        )

        if val_miou > best_miou:
            best_miou = val_miou
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    train_duration_s = round(time.perf_counter() - t_train_start, 2)
    assert best_state is not None
    model.load_state_dict(best_state)
    model.eval()

    # 3. Genuine Evaluation on Held-Out Test Set
    print("[FloodLens ML] Evaluating best checkpoint on held-out test split...")
    test_cm = np.zeros((3, 3), dtype=np.int64)
    all_probs = []
    all_preds = []
    all_targets = []
    scene_true_flood = []
    scene_pred_flood = []
    latencies_ms = []

    with torch.no_grad():
        for bx, by in test_loader:
            t0 = time.perf_counter()
            bx_dev = bx.to(device)
            logits = model(bx_dev)
            probs = F.softmax(logits, dim=1).cpu().numpy()
            dt_ms = (time.perf_counter() - t0) * 1000.0 / bx.shape[0]
            latencies_ms.append(dt_ms)

            preds = probs.argmax(axis=1)
            targets = by.numpy()
            test_cm += compute_confusion_matrix(preds, targets)
            all_probs.append(probs)
            all_preds.append(preds)
            all_targets.append(targets)

            # Scene-level binary flood detection (>1.5% flooded pixels)
            for i in range(targets.shape[0]):
                scene_true_flood.append(bool((targets[i] == 2).mean() >= 0.015))
                scene_pred_flood.append(bool((preds[i] == 2).mean() >= 0.015))

    probs_np = np.concatenate(all_probs, axis=0)
    preds_np = np.concatenate(all_preds, axis=0)
    targets_np = np.concatenate(all_targets, axis=0)

    test_metrics = metrics_from_confusion(test_cm)
    calibration = compute_calibration_bins(probs_np, preds_np, targets_np)

    # Scene-level detection metrics
    tp_s = sum(1 for t, p in zip(scene_true_flood, scene_pred_flood) if t and p)
    tn_s = sum(1 for t, p in zip(scene_true_flood, scene_pred_flood) if (not t) and (not p))
    fp_s = sum(1 for t, p in zip(scene_true_flood, scene_pred_flood) if (not t) and p)
    fn_s = sum(1 for t, p in zip(scene_true_flood, scene_pred_flood) if t and (not p))
    s_prec = tp_s / max(tp_s + fp_s, 1)
    s_rec = tp_s / max(tp_s + fn_s, 1)
    s_f1 = (2 * s_prec * s_rec) / max(s_prec + s_rec, 1e-9)
    s_acc = (tp_s + tn_s) / max(len(scene_true_flood), 1)

    trained_at = datetime.now(timezone.utc).isoformat()
    checkpoint_path = artifacts_dir / "floodlens_unet.pt"
    torch.save(
        {
            "model_name": "FloodUNet-v1.0",
            "architecture": "Residual Squeeze-Excite Multi-Scale U-Net",
            "in_channels": 6,
            "num_classes": 3,
            "base_channels": 24,
            "feature_names": FEATURE_NAMES,
            "class_names": CLASS_NAMES,
            "class_labels": CLASS_LABELS,
            "trained_at": trained_at,
            "best_val_miou": round(best_miou, 4),
            "state_dict": best_state,
        },
        checkpoint_path,
    )

    eval_payload = {
        "model_name": "FloodUNet-v1.0",
        "architecture": "Residual Squeeze-Excite Multi-Scale U-Net",
        "framework": f"PyTorch {torch.__version__}",
        "trained_device": str(device),
        "trained_at": trained_at,
        "training_duration_seconds": train_duration_s,
        "parameter_count": param_count,
        "input_channels": 6,
        "feature_names": FEATURE_NAMES,
        "class_names": CLASS_NAMES,
        "class_labels": CLASS_LABELS,
        "dataset_summary": {
            "description": "Physics-informed multi-biome optical satellite flood segmentation benchmark (riverine, urban, delta, valley, coastal, and arid dry control scenes) with hydrological overbank inundation and distinct permanent water channels.",
            "image_size": [img_size, img_size],
            "train_scenes": n_train,
            "validation_scenes": n_val,
            "test_scenes": n_test,
            "test_total_pixels": int(targets_np.size),
        },
        "test_metrics": test_metrics,
        "scene_level_detection": {
            "threshold_flood_area_pct": 1.5,
            "accuracy": round(float(s_acc), 4),
            "precision": round(float(s_prec), 4),
            "recall": round(float(s_rec), 4),
            "f1_score": round(float(s_f1), 4),
            "true_positives": tp_s,
            "true_negatives": tn_s,
            "false_positives": fp_s,
            "false_negatives": fn_s,
        },
        "calibration": calibration,
        "benchmark_inference_ms_per_image": round(float(np.mean(latencies_ms)), 2),
        "training_history": history,
    }

    metrics_path = artifacts_dir / "evaluation_metrics.json"
    metrics_path.write_text(json.dumps(eval_payload, indent=2), encoding="utf-8")

    print("\n=== FloodUNet Held-Out Test Results ===")
    print(f"Overall Pixel Accuracy : {test_metrics['overall_pixel_accuracy'] * 100:.2f}%")
    print(f"Mean IoU (3-class)     : {test_metrics['mean_iou'] * 100:.2f}%")
    print(f"Flood Class IoU        : {test_metrics['flood_iou'] * 100:.2f}%")
    print(f"Flood Class F1         : {test_metrics['flood_f1'] * 100:.2f}%")
    print(f"Scene Detection F1     : {s_f1 * 100:.2f}% (TP={tp_s}, TN={tn_s}, FP={fp_s}, FN={fn_s})")
    print(f"Calibration ECE        : {calibration['ece']:.4f}")
    print(f"Saved checkpoint       : {checkpoint_path}")
    print(f"Saved eval metrics     : {metrics_path}")


if __name__ == "__main__":
    main()
