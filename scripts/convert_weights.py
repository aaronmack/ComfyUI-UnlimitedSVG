import argparse
import re
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file

parser = argparse.ArgumentParser(description="Repack baidu/Unlimited-SVG into a single ComfyUI text encoder file.")
parser.add_argument("model_dir", help="folder with the Hugging Face files (model-*.safetensors, tokenizer.json)")
parser.add_argument("output", help="output .safetensors, e.g. ComfyUI/models/text_encoders/unlimited_svg.safetensors")
args = parser.parse_args()

model_dir = Path(args.model_dir)
source = {}
for shard in sorted(model_dir.glob("model*.safetensors")):
    source.update(load_file(shard))

out = {}
experts = {}
for key, value in source.items():
    if key == "lm_head.weight":
        out["model.lm_head.weight"] = value
    elif match := re.fullmatch(r"model\.layers\.(\d+)\.mlp\.experts\.(\d+)\.(gate|up|down)_proj\.weight", key):
        experts[(int(match[1]), match[3], int(match[2]))] = value
    elif key.startswith("model.sam_model."):
        key = key.replace("model.sam_model.", "vision.sam.").replace(".mlp.lin", ".lin").replace("patch_embed.proj.", "patch_embed.")
        out[key] = value
    elif key.startswith("model.vision_model.transformer."):
        key = key.replace("model.vision_model.transformer.", "vision.clip.encoder.")
        if ".qkv_proj." in key:
            for name, part in zip("qkv", value.chunk(3)):
                out[key.replace("qkv_proj", name + "_proj")] = part.clone()
        else:
            out[key] = value
    elif key == "model.vision_model.embeddings.class_embedding":
        out["vision.clip.class_embedding"] = value
    elif key == "model.vision_model.embeddings.position_embedding.weight":
        out["vision.clip.position_embedding"] = value
    elif key.startswith("model.vision_model.pre_layrnorm."):
        out[key.replace("model.vision_model.", "vision.clip.")] = value
    elif key.startswith("model.vision_model.embeddings."):
        continue
    elif key.startswith("model.projector.layers."):
        out[key.replace("model.projector.layers.", "vision.projector.")] = value
    elif key == "model.image_newline":
        out["vision.image_newline"] = value
    elif key == "model.view_seperator":
        out["vision.view_separator"] = value
    else:
        out[key] = value

layers = sorted({layer for layer, _, _ in experts})
count = 1 + max(index for _, _, index in experts)
for layer in layers:
    gate_up = [torch.cat((experts[(layer, "gate", i)], experts[(layer, "up", i)])) for i in range(count)]
    out[f"model.layers.{layer}.mlp.experts.gate_up_proj.weight"] = torch.stack(gate_up)
    out[f"model.layers.{layer}.mlp.experts.down_proj.weight"] = torch.stack([experts[(layer, "down", i)] for i in range(count)])

out["tokenizer_json"] = torch.frombuffer(bytearray((model_dir / "tokenizer.json").read_bytes()), dtype=torch.uint8)

Path(args.output).parent.mkdir(parents=True, exist_ok=True)
save_file(out, args.output)
print(f"saved {len(out)} tensors to {args.output}")
