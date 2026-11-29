"""CPU smoke tests for the three bundled checkpoints; not clinical validation."""
import json
from pathlib import Path
import sys

import numpy as np
import torch
from torch import nn
from torchvision import models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pbs import load_morphology_model, decode_image, segment_smear, classify_cells


def main():
    data = ROOT / "dashboard_data"
    torch.set_num_threads(2)
    metrics = json.loads((data / "metrics.json").read_text())
    meta = json.loads((data / "reg_meta.json").read_text())
    for filename, outputs in [("best_model.pth", len(metrics["class_names"])),
                              ("best_reg_model.pth", len(meta["target_fields"]))]:
        model = models.resnet34(weights=None)
        model.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(model.fc.in_features, outputs))
        model.load_state_dict(torch.load(data / filename, map_location="cpu", weights_only=True), strict=True)
        model.eval()
        with torch.inference_mode():
            image = torch.zeros(1, 3, 224, 224)
            views = [image, torch.flip(image, [3]), torch.flip(image, [2]), torch.flip(image, [2, 3])]
            result = torch.stack([model(view) for view in views]).mean(0)
        assert result.shape == (1, outputs) and torch.isfinite(result).all()
        print(f"PASS: {filename} -> {tuple(result.shape)}")
        del model
    model, evaluation = load_morphology_model()
    image = decode_image((data / "pbs_example.jpg").read_bytes())
    _, _, cells = segment_smear(image)
    assert cells
    predictions = classify_cells(model, [cell.crop for cell in cells])
    assert len(predictions) == len(cells)
    assert all(0 <= label < 9 and np.isfinite(score) and 0 <= score <= 1 for label, score in predictions)
    print(f"PASS: pbs_morphology.pth -> {len(predictions)} candidate predictions")
    print(f"Saved macro F1: {evaluation['macro_f1']:.3f}; balanced accuracy: {evaluation['balanced_accuracy']:.1%}")


if __name__ == "__main__":
    main()
