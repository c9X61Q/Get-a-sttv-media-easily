import os
import sys
import argparse
from PIL import Image
try:
    import pysstv.color as color_mod
except Exception:
    color_mod = None

# 支持的制式及其目标分辨率 (width, height)
MODE_INFO = {
    # Robot 系列
    "robot36": ("Robot36", (320, 240)),
    "robot72": ("Robot72", (320, 240)),

    # Martin 系列
    "martinm1": ("MartinM1", (320, 256)),
    "martinm2": ("MartinM2", (320, 256)),

    # Scottie 系列
    "scottie1": ("Scottie1", (320, 256)),
    "scottie2": ("Scottie2", (320, 256)),
    "scottiedx": ("ScottieDX", (320, 256)),

    # PD 系列
    "pd50":  ("PD50",  (320, 256)),
    "pd90":  ("PD90",  (320, 256)),
    "pd120": ("PD120", (640, 496)),
    "pd160": ("PD160", (512, 400)),
    "pd180": ("PD180", (640, 496)),
    "pd240": ("PD240", (640, 496)),
    "pd290": ("PD290", (800, 616)),
}

PAD_STRATEGIES = {
    "1": "左右填黑（优先高度）",
    "2": "上下填黑（优先宽度）",
    "3": "智能填充（等比缩放并在剩余方向填黑）",
    "4": "强制拉伸到目标尺寸（可能变形）",
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".webp"}

def list_modes():
    keys = list(MODE_INFO.keys())
    print("支持的模式：")
    for i, k in enumerate(keys, start=1):
        cls_name, (w, h) = MODE_INFO[k]
        print(f"  {i}. {cls_name:10s}   key='{k}'   -> {w}x{h}")
    print()

def choose_mode_interactive():
    list_modes()
    choice = input("选择模式（输入编号或 key，回车默认 'robot36'）: ").strip().lower()
    if choice == "":
        return "robot36"
    if choice.isdigit():
        idx = int(choice) - 1
        keys = list(MODE_INFO.keys())
        if 0 <= idx < len(keys):
            return keys[idx]
    if choice in MODE_INFO:
        return choice
    print("未识别输入，使用默认 'robot36'")
    return "robot36"

def ask_padding_strategy_interactive():
    print("\n图片与目标分辨率/比例不符时的处理方式：")
    for k, desc in PAD_STRATEGIES.items():
        print(f"  {k}. {desc}")
    choice = input("选择 1/2/3/4 （默认 3）: ").strip()
    if choice == "" or choice not in PAD_STRATEGIES:
        return "3"
    return choice

