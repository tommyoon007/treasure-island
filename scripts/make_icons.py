#!/usr/bin/env python3
"""🏝️ 보물섬 PWA 아이콘 — 보물상자(보석·금화·금빛 발광) · 깊은 바다 남색 배경.
안드로이드 원형 마스킹 안전권(중앙 ~70%, 반지름 358/512) 안에 상자 전체가 들어오게 그린다."""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 2048          # work size
K = S / 1024.0    # scale from 1024 design space


def sc(*v):
    return [int(round(x * K)) for x in v]


def make():
    img = Image.new("RGB", (S, S), "#061224")
    # ── 배경: 방사형 바다 남색 그라디언트 ──
    grad = Image.new("RGB", (S, S))
    px = grad.load()
    cx, cy = 0.5, 0.47
    c1 = (24, 66, 108)   # 안쪽 밝은 바다
    c2 = (5, 16, 38)     # 바깥 깊은 바다
    for y in range(S):
        for x in range(0, S, 4):
            d = math.hypot(x / S - cx, y / S - cy) / 0.72
            t = max(0.0, min(1.0, d))
            t = t * t * (3 - 2 * t)
            col = (int(c1[0] + (c2[0] - c1[0]) * t), int(c1[1] + (c2[1] - c1[1]) * t), int(c1[2] + (c2[2] - c1[2]) * t))
            for k in range(4):
                if x + k < S:
                    px[x + k, y] = col
    img = grad
    d = ImageDraw.Draw(img, "RGBA")

    # 물결 하이라이트(아주 옅게)
    for i, yy in enumerate((842, 884, 930)):
        d.arc(sc(-260, yy, 260 + 1024, yy + 150), 200, 340, fill=(70, 140, 190, 36 - i * 8), width=int(10 * K))

    # ── 금빛 발광(상자 뒤) ──
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(sc(170, 200, 854, 780), fill=(255, 196, 74, 150))
    gd.ellipse(sc(300, 300, 724, 690), fill=(255, 225, 130, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=70 * K))
    img = Image.alpha_composite(img.convert("RGBA"), glow)

    # ── 레이어: 상자 ──
    chest = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chest)

    wood, wood_d, wood_l = (166, 106, 52, 255), (110, 66, 30, 255), (198, 136, 74, 255)
    gold, gold_d, gold_l = (244, 191, 63, 255), (176, 122, 26, 255), (255, 228, 140, 255)

    # 받침 그림자
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse(sc(250, 690, 774, 760), fill=(0, 8, 22, 150))
    chest = Image.alpha_composite(chest, sh.filter(ImageFilter.GaussianBlur(radius=18 * K)))
    cd = ImageDraw.Draw(chest)

    # 몸통
    cd.rounded_rectangle(sc(272, 520, 752, 716), radius=int(26 * K), fill=wood, outline=wood_d, width=int(8 * K))
    # 몸통 플랭크 음영
    cd.rectangle(sc(280, 620, 744, 632), fill=(120, 72, 34, 150))
    cd.rectangle(sc(280, 672, 744, 682), fill=(120, 72, 34, 120))
    cd.rounded_rectangle(sc(284, 650, 740, 710), radius=int(20 * K), fill=(0, 0, 0, 0), outline=wood_d, width=0)
    # 몸통 위쪽 원근 하이라이트
    cd.rectangle(sc(286, 534, 738, 548), fill=(214, 152, 88, 90))

    # 뚜껑(반타원 돔)
    lid_mask = Image.new("L", (S, S), 0)
    lm = ImageDraw.Draw(lid_mask)
    lm.ellipse(sc(266, 372, 758, 660), fill=255)
    lm.rectangle(sc(0, 512 * K, S, S), fill=0)          # 반타원
    lid = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lid)
    ld.ellipse(sc(266, 372, 758, 660), fill=wood_l)
    # 돔 안쪽 음영(아래로 갈수록 어둡게)
    for i in range(60):
        y = int((400 + i * 2.0) * K)
        ld.rectangle(sc(260, y, 766, y + int(2.2 * K) + 1), fill=(110, 66, 30, int(5 + i * 2.3)))
    # 돔 플랭크 선
    for yy in (430, 462, 492):
        ld.arc(sc(290, yy - 60, 734, yy + 120), 200, 340, fill=(120, 72, 34, 130), width=int(6 * K))
    lid = Image.composite(lid, Image.new("RGBA", (S, S), (0, 0, 0, 0)), lid_mask)
    chest = Image.alpha_composite(chest, lid)
    cd = ImageDraw.Draw(chest)

    # 뚜껑 금띠(세로 3줄, 돔 모양 따라) — 마스크로 자름
    band_mask = Image.new("L", (S, S), 0)
    bmd = ImageDraw.Draw(band_mask)
    for x0, x1 in ((322, 366), (480, 544), (658, 702)):
        bmd.rectangle(sc(x0, 360, x1, 520), fill=255)
    bands = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bands)
    for x0, x1 in ((322, 366), (480, 544), (658, 702)):
        bd.rectangle(sc(x0, 360, x1, 520), fill=gold)
        bd.rectangle(sc(x0, 360, x0 + 10, 520), fill=gold_l)
        bd.rectangle(sc(x1 - 9, 360, x1, 520), fill=gold_d)
    bands = Image.composite(bands, Image.new("RGBA", (S, S), (0, 0, 0, 0)), lid_mask)
    chest = Image.alpha_composite(chest, bands)
    cd = ImageDraw.Draw(chest)
    cd.ellipse(sc(266, 372, 758, 660), outline=wood_d, width=int(8 * K))
    # 반타원 아래는 다시 잘라 테두리 제거
    cd.rectangle(sc(240, 514, 784, 560), fill=(0, 0, 0, 0))
    chest2 = Image.composite(chest, Image.new("RGBA", (S, S), (0, 0, 0, 0)),
                             Image.eval(lid_mask, lambda v: v))
    # 몸통 부분은 lid_mask 밖이므로 다시 합침
    body_only = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bod = ImageDraw.Draw(body_only)
    bod.rounded_rectangle(sc(272, 520, 752, 716), radius=int(26 * K), fill=wood, outline=wood_d, width=int(8 * K))
    bod.rectangle(sc(280, 620, 744, 632), fill=(120, 72, 34, 150))
    bod.rectangle(sc(280, 672, 744, 682), fill=(120, 72, 34, 120))
    bod.rectangle(sc(286, 534, 738, 548), fill=(214, 152, 88, 90))
    # 몸통 금띠
    for x0, x1 in ((322, 366), (658, 702)):
        bod.rectangle(sc(x0, 520, x1, 716), fill=gold)
        bod.rectangle(sc(x0, 520, x0 + 10, 716), fill=gold_l)
        bod.rectangle(sc(x1 - 9, 520, x1, 716), fill=gold_d)
    # 모서리 금장
    for (x0, y0) in ((272, 520), (752 - 44, 520), (272, 716 - 44), (752 - 44, 716 - 44)):
        bod.rounded_rectangle(sc(x0, y0, x0 + 44, y0 + 44), radius=int(12 * K), fill=gold_l, outline=gold_d, width=int(5 * K))
    # 리벳
    for x0 in (344, 680):
        for yy in (556, 606, 656, 702):
            bod.ellipse(sc(x0 - 6, yy - 6, x0 + 6, yy + 6), fill=gold_l, outline=gold_d, width=int(2 * K))
    chest = Image.alpha_composite(chest2, body_only)
    cd = ImageDraw.Draw(chest)

    # ── 열린 틈: 어두운 속 + 금화·보석 빛 ──
    cd.rounded_rectangle(sc(300, 498, 724, 544), radius=int(20 * K), fill=(46, 26, 8, 255))
    for i, (x0, r) in enumerate(((350, 20), (410, 24), (470, 19), (540, 25), (600, 21), (660, 23))):
        cd.ellipse(sc(x0 - r, 506 - r * 0.5, x0 + r, 506 + r * 1.1), fill=gold_l if i % 2 else gold)
        cd.ellipse(sc(x0 - r + 5, 506 - r * 0.5 + 4, x0 + r - 16, 506 - r * 0.5 + 14), fill=(255, 246, 200, 220))
    # 보석(틈 안)
    cd.polygon([tuple(sc(440, 500)), tuple(sc(462, 520)), tuple(sc(440, 540)), tuple(sc(418, 520))], fill=(70, 214, 232, 255))
    cd.polygon([tuple(sc(590, 502)), tuple(sc(610, 520)), tuple(sc(590, 538)), tuple(sc(570, 520))], fill=(236, 84, 108, 255))

    # ── 잠금장치 ──
    cd.rounded_rectangle(sc(470, 500, 554, 596), radius=int(18 * K), fill=gold, outline=gold_d, width=int(6 * K))
    cd.rounded_rectangle(sc(478, 508, 546, 530), radius=int(10 * K), fill=gold_l)
    cd.ellipse(sc(498, 534, 526, 562), fill=(58, 34, 10, 255))
    cd.polygon([tuple(sc(505, 556)), tuple(sc(519, 556)), tuple(sc(524, 586)), tuple(sc(500, 586))], fill=(58, 34, 10, 255))

    # ── 흘러나온 금화 더미(양쪽 아래) ──
    coins = [(742, 706, 30), (786, 726, 24), (704, 730, 26), (752, 748, 22),
             (282, 706, 30), (238, 726, 24), (320, 730, 26), (272, 748, 22)]
    for (x0, y0, r) in coins:
        cd.ellipse(sc(x0 - r, y0 - r, x0 + r, y0 + r), fill=gold_d)
        cd.ellipse(sc(x0 - r, y0 - r - 5, x0 + r, y0 + r - 5), fill=gold)
        cd.ellipse(sc(x0 - r + 7, y0 - r, x0 + r - 7, y0 + r - 14), fill=gold_l)
    # 보석(앞쪽)
    cd.ellipse(sc(636, 664, 686, 714), fill=(60, 208, 228, 255))
    cd.ellipse(sc(648, 672, 672, 692), fill=(190, 246, 252, 255))
    cd.ellipse(sc(336, 664, 386, 714), fill=(232, 76, 104, 255))
    cd.ellipse(sc(348, 672, 372, 692), fill=(255, 190, 200, 255))

    img = Image.alpha_composite(img, chest)

    # ── 반짝임 ──
    spark = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spark)

    def star(x, y, r, col=(255, 240, 180, 235)):
        sd.polygon([(x * K, (y - r) * K), ((x + r * 0.26) * K, (y - r * 0.26) * K),
                    ((x + r) * K, y * K), ((x + r * 0.26) * K, (y + r * 0.26) * K),
                    (x * K, (y + r) * K), ((x - r * 0.26) * K, (y + r * 0.26) * K),
                    ((x - r) * K, y * K), ((x - r * 0.26) * K, (y - r * 0.26) * K)], fill=col)

    for (x, y, r) in ((236, 300, 26), (792, 268, 20), (822, 470, 14), (196, 512, 14), (560, 250, 16), (396, 300, 12)):
        star(x, y, r)
    img = Image.alpha_composite(img, spark)

    final = img.convert("RGB")
    for size, name in ((512, "icon-512.png"), (192, "icon-192.png"), (180, "apple-touch-icon.png")):
        final.resize((size, size), Image.LANCZOS).save(os.path.join(ROOT, name), optimize=True)
    # 미리보기(원형 마스크 안전권 확인)
    prev = final.resize((512, 512), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 511, 511), fill=255)
    out = Image.new("RGBA", (512, 512), (20, 20, 24, 255))
    out.paste(prev, (0, 0), mask)
    out.convert("RGB").save(os.path.join(ROOT, "icon-mask-preview.png"))
    print("icons written")


if __name__ == "__main__":
    make()
