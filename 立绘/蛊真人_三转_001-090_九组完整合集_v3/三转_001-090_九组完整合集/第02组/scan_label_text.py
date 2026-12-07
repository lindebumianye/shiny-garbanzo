# -*- coding: utf-8 -*-
"""通用：画面文字（蛊名标签）扫描器。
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


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv)>1 else "/data/workspace/二转/第07组"
    fs = sorted(glob.glob(os.path.join(d,"[0-9][0-9][0-9]_*.png")))
    print(f"扫描 {d}  共 {len(fs)} 张（双模式：中央下方标签区 + 主体中央暖金字形行）")
    bad=[]
    for f in fs:
        print(os.path.basename(f)[:3], end="")
        ok,hits,thr,bg = scan(f, verbose=True)
        ok2,hits2 = scan_center(f, verbose=True)
        print()
        if ok: bad.append((os.path.basename(f), text_bbox(f,hits)))
        if ok2: bad.append((os.path.basename(f), "中央模式命中"))
    print("\n疑似画面文字：", bad if bad else "无")
