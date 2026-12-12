#!/usr/bin/env python3
"""Rebuild the bundled LiteRT E5-small INT8 Dynamic model with 128-token inputs.

The Android app already ships the converted weights. Run this script only when
the model needs to be regenerated.
"""

from pathlib import Path

import torch
from litert_quantizer import Quantizer
from litert_torch import convert
from transformers import AutoModel


class E5Encoder(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask):
        hidden = self.model(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        summed = (hidden * mask).sum(dim=1)
        counts = mask.sum(dim=1).clamp(min=1e-9)
        embedding = summed / counts
        return torch.nn.functional.normalize(embedding, p=2, dim=1)


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "build" / "e5"
    out.mkdir(parents=True, exist_ok=True)
    model = AutoModel.from_pretrained(
        "intfloat/multilingual-e5-small",
        revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
    ).eval()
    wrapper = E5Encoder(model).eval()
    ids = torch.ones(1, 128, dtype=torch.int64)
    mask = torch.ones(1, 128, dtype=torch.int64)
    edge = convert(wrapper, (ids, mask))
    float_path = out / "e5-small-fp32-128.tflite"
    edge.export(str(float_path))
    quantized = Quantizer(str(float_path), quantization_recipe="dynamic_wi8_afp32")
    quantized.quantize(serialize_to_path=str(out / "e5-small-int8-dynamic-128.tflite"))
    print(out / "e5-small-int8-dynamic-128.tflite")


if __name__ == "__main__":
    main()