def resize_and_pad(img: Image.Image, target_w: int, target_h: int, strategy: str) -> Image.Image:
    iw, ih = img.size

    if strategy == "4":
        # 强制拉伸
        return img.resize((target_w, target_h), Image.LANCZOS)

    if strategy == "1":
        # 优先匹配高度
        scale = target_h / ih
        new_w = int(round(iw * scale))
        new_h = target_h
        if new_w > target_w:
            scale = target_w / iw
            new_w = target_w
            new_h = int(round(ih * scale))
    elif strategy == "2":
        # 优先匹配宽度
        scale = target_w / iw
        new_h = int(round(ih * scale))
        new_w = target_w
        if new_h > target_h:
            scale = target_h / ih
            new_h = target_h
            new_w = int(round(iw * scale))
    else:
        # 智能 - fit（等比缩放到能全部放入目标）
        scale = min(target_w / iw, target_h / ih)
        new_w = int(round(iw * scale))
        new_h = int(round(ih * scale))

    img_resized = img.resize((new_w, new_h), Image.LANCZOS)

    # 如果 resized 比 target 小则居中填黑，否则裁剪中心
    if new_w <= target_w and new_h <= target_h:
        background = Image.new("RGB", (target_w, target_h), (0,0,0))
        left = (target_w - new_w) // 2
        top = (target_h - new_h) // 2
        background.paste(img_resized, (left, top))
        return background
    else:
        left = max(0, (new_w - target_w) // 2)
        top = max(0, (new_h - target_h) // 2)
        right = left + target_w
        bottom = top + target_h
        cropped = img_resized.crop((left, top, right, bottom))
        return cropped

def get_sstv_class(cls_name: str):
    if color_mod is None:
        return None
    return getattr(color_mod, cls_name, None)

def ensure_rgb(img: Image.Image) -> Image.Image:
    if img.mode != "RGB":
        return img.convert("RGB")
    return img

def save_preview(img: Image.Image, input_path: str, mode_key: str, out_preview: str = None) -> str:
    base = os.path.splitext(os.path.basename(input_path))[0]
    if out_preview:
        preview_path = out_preview
    else:
        preview_path = f"{base}_{mode_key}_preview.png"
    img.save(preview_path)
    return preview_path

def encode_sstv(image_path: str, output_wav: str, mode_key: str, strategy: str, sample_rate: int = 44100, bits: int = 16, preview_path: str = None):
    if mode_key not in MODE_INFO:
        raise ValueError("未知模式 key: " + mode_key)
    cls_name, (target_w, target_h) = MODE_INFO[mode_key]

    # 打开图片
    img = Image.open(image_path)
    img = ensure_rgb(img)
    iw, ih = img.size
    print(f"原始图片尺寸: {iw}x{ih}  目标 ({cls_name}): {target_w}x{target_h}")

    # 判断是否需要调整
    if (iw, ih) != (target_w, target_h):
        print("图像大小与目标不符，将按选择策略进行处理...")
        img_final = resize_and_pad(img, target_w, target_h, strategy)
    else:
        img_final = img

    # 保存预览
    preview_saved = save_preview(img_final, image_path, mode_key, preview_path)
    print(f"已保存调整后预览图: {preview_saved}")

    # 获取 pysstv 类
    cls_ref = get_sstv_class(cls_name)
    if cls_ref is None:
        if color_mod is None:
            raise RuntimeError("无法导入 pysstv。请先运行: pip install pysstv")
        else:
            raise RuntimeError(f"pysstv 中未找到模式类 '{cls_name}' （pysstv 版本可能不同）")

    # 生成 wav
    try:
        sstv = cls_ref(img_final, sample_rate, bits)
        sstv.write_wav(output_wav)
    except Exception as e:
        raise RuntimeError(f"SSTV 编码失败：{e}")

    print(f"已生成 SSTV 音频: {output_wav}")

def choose_file_interactive():
    """
    列出当前目录下的文件并给出编号让用户选择。
    只列出文件（不列出目录），并标注常见图片文件扩展名。
    用户可以输入编号或直接输入路径/文件名。
    """
    cwd = os.getcwd()
    files = [f for f in os.listdir(cwd) if os.path.isfile(os.path.join(cwd, f))]
    if not files:
        print("当前目录没有文件，请提供路径或切换目录后重试。")
        return None

    # 显示文件并标注图片文件
    print("\n当前目录文件（编号选择）：")
    for i, fname in enumerate(files, start=1):
        ext = os.path.splitext(fname)[1].lower()
        tag = "IMG" if ext in IMAGE_EXTS else ""
        print(f"  {i:3d}. {fname} {tag}")
    print("  0. 取消 / 手动输入路径")
    choice = input("输入文件编号或直接输入路径/文件名（回车取消）: ").strip()
    if choice == "":
        return None
    if choice.isdigit():
        idx = int(choice)
        if idx == 0:
            manual = input("请输入文件路径（或回车取消）: ").strip()
            return manual if manual else None
        idx -= 1
        if 0 <= idx < len(files):
            return os.path.join(cwd, files[idx])
        else:
            print("编号超出范围。")
            return None
    # 非数字，按提供的字符串作为路径
    return choice

def parse_args():
    parser = argparse.ArgumentParser(description="将图片编码为 SSTV 音频（支持多种模式与填充策略）。若未提供输入文件则列出当前目录供选择。")
    parser.add_argument("input", nargs="?", help="输入图片路径（可选）。若不提供，将列出当前目录文件供选择。")
    parser.add_argument("output", nargs="?", help="输出 WAV 路径（可选）。若不提供将使用 <输入文件名>_out.wav")
    parser.add_argument("--mode", "-m", help="模式 key（如 robot36, martinm1, scottie1 等）。若未指定则进入交互选择。")
    parser.add_argument("--strategy", "-s", choices=["1","2","3","4"], help="填充/缩放策略 1/2/3/4（参见脚本说明）。未指定时交互选择。")
    parser.add_argument("--no-interactive", action="store_true", help="非交互模式：若未提供 mode/strategy 使用默认（mode=robot36, strategy=3）。若未提供输入文件则报错。")
    parser.add_argument("--preview", help="自定义预览文件路径（可选）")
    parser.add_argument("--samplerate", type=int, default=44100, help="采样率（默认 44100）")
    parser.add_argument("--bits", type=int, default=16, help="位深（默认 16）")
    return parser.parse_args()

def main():
    args = parse_args()

    # 输入文件处理：若命令行未提供则交互列出当前文件
    input_path = args.input
    if not input_path:
        if args.no_interactive:
            print("错误：未指定输入文件且启用了 --no-interactive。")
            sys.exit(2)
        selected = choose_file_interactive()
        if not selected:
            print("未选择文件，退出。")
            sys.exit(0)
        input_path = selected

    if not os.path.isfile(input_path):
        print("错误：找不到输入文件:", input_path)
        sys.exit(2)

    # 输出路径默认
    if args.output:
        output_wav = args.output
    else:
        base = os.path.splitext(os.path.basename(input_path))[0]
        output_wav = f"{base}_out.wav"

    # 模式选择
    mode_key = args.mode.lower() if args.mode else None
    if args.no_interactive:
        if not mode_key:
            mode_key = "robot36"
        strategy = args.strategy if args.strategy else "3"
    else:
        if not mode_key:
            mode_key = choose_mode_interactive()
        else:
            if mode_key not in MODE_INFO:
                print(f"警告：未知模式 '{mode_key}'，将在交互中选择。")
                mode_key = choose_mode_interactive()
        strategy = args.strategy if args.strategy else ask_padding_strategy_interactive()

    try:
        encode_sstv(input_path, output_wav, mode_key, strategy, sample_rate=args.samplerate, bits=args.bits, preview_path=args.preview)
    except Exception as e:
        print("发生错误：", e)
        sys.exit(1)

if __name__ == "__main__":
    main()