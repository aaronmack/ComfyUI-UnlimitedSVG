[English](README.md) | 中文

# ComfyUI-UnlimitedSVG

在 ComfyUI 里用百度的 [Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) 模型，把任意图片转成结构清晰、可以继续编辑的 SVG。

![示意图转 SVG](docs/compare_diagram.jpg)

![插画转 SVG](docs/compare_illustration.jpg)

文字、方框、箭头都会写成真正的 SVG 元素（`<text>`、`<path>`、`<circle>`），分好组、起好名字，可以直接编辑。

模型直接跑在 ComfyUI 自带的文本生成框架上：以 `CLIP` 模型的形式加载，显存由 ComfyUI 统一管理，输出可以直接接内置的 **Save SVG** 节点。

## 安装

把仓库克隆到 `ComfyUI/custom_nodes`，然后重启 ComfyUI：

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/jtydhr88/ComfyUI-UnlimitedSVG
```

## 模型

下载 [`unlimited_svg.safetensors`](https://huggingface.co/jtydhr88/Unlimited-SVG-ComfyUI/blob/main/unlimited_svg.safetensors)（6.7 GB），放到 `ComfyUI/models/text_encoders`。权重和分词器都在这个文件里。

想自己从原始权重生成这个文件：

1. 下载 [baidu/Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG)（`model-00001-of-000001.safetensors` 和 `tokenizer.json`），放在同一个文件夹里。
2. 用 ComfyUI 的 Python 运行转换脚本：

```bash
python custom_nodes/ComfyUI-UnlimitedSVG/scripts/convert_weights.py /path/to/Unlimited-SVG models/text_encoders/unlimited_svg.safetensors
```

## 节点

**Load Unlimited SVG Model**（`loaders`）加载转换好的文件，输出 `CLIP`。

**Image to SVG (Unlimited SVG)**（`image`）把一批图片逐张转成 SVG。

| 输入 | 含义 |
|---|---|
| `max_length` | SVG 最多生成多少个 token。复杂图片会用到一万以上。 |
| `temperature` | `0` 时结果固定。示意图、图表、CAD 用 `0`-`0.3`；照片和自然场景用 `0.5`-`0.8`。 |
| `seed` | `temperature` 大于 `0` 时生效。 |

把 `SVG` 输出接到 **Save SVG**。生成的 SVG 保持原图的宽高比和像素尺寸。

![工作流](docs/workflow.jpg)

现成的工作流在 `example_workflows/image_to_svg.json`。

## 使用提示

- 生成过程中，节点上会实时画出正在写的 SVG：

  ![实时预览](docs/live_preview.jpg)

- 照片类图片如果反复输出同样的形状，把 `temperature` 调高。
- 输出写到 `max_length` 时，节点会在停下的位置把 SVG 收尾，控制台给出警告；想要完整画面就把 `max_length` 调大。
- RTX 5090 上每秒约 55-65 个 token，占用约 9 GB 显存；一万二千 token 的 SVG 大约 4 分钟。
- 加载出来的模型也能接内置的 **Generate Text** 节点：连上图片，提示词写 `SVG:`，得到原始文本。

## 许可

MIT，与原模型一致。视觉编码器沿用 DeepSeek-OCR 的 DeepEncoder（SAM ViT-B + CLIP-L）。

第一个例子里的示意图是 Wikimedia Commons 上的 [Parliamentary monarchy diagram](https://commons.wikimedia.org/wiki/File:Parliamentary_monarchy_diagram.png)（公有领域）。
