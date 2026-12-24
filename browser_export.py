"""Export the trained detectors as one self-contained CPU graph per product."""

import argparse
import json
from pathlib import Path

import torch
import torch.nn.functional as F

import live


class Inspect(torch.nn.Module):
    def __init__(self, category):
        super().__init__()
        self.net = live.backbone()
        base, pc = live.models(category)
        for key in ("mean", "precision", "indices"):
            self.register_buffer(key, base[key])
        bank = pc["bank"]
        self.register_buffer("bank", bank)
        self.register_buffer(
            "neighbors", torch.cdist(bank, bank).topk(9, largest=False).indices
        )
        self.register_buffer("center", torch.tensor([0.485, 0.456, 0.406]))
        self.register_buffer("spread", torch.tensor([0.229, 0.224, 0.225]))
        # SciPy's default reflect boundary repeats each edge pixel.
        pad = torch.arange(16)
        self.register_buffer(
            "mirror", torch.cat([15 - pad, torch.arange(224), 223 - pad])
        )
        kernel = torch.exp(-torch.arange(-16, 17).float().square() / 32)
        self.register_buffer("kernel", (kernel / kernel.sum()).view(1, 1, 1, -1))

    def forward(self, pixels):
        x = ((pixels.float() / 255 - self.center) / self.spread).permute(0, 3, 1, 2)
        net = self.net
        a = net.layer1(net.maxpool(net.relu(net.bn1(net.conv1(x)))))
        b = net.layer2(a)
        c = net.layer3(b)
        patches = torch.cat(
            [F.avg_pool2d(a, 2), b, F.interpolate(c, scale_factor=2)], 1
        )
        delta = (
            patches[:, self.indices].flatten(2).transpose(1, 2) - self.mean
        ).transpose(0, 1)
        baseline = ((delta @ self.precision) * delta).sum(-1).clamp_min(0).sqrt()
        combined = torch.cat(
            [
                F.avg_pool2d(b, 3, 1, 1),
                F.interpolate(
                    F.avg_pool2d(c, 3, 1, 1),
                    size=28,
                    mode="bilinear",
                    align_corners=False,
                ),
            ],
            1,
        )
        features = combined.flatten(2).transpose(1, 2)[0]
        # Avoid expanding all 784 x 2048 distance pairs along the descriptor axis.
        squared = (
            features.square().sum(1, keepdim=True)
            + self.bank.square().sum(1)
            - 2 * (features @ self.bank.T)
        )
        nearest, indices = squared.min(1)
        distances = nearest.clamp_min(0).sqrt()
        peak, where = distances.max(0)
        support = self.bank[self.neighbors[indices[where]]]
        weight = (
            1 - torch.softmax((features[where] - support).square().sum(1).sqrt(), 0)[0]
        )
        maps = torch.stack([baseline.flatten(), distances]).view(2, 1, 28, 28)
        high = F.interpolate(maps, size=224, mode="bilinear", align_corners=False)
        h = F.conv2d(high.index_select(2, self.mirror), self.kernel.transpose(2, 3))
        heat = F.conv2d(h.index_select(3, self.mirror), self.kernel)
        scores = torch.stack([heat[0].max(), peak * weight])
        flat = heat.flatten(1)
        low = flat.min(1).values.view(2, 1, 1, 1)
        high = flat.max(1).values.view(2, 1, 1, 1)
        display = 255 * (heat - low) / (high - low).clamp_min(1e-8)
        return scores, F.interpolate(
            display, size=64, mode="bilinear", align_corners=False
        )


def export(path, category):
    model = Inspect(category).eval()
    torch.onnx.export(
        model,
        torch.zeros((1, 224, 224, 3), dtype=torch.uint8),
        str(path / f"{category}.onnx"),
        dynamo=False,
        opset_version=18,
        input_names=["pixels"],
        output_names=["scores", "maps"],
    )
    for kind in ("defect", "normal"):
        record = live.example(category, kind)
        (path / f"{category}-{kind}.json").write_text(json.dumps(record))
    print(category, "exported", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("categories", nargs="*")
    args = p.parse_args()
    path = args.output / "models"
    path.mkdir(parents=True, exist_ok=True)
    cats = args.categories or live.health()["categories"]
    for category in cats:
        export(path, category)
    (path / "index.json").write_text(json.dumps(dict(categories=cats, lab=True)))
