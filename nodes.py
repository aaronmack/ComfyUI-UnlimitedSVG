import logging
import re
from io import BytesIO
from types import SimpleNamespace
from xml.etree import ElementTree

import comfy.sd
import comfy.utils
import folder_paths
from comfy_api.latest import io
from comfy_api.latest._util.image_types import SVG
from comfy_extras.nodes_textgen import _generate_text

from .unlimited_svg import IMAGE_SIZE, UnlimitedSVGTokenizer, fit_box, te

TAG = re.compile(r'''<(/?)([A-Za-z][\w:.-]*)(?:[^<>"']|"[^"]*"|'[^']*')*?(/?)>''')


def load_clip(path):
    sd = comfy.utils.load_torch_file(path, safe_load=True)
    if "tokenizer_json" not in sd or "vision.sam.pos_embed" not in sd:
        raise ValueError("Not an Unlimited SVG model file. Convert the original weights with scripts/convert_weights.py.")
    tokenizer_data = {"unlimited_svg_tokenizer_json": sd.pop("tokenizer_json").numpy().tobytes().decode("utf-8")}
    target = SimpleNamespace(params={}, clip=te(sd["model.norm.weight"].dtype), tokenizer=UnlimitedSVGTokenizer)
    return comfy.sd.CLIP(target, embedding_directory=folder_paths.get_folder_paths("embeddings"), tokenizer_data=tokenizer_data, parameters=comfy.utils.calculate_parameters(sd), state_dict=[sd])


def extract_svg(text):
    start = text.find("<svg")
    if start < 0:
        raise RuntimeError("The model did not write an SVG. Try another temperature or seed.")
    open_tags = []
    end = start
    for tag in TAG.finditer(text, start):
        end = tag.end()
        if tag[1]:
            open_tags.pop()
        elif not tag[3]:
            open_tags.append(tag[2])
        if not open_tags:
            break
    if open_tags:
        logging.warning("SVG stopped at max_length; closed %d open elements. Increase max_length for the full image.", len(open_tags))
    svg = text[start:end] + "".join(f"</{name}>" for name in reversed(open_tags))
    try:
        ElementTree.fromstring(svg)
    except ElementTree.ParseError as e:
        raise RuntimeError(f"The model wrote an invalid SVG ({e}). Try another temperature or seed.") from e
    return svg


def crop_canvas(svg, height, width):
    x, y, w, h = (v * 1024 / IMAGE_SIZE for v in fit_box(height, width, IMAGE_SIZE))
    root = re.match(r"<svg\b[^>]*>", svg).group()
    cropped = re.sub(r'(?<=\s)viewBox="[^"]*"', f'viewBox="{x:g} {y:g} {w:g} {h:g}"', root)
    cropped = re.sub(r'(?<=\s)width="[^"]*"', f'width="{width}"', cropped)
    cropped = re.sub(r'(?<=\s)height="[^"]*"', f'height="{height}"', cropped)
    return cropped + svg[len(root):]


class UnlimitedSVGLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="UnlimitedSVGLoader",
            display_name="Load Unlimited SVG Model",
            category="loaders",
            inputs=[io.Combo.Input("model_name", options=folder_paths.get_filename_list("text_encoders"))],
            outputs=[io.Clip.Output()],
        )

    @classmethod
    def execute(cls, model_name) -> io.NodeOutput:
        return io.NodeOutput(load_clip(folder_paths.get_full_path_or_raise("text_encoders", model_name)))


class UnlimitedSVGImageToSVG(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="UnlimitedSVGImageToSVG",
            display_name="Image to SVG (Unlimited SVG)",
            category="image",
            search_aliases=["vectorize", "trace", "svg"],
            inputs=[
                io.Clip.Input("clip"),
                io.Image.Input("image"),
                io.Int.Input("max_length", default=30000, min=1, max=32768, tooltip="Maximum number of tokens in the SVG."),
                io.Float.Input("temperature", default=0.0, min=0.0, max=2.0, step=0.01, tooltip="0 is deterministic. Keep 0-0.3 for diagrams, charts and CAD; use 0.5-0.8 for photos and natural scenes."),
                io.Int.Input("seed", default=0, min=0, max=0xffffffffffffffff, control_after_generate=True, tooltip="Used when temperature is above 0."),
            ],
            outputs=[io.SVG.Output()],
            hidden=[io.Hidden.unique_id],
        )

    @classmethod
    def execute(cls, clip, image, max_length, temperature, seed) -> io.NodeOutput:
        svgs = []
        for i in range(image.shape[0]):
            tokens = clip.tokenize("SVG:", images=[image[i:i + 1]])
            text = _generate_text(clip, tokens, cls.hidden.unique_id, do_sample=temperature > 0, max_length=max_length, temperature=temperature, top_k=0, top_p=1.0, min_p=0.0, repetition_penalty=1.0, seed=seed)
            svgs.append(BytesIO(crop_canvas(extract_svg(text), image.shape[1], image.shape[2]).encode("utf-8")))
        return io.NodeOutput(SVG(svgs))
