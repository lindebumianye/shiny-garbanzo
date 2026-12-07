# -*- coding: utf-8 -*-
"""通用：画面文字（蛊名标签）扫描器（三模式）。
模式一 中央下方标签区暖金细笔画水平行；模式二 主体中央暖金实心字形行；
模式三 主体中央暗色单字（三转第03组 026 事件后新增）。
模型偶发把 isolated {蛊名} 渲染成画面中央下方的汉字标签，v3 禁字后缀
并非 100% 可靠。此脚本在落盘后扫描「中央下方标签区」内水平排列的小字形簇，
供 08–11 组及全套收尾复用。"""
import os, sys, glob, cv2
import numpy as np
from PIL import Image

def scan(path, verbose=False):
    g = np.asarray(Image.open(path).convert("L")).astype(np.float32)
    H, W = g.shape
    y0, y1 = int(H*0.66), int(H*0.82)
    x0, x1 = int(W*0.25), int(W*0.75)
    roi = g[y0:y1, x0:x1]
    # 背景参考取该带上缘与两侧中位数
    bg = float(np.median(np.concatenate([roi[:8].ravel(), roi[:, :20].ravel(), roi[:, -20:].ravel()])))
    thr = max(58.0, bg + 45.0)
    m = (roi > thr).astype(np.uint8)*255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((2,2),np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    cand=[]
    for i in range(1,n):
        x,y,w,h,area = stats[i]
        # 汉字笔画：细高、面积不过大；排除墨迹/环纹那种宽大的亮团
        if 10 <= area <= 800 and 18 <= h <= 90 and 3 <= w <= 45 and h > w*0.6:
            cand.append((x+x0+w/2, y+y0+h/2, w, h, area))
    # 汉字标签：至少 4 个笔画块排在同一水平线上（y 标准差 < 10）
    hits=[]
    if len(cand) >= 4:
        cand.sort()
        for k in range(len(cand)-3):
            grp=cand[k:k+8]
            ys=[c[1] for c in grp]
            if len(grp)>=4 and np.std(ys)<10:
                xs=[c[0] for c in grp]
                if all(xs[j+1]-xs[j] > 4 for j in range(len(xs)-1)):
                    hits=grp; break
    if verbose:
        print(f"  bg={bg:.1f} thr={thr:.1f} 候选块={len(cand)} 判定={'★画面文字' if hits else '干净'}"
              + (f" bbox x{int(min(c[0] for c in hits))}-{int(max(c[0] for c in hits))}" if hits else ""))
    return bool(hits), hits, thr, bg

def text_bbox(path, hits):
    """由字形簇给出安全修复 mask 的 bbox（含抗锯齿余量）"""
    g = np.asarray(Image.open(path).convert("L")).astype(np.float32)
    H,W=g.shape
    xs=[c[0] for c in hits]; ys=[c[1] for c in hits]
    return (max(0,int(min(xs)-60)), max(0,int(min(ys)-22)),
            min(W,int(max(xs)+60)), min(H,int(max(ys)+22)))


def scan_center(path, verbose=False):
    """第二模式：主体中央的暖金色水平字形行。
    三转第01组 001 把「一钧之力」四个大字写在雾团正中央（y≈45%），
    落在原 scan() 的「中央下方标签区」之外，故补此检测。
    只认暖金色笔画（R>G>B 且 R-B>50），避开白色飞白；
    汉字是较大的连通块（非细笔画），用相对尺寸 + 同一水平窄带判定。"""
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    H, W = rgb.shape[:2]
    y0, y1 = int(H*0.30), int(H*0.62)
    x0, x1 = int(W*0.18), int(W*0.82)
    roi = rgb[y0:y1, x0:x1]
    R, G, B = roi[:,:,0], roi[:,:,1], roi[:,:,2]
    m = ((R>100)&(R<245)&(G>60)&(B<145)&(R>G*1.13)&(G>B*1.13)&(R-B>48)).astype(np.uint8)*255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((2,2),np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    cand=[]
    for i in range(1,n):
        x,y,w,h,area = stats[i]
        if area >= 200 and h >= H*0.02 and w >= W*0.012 and h <= H*0.30 and w <= W*0.30:
            cand.append((x+x0+w/2, y+y0+h/2, w, h, area))
    hits=[]
    cand.sort(key=lambda c:c[1])           # 按 y 中心
    for k in range(len(cand)):
        grp=[c for c in cand if abs(c[1]-cand[k][1]) < H*0.05]
        # 汉字是实心笔画块（面积大且彼此相近）；马鬃/琥珀高光多为小碎点，用面积门槛排除
        big=[c for c in grp if c[4] >= 700]
        if len(big) >= 4 and np.std([c[1] for c in big]) < H*0.02:
            big=sorted(big)                # 按 x 排序
            xs=[c[0] for c in big]
            if all(xs[j+1]-xs[j] > W*0.02 for j in range(len(xs)-1)):
                hits=big[:9]; break
    if verbose:
        print(f"  [中央模式] 候选块={len(cand)} 判定={'★画面文字' if hits else '干净'}", end="")
    return bool(hits), hits


def scan_dark_glyph(path, verbose=False):
    """第三模式：主体中央的【暗色单字】。
    三转第03组 026 情同骨肉蛊 把「情」字以近黑细笔画写在深灰骨片中央，
    既不是水平多字行，也不是暖金色 —— 模式一/二都抓不到。
    本模式找「局部 7×7 中值明显更暗、且围成近方形中等密度块」的连通域，
    专抓压在较亮主体上的暗色单字；卷纹/甲缝因长条形或密度不符被排除。"""
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    g = rgb.mean(axis=2); H, W = g.shape
    y0, y1 = int(H*0.28), int(H*0.66)
    x0, x1 = int(W*0.20), int(W*0.80)
    roi = g[y0:y1, x0:x1]
    med = cv2.medianBlur(roi.astype(np.uint8), 7).astype(float)
    dark = ((med-roi > 13) & (roi < 58)).astype(np.uint8)*255
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((2,2),np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(dark, 8)
    cand=[]
    for i in range(1,n):
        x,y,w,h,area = stats[i]
        if area < 120: continue
        ar = w/max(h,1)
        if 0.55 <= ar <= 1.7 and 25 <= w <= 150 and 25 <= h <= 150:
            dens = area/(w*h)
            # 真字笔画边缘对比强；inpaint 后的柔和暗区 / 石面颗粒对比弱
            sub = (med-roi)[y:y+h, x:x+w]
            if (0.10 <= dens <= 0.62 and sub.mean() > 5.0
                    and np.percentile(sub, 90) > 26.0):
                cand.append((x+x0+w/2, y+y0+h/2, w, h, area, dens))
    if verbose:
        print(f"  [暗字模式] 候选块={len(cand)} 判定={'★疑似暗字' if cand else '干净'}", end="")
    return bool(cand), cand


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv)>1 else "/data/workspace/三转/第03组"
    fs = sorted(glob.glob(os.path.join(d,"[0-9][0-9][0-9]_*.png")))
    print(f"扫描 {d}  共 {len(fs)} 张（三模式：下方标签行 / 中央暖金字形行 / 中央暗色单字）")
    bad=[]
    for f in fs:
        print(os.path.basename(f)[:3], end="")
        ok,hits,thr,bg = scan(f, verbose=True)
        ok2,hits2 = scan_center(f, verbose=True)
        ok3,hits3 = scan_dark_glyph(f, verbose=True)
        print()
        if ok: bad.append((os.path.basename(f), text_bbox(f,hits)))
        if ok2: bad.append((os.path.basename(f), "中央暖金模式命中"))
        if ok3: bad.append((os.path.basename(f), "中央暗字模式命中"))
    print("\n疑似画面文字：", bad if bad else "无")
