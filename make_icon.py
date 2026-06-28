"""生成 app.ico（深蓝圆角 + 金色"面" + 青色实时点）。

仓库已自带 app.ico，一般无需运行。想自定义图标时再跑：
    pip install pillow
    python make_icon.py
（仅生成图标用到 Pillow，程序运行本身不需要它。）
"""
from PIL import Image, ImageDraw, ImageFont

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([6, 6, S - 6, S - 6], radius=52,
                    fill=(30, 42, 68, 255), outline=(120, 140, 180, 140), width=4)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 150)
except Exception:
    font = ImageFont.truetype("C:/Windows/Fonts/simhei.ttf", 150)
d.text((S / 2, S / 2 + 8), "面", font=font, fill=(255, 212, 127, 255), anchor="mm")
d.ellipse([40, 40, 72, 72], fill=(127, 209, 255, 255))

img.save("app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("app.ico generated")
