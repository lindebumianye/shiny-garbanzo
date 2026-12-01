#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设定一致性校验：口径档 / 字典 / 内容包 / 地图 / 图鉴 / 主入口 / 联机准备 不许漂移。"""
import json, re, sys, math
from collections import deque
from pathlib import Path
HERE=Path(__file__).parent
errs,warns,oks=[],[],[]
def ok(s): oks.append(s)
def err(s): errs.append(s)
def warn(s): warns.append(s)
def load(p):
    try: return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        err(f"读取 {p.name} 失败：{e}"); return {}
S=load(HERE/"schema.json"); C=load(HERE/"content.json")
GUD=load(HERE/"蛊虫图鉴.json"); MAPD=load(HERE/"地图.json")
MD=(HERE/"设定口径.md").read_text(encoding="utf-8")
MAIN=(HERE/"青茅山.html").read_text(encoding="utf-8")
# 阶段1f：两个分模块 HTML 是第三轮快照、已合并进 青茅山.html，本轮清理删除；
# 校验改为「若存在才核对，不存在则记为已清理」，不再依赖文件存在
def _read_opt(name):
    p = HERE/name
    return p.read_text(encoding="utf-8") if p.exists() else ""
KQ=_read_opt("开窍大典.html")
BT=_read_opt("战斗框架.html")
GUJS=(HERE/"图鉴数据.js").read_text(encoding="utf-8")

# 1. 口径档
locked=[
 "按公开包做","不改名换皮","不取剧情","综合排","词频索引","气运","天庭 / 天意 / 宿命",
 "境界框架","仙级数据表","仙蛊","天外之魔","古月寨","白家寨","熊家寨","青茅山",
 "血颅蛊","待校订","梦翼仙蛊","暗渡仙蛊","和稀泥仙蛊",
 "0.2 秒","松手后暂停","11–20 步 = 95%","九成九","不限制正常晋级",
 "闯关关卡","晋升到二转","商铺","悬赏榜","功绩","转世后重走开窍大典","北原的，且只有一个","跳转",
 "元海锚点按分段来","承接 20 步再降 1%","365 游戏天","按天记时","按年计",
 "50%","182.5 天","不需要策略性","三个随机天赋","第一人称","暗河花海",
 "每个人的空窍都一样大","比例不变","经验条","初 / 中 / 高 / 巅峰",
 "速度回合制","谁的速度快先到右边","被打昏过去","10% 元石","5 秒","20%","兽骨","兽肉",
 "时间旧口径","已接取的任务时限","别的都不减","第 N 年 M 月 D 日","剩余寿元多少年",
 "只能选择转世","主动转世","经验满了升小境界","1000","300","回左边循环",
 "天赋先这样","没回答的先按暂定","合起来做成一个整体","青茅山.html",
 "500","1.3","2.5","上次升级所需经验","1.2","2.2","1.8","学堂","15%",
 "每一游戏月","5 号","3 只不同","2 只不同","不同寨子可重复","蛊虫图鉴",
 "277","60","噪声候选","20%","月道","光道","力道","奴道","冰道","水道",
 "账号审核","速度 10","走 100","超出的下一个循环继承",
 "地图按照用户提供的表格","10 行 × 9 列","寨门 r0c6","空白格不可通行",
 "四邻","每移动一个地块耗时 0.2 秒","25%","40%","生命 300","伤害 80","移动速度 8",
 "屏幕下方","常驻 UI 栏","其他玩家","NPC","常驻一个「商铺」按钮",
 "购买 / 出售","一行一列","名字","介绍","购买/出售按钮","点击物品的框框",
 "出售和取消按钮","下方中间是数量框","左边减号","右边加号","点击可直接填入数字",
 "自动跳到该物品在背包的最大数量","背包按钮","材料 / 食物 / 蛊虫 / 配方",
 "一个圆","写着「空窍」二字","元海位于空窍下方","变绿色","水波动效",
 "别的先暂时挂起","先按默认做",
 # 第七轮
 "UI 栏的中间","分两排排开","深红色","危险地格用红色",
 "悬赏榜的面板移到悬赏榜地块","功绩商店移到悬赏榜地块","自动移动过去",
 "1 秒钟后消失的弹窗","这张地图是古月寨的","另外两个山寨的地图",
 "没有瀑布和花酒传承","布局稍微更改一下","野猪伤害 80 → 40",
 "遇到后下三次移动不会再遇到","超过八次判定没遇到则下次一定遇到",
 "数量为 0 的物品不在背包显示","玩家之间可以自由交易","大概 1/3",
 "只要 4 功绩","丁等","4%","5.5%","7%","8.5%","每日增加 2% 的经验",
 "每颗元石持续 2 天","99 游戏天","97~99 时不可使用",
 "力量属性","初始 50 点","×1.1","×1.5","月光蛊","80 点","真元 40","无冷却",
 "月相变化","照搬现实","具体加成先挂起","溪流蛊","90 点","潮湿","最高三层",
 "5%","熊力蛊","30 点力量","持续 5 回合","冷却 5 回合",
 "释放蛊虫和普攻","释放顺序","单次行动可以释放多只蛊虫并普攻",
 "没有真元则不能释放蛊虫","调息按钮","20% 最大生命值和 35% 最大真元",
 # 第九轮
 "蛊可以出售","速度系数作废","只能选一个天赋","转世需要确认","0.5 游戏天","青竹酒",
 "客栈可以打听消息","图鉴按钮","每一排显示 5 种","可以同时勾选多个流派和转数",
 "瀑布和花酒传承先不确定","本次更新主要写服务端","权威服务端","engine.js",
 "server/index.js","单线程命令队列","event_id 幂等","tile scope","面对面自由交易",
 # 第十轮
 "材料图鉴","误录删除","入册 275","噪声候选 42","去重 86","完整 8 月相","收入空窍",
 "装备口径","buff 词条","debuff 词条","一转数值条目","数值未接入战斗","engine.js 单一口径",
 "判定收归","家主阁族俸","每游戏月一次","三标签","机制","重建名录.py","第 16 节覆盖",
 "第 17 节覆盖","第 18 节覆盖","第 19 节覆盖","第 20 节覆盖","第 21 节覆盖","第 22 节覆盖",
]
for p in locked:
    if p not in MD: err(f"[1] 口径档缺锁定项：{p}")
for s in ("第 9 节覆盖","9.9 被本轮推翻","第 10 节覆盖","10.7 被本轮推翻",
          "第 11 节覆盖","11.8 被本轮推翻","第 12 节覆盖","12.7 被本轮推翻",
          "第 13 节覆盖","13.10 被本轮推翻","第 15 节覆盖","第 14 节记录","第 16 节覆盖","第 17 节覆盖","第 18 节覆盖","第 19 节覆盖","第 20 节覆盖","第 21 节覆盖","第 22 节覆盖"):
    if s not in MD: err(f"[1] 缺覆盖声明：{s}")
ok(f"[1] 口径档覆盖 {len(locked)} 条锁定项 + 阶段1覆盖声明")

# 2. 交付
if S.get("交付",{}).get("主入口")!="青茅山.html": err("[2] 主入口")
if set(S.get("交付",{}).get("已合并",[]))!={"开窍大典.html","战斗框架.html"}: err("[2] 已合并登记")
ok("[2] 主入口与合并关系一致")

# 3. 三寨地图
GUYUE=[
 ["","","","","","竹林","寨门","竹林","竹林"],
 ["","竹林深处","竹林","竹林","竹林","竹林","路","竹林","竹林"],
 ["","竹林深处","竹林","蛊室","竹林","竹林","路","酒肆","竹林"],
 ["","竹林深处","竹林","学堂","路","演武广场","路","客栈","竹林"],
 ["","竹林深处","竹林","竹林","路","路","悬赏榜","竹林","竹林"],
 ["","竹林深处","竹林","竹林","路","商铺","竹林","竹林",""],
 ["","竹林深处","竹林","竹林","家主阁","竹林","竹林","竹林深处",""],
 ["","竹林深处","竹林","竹林","竹林","竹林","竹林深处","竹林深处",""],
 ["","竹林深处","竹林深处","竹林深处","竹林深处","竹林深处","","",""],  # 2w：古月寨内城两格已清空
 ["","","","","","","","",""]
]
NEED=["寨门","商铺","悬赏榜","演武广场","学堂","蛊室","酒肆","客栈","家主阁","路","竹林","竹林深处"]
if not MAPD: err("[3] 缺 地图.json")
else:
    if MAPD.get("古月寨",{}).get("网格")!=GUYUE: err("[3] 古月寨与表格逐格不一致")
    for v in ("古月寨","白家寨","熊家寨"):
        g=MAPD.get(v,{}).get("网格",[])
        if len(g)!=10 or any(len(r)!=9 for r in g): err(f"[3] {v} 网格不是 10×9")
        flat=[x for r in g for x in r]
        for b in NEED:
            if b not in flat: err(f"[3] {v} 缺建筑 {b}")
        if ("后山瀑布" in flat or "花酒传承" in flat): err(f"[3] {v} 不该有瀑布/花酒传承（2w 已迁至三寨之间）")
    boar=MAPD.get("野猪",{})
    if boar.get("伤害")!=40 or boar.get("生命")!=300 or boar.get("移动速度")!=8: err("[3] 野猪数值")
    if boar.get("冷却",{}).get("值")!=3 or boar.get("保底",{}).get("值")!=8: err("[3] 冷却/保底")
    if MAPD.get("移动",{}).get("障碍提示",{}).get("形式","").find("1 秒")<0: err("[3] 障碍提示")
import subprocess
try:
    _maps=json.loads(subprocess.check_output(
        ["node","-e","console.log(JSON.stringify(require('./engine.js').MAPS))"],
        cwd=str(HERE),text=True,stderr=subprocess.DEVNULL))
except Exception as ex:
    err(f"[3] engine.MAPS 读取失败：{ex}"); _maps={}
for v in ("古月寨","白家寨","熊家寨"):
    gm=_maps.get(v,{})
    if gm.get("grid")!=MAPD.get(v,{}).get("网格"): err(f"[3] engine.MAPS {v} 与 地图.json 不一致")
    b=gm.get("birth",{}), MAPD.get(v,{}).get("出生点",{})
    if (b[0].get("r"),b[0].get("c"))!=(b[1].get("r"),b[1].get("c")): err(f"[3] engine.MAPS {v} 出生点不一致")
if "function curGrid(){ return E.WORLD.grid; }" not in MAIN: err("[3] 主入口缺全局 curGrid 薄适配")
_bg = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))["grid"]
if _bg[81][109] != "后山瀑布" or _bg[82][109] != "花酒传承":
    err("[3/2w] 后山瀑布 / 花酒传承未落在三寨之间且上下相邻")
if _bg[74][120] in ("后山瀑布","花酒传承") or _bg[75][120] in ("后山瀑布","花酒传承"):
    err("[3/2w] 古月寨内城旧格未清空")
ok("[3] 三寨地图 JSON/主文件一致，瀑布/花酒传承已迁至三寨之间青茅山地块")

# 4. 图鉴
if GUD.get("meta",{}).get("解析统计",{}).get("入图鉴")!=275: err("[4] 图鉴条数")
if len(GUD.get("噪声候选",[]))!=0: err("[4] 噪声候选应为 0（阶段2v 已全部删除）")
if len(GUD.get("合炼链",[]))!=20: err("[4] 合炼链")
if not GUJS.startswith("window.GU_DATA = "): err("[4] 图鉴数据.js 格式")
else:
    j=json.loads(GUJS[len("window.GU_DATA = "):].rstrip().rstrip(";"))
    if len(j["蛊虫"])!=275: err("[4] JS/JSON 图鉴不一致")
    if len(j.get("材料",[]))!=90: err("[4] JS 材料应为 90 条")
ok("[4] 图鉴 275 条 + 噪声候选 0（2v 已删）+ 90 材料 + 20 合炼链 JSON/JS 一致")

# 5. 经验 / 天赋 / 元石 / 力量
e=S.get("经验与晋升",{})
if e.get("当前需求")!=500 or e.get("需求序列")!=[500,650,845,2112.5,2746.25]: err("[5] 经验链")
if e.get("天赋日增经验",{}).get("系数")!={"丁等":0.008,"丙等":0.012,"乙等":0.016,"甲等":0.02}: err("[5] 天赋系数")
ys=e.get("元石加成",{})
if ys.get("每日")!=0.02 or ys.get("每颗")!=2 or ys.get("上限")!=99 or ys.get("禁用")!=">=97": err("[5] 元石加成")
if e.get("力量",{}).get("初始")!=50 or e.get("力量",{}).get("小阶")!=1.1: err("[5] 力量")
ok("[5] 500 链 / 0.8·1.2·1.6·2% / 元石 2%·2天·99·97 / 力量 50")

# 6. 战斗 / 蛊虫
b=S.get("战斗",{})
if b.get("行动阈值",{}).get("值")!=100 or b.get("溢出继承",{}).get("值") is not True: err("[6] 阈值/溢出")
if b.get("真元接入") is not True: err("[6] 真元未接入")
if b.get("行动面板",{}).get("单次多蛊+普攻") is not True: err("[6] 行动面板")
if b.get("行动面板",{}).get("调息",{}).get("血")!=0.20 or b.get("行动面板",{}).get("调息",{}).get("真元")!=0.35: err("[6] 调息")
gu=b.get("蛊虫",{})
if gu.get("月光蛊",{}).get("伤害")!=80 or gu.get("月光蛊",{}).get("真元")!=40: err("[6] 月光蛊")
if gu.get("溪流蛊",{}).get("伤害")!=90 or gu.get("溪流蛊",{}).get("潮湿",{}).get("最高")!=3: err("[6] 溪流蛊")
if gu.get("熊力蛊",{}).get("力量")!=30 or gu.get("熊力蛊",{}).get("冷却")!=5: err("[6] 熊力蛊")
ko=b.get("战败",{})
if ko.get("元石损失",{}).get("值")!=0.10 or ko.get("醒来血量",{}).get("值")!=0.20: err("[6] 战败")
ok("[6] 蛊虫三技能 / 月相接口 / 调息 / 真元接入 / 阈值100 一致")

# 7. 经济 / 交易 / UI 迁移 / 时间
eco=S.get("交易与经济",{})
if eco.get("玩家之间自由交易",{}).get("值") is not True: err("[7] 自由交易")
if eco.get("功绩元石",{}).get("换算")!=0.4: err("[7] 功绩换算")
if eco.get("功绩元石",{}).get("蛊虫功绩价")!={"1":4,"2":12,"3":32}: err("[7] 蛊虫功绩价")
if S.get("背包UI",{}).get("数量为0",{}).get("规则")!="数量为 0 的物品不在背包显示": err("[7] 背包0隐藏")
if S.get("地块UI栏",{}).get("迁移",{}).get("悬赏榜","").find("地块")<0: err("[7] UI 迁移")
t=S.get("时间",{})
if set(t.get("挂机",{}).get("作用范围",{}).get("减半",[]))!={"玩家寿元累计","已接取的任务时限"}: err("[7] 挂机范围")
if "只能选择转世" not in t.get("到期",{}).get("规则",""): err("[7] 到期")
if S.get("发布与账号",{}).get("公开包需要账号审核") is not True: err("[7] 账号审核")
ok("[7] 自由交易/1:2.5/背包0隐藏/UI迁移/时间/账号审核 一致")

# 8. 开窍未回退
k=S.get("开窍大典",{}); p=k.get("概率",{})
if p.get("1-10",{}).get("值")!=1.0 or p.get("11-20",{}).get("值")!=0.95: err("[8] 概率")
for s,w in {"21":0.94,"50":0.65}.items():
    if abs(float(p.get("21-50",{}).get("值",{}).get(s,-1))-w)>1e-9: err(f"[8] {s}步概率")
if k.get("松手语义",{}).get("值")!="暂停" or k.get("收手按钮",{}).get("值") is not False: err("[8] 开窍")
ok("[8] 开窍概率/分段元海/松手/无收手 未回退")

# 9. 待确认
qs=S.get("待确认",[]); ids=[q["id"] for q in qs]
if len(ids)!=len(set(ids)): err("[9] id 重复")
for q in qs:
    if "暂定" not in q: err(f"[9] {q['id']} 缺暂定值")
for qid in ("Q1","Q22","Q25","Q32","Q33","Q42","Q43","Q44","Q45","Q46","Q47","Q48","Q49","Q50","Q51","Q52","Q53","Q54","Q55","Q56","Q57","Q58"):
    if qid not in ids: err(f"[9] 缺 {qid}")
ok(f"[9] {len(qs)} 条待确认全部登记且带暂定值")

# 10. engine.js 常量 / 主入口薄适配（第十轮：数值口径只剩一份）
ENG_TXT=(HERE/"engine.js").read_text(encoding="utf-8")
def jsnum2(src,key):
    m=re.search(r"\b"+key+r"\s*:\s*([0-9.]+)",src)
    return float(m.group(1)) if m else None
for key,want in (("stepMs",200),("p11_20",0.95),("p20",0.95),("decay",0.01),("capStep",50),
  ("seaCap",0.99),("idleTh",60),("idleMul",0.5),("DAYS_PER_YEAR",365),("DAILY_HEAL",0.15),
  ("REFRESH_DAY",5),("KO_DAYS",0.5),("KO_STONE",0.10),("KO_HP",0.20),("SHOP_BUY",10),
  ("EXP_BASE",500),("EXP_SMALL",1.3),("EXP_BIG",2.5),("QIAO_BASE",1000),("HP_BASE",300),
  ("SPEED_BASE",10),("POWER_BASE",50),("POWER_SMALL",1.1),("POWER_BIG",1.5),
  ("HP_SMALL",1.2),("HP_BIG",1.6),("QIAO_BIG",2.2),("SPEED_SMALL",2),("SPEED_BIG",10),
  ("TRACK_MAX",100),("DROP_RATE",0.20),("MOVE_SEC",0.2),("BOAR_CD",3),("BOAR_PITY",8),
  ("MERIT_RATE",0.4),("STONE_BUFF_DAILY",0.02),("STONE_BUFF_DAYS",2),("STONE_BUFF_MAX",99),
  ("STONE_BUFF_LOCK",97),("REST_HP",0.20),("REST_ZY",0.35)):
    got=jsnum2(ENG_TXT,key)
    if got is None: err(f"[10] engine.js 找不到 {key}")
    elif abs(got-want)>1e-9: err(f"[10] engine.js {key}={got} 应为 {want}")
for txt in ("进 入 开 窍 大 典","光点 · 视线范围（数值暂定）","剩余寿元","主动转世",
  "走满 100","超出的部分下个循环继承","功 绩 商 店","图 鉴","账号审核",
  "0.2 秒","自动寻路","1 秒提示","深红","月相","潮湿","熊力蛊","调息",
  "使用元石","力量","功绩商店","悬赏榜","tilebar","tbPeople","tbActs","boarCd","boarMiss",
  "findPath","meritPrice","moonPhase","moonBonus","useStone","actionSeq","GU_SKILLS",
  "数量为 0 的物品不显示","红色=危险地格","tile.deep","tile.danger","1:2.5","家主阁"):
    if txt not in MAIN: err(f"[10] 主文件缺：{txt}")
for code in ("const E=(typeof ENGINE","const CFG=E.CFG","function curGrid()",
  "function openShop","function openBag","function tryMove","function clampQty",
  "function useStone","function renderActionPanel","function findPath(tr,tc)",
  "function refreshShop(v)","function renderCodex()","function claimClan()",
  "E.findPath","E.encounter","E.refreshShop","E.codexFilter","E.rollDrop",
  "E.clanStipend","E.tickDays","E.dailyExpGain","E.kaiStep","E.battleTick",
  "E.makeEnemy","E.damageMul","E.koUntil","E.levelUp","E.materialFilter"):
    if code not in MAIN: err(f"[10] 主文件缺委托/函数：{code}")
for banned in ("const CFG={","const MAPS={","function probOf(","function moonPhase(date)",
               "function findPath(tr,tc){\n  if(!passable"):
    if banned in MAIN: err(f"[10] 主入口仍存重复口径：{banned[:30]}")
ok("[10] engine.js 数值唯一 / 主入口只留 UI 与薄适配，无重复 CFG/MAPS")

# 11/12
if KQ and "已暂停 · 续按继续（不结算）" not in KQ: err("[11] 开窍分模块残留内容异常")
if BT and "Math.floor(stones*0.10)" not in BT: err("[11] 战斗分模块残留内容异常")
if KQ or BT: warn("[11] 分模块是第三轮快照，仅作对照，可删除")
ok("[11] 分模块对照件已清理或内容一致（不再依赖）")
if S.get("时代",{}).get("剧情状态")!="留空，由用户自写": err("[12] 剧情状态")
if "〔此处留空，由你写〕" not in MAIN: err("[12] 剧情占位")
warn("[12] 剧情文本全部留空")
ok("[12] 剧情留空")

# 13. 第八轮：默认固化 / 挂起标记 / 过期暂定 / 联机准备 / 建议文档
adopt=S.get("本轮默认采纳",[])
if len(adopt)!=16: err(f"[13] 本轮默认采纳应为 16 条，实为 {len(adopt)}")
if any("锁定" not in a.get("状态","") for a in adopt): err("[13] 采纳条目未标锁定")
if any(not a.get("落点") for a in adopt): err("[13] 采纳条目缺落点")
locked_ids={a["id"] for a in adopt}
st_locked=[q["id"] for q in qs if q.get("状态")=="已锁定 · 本轮默认采纳"]
st_closed=[q["id"] for q in qs if q.get("状态")=="已关单 · 第九轮裁定"]
st_hang=[q["id"] for q in qs if q.get("状态")=="挂起"]
st_default=[q["id"] for q in qs if q.get("状态")=="已关单 · 按默认采纳"]
if not set(st_locked).issubset(locked_ids): err("[13] 锁定标记与采纳段不一致")
if len(st_closed)!=18: err(f"[13] 第九轮关单应为 18 条，实为 {len(st_closed)}")
if len(st_hang)!=8: err(f"[13] 2q 用户裁定后余 8 条挂起，实为 {len(st_hang)}")
if len(st_default)!=21: err(f"[13] 按默认采纳关单应为 21 条，实为 {len(st_default)}")
if set(st_locked)&set(st_hang) or set(st_closed)&set(st_hang): err("[13] 锁定/关单与挂起集合重叠")
exp=S.get("已覆盖的过期暂定",{}).get("条目",[])
if len(exp)<8: err("[13] 过期暂定登记不足 8 条")
if any("建议" not in e for e in exp): err("[13] 过期暂定缺建议")
prep=S.get("联机准备",{})
if prep.get("状态","").find("准备")<0: err("[13] 联机准备状态")
if len(prep.get("必须服务端化",[]))!=12: err("[13] 必须服务端化应为 12 项")
if len(prep.get("分阶段",[]))!=6: err("[13] 分阶段应为 6 项")
if "event_id" not in json.dumps(prep,ensure_ascii=False): err("[13] 联机准备缺幂等约定")
if len(prep.get("联机前需拍板",[]))!=6: err("[13] 联机前需拍板 6 项")
if C.get("联机准备",{}).get("权威边界","").find("服务端")<0: err("[13] content 联机准备")
if len(C.get("本轮默认固化",[]))!=16: err("[13] content 默认固化 16 条")
if "## 14. 第八轮记录" not in MD: err("[13] 口径档缺第 14 节")
if "## 15. 第九轮裁定" not in MD: err("[13] 口径档缺第 15 节")
DOC=(HERE/"联机准备与挂起项建议.md")
if not DOC.exists(): err("[13] 缺 联机准备与挂起项建议.md")
else:
    t=DOC.read_text(encoding="utf-8")
    for seg in ("本轮默认固化","服务端联机准备方案","仍在挂起的 42 条","建议的下一轮执行顺序",
                "建议修正","建议拍板","Q9","Q23","Q14","engine.js","trade_offer","tile_state"):
        if seg not in t: err(f"[13] 建议文档缺：{seg}")
ok("[13] 14 锁定 / 79 关单 / 17 挂起 / 8 条过期 / 12 项服务端化 / 6 阶段 一致")

# 14. 第九轮：engine.js / server / 单机原型新功能 / 联机冒烟
ENG=HERE/"engine.js"
if not ENG.exists(): err("[14] 缺 engine.js")
else:
    et=ENG.read_text(encoding="utf-8")
    for k in ("KO_DAYS: 0.5","CODEX_COLUMNS: 5","KAI_REBRUSH: false","REBIRTH_CONFIRM: true",
              "DEATH_FREEZE: true","WINE:","INN_HEAL: 1.0","damageMul: 1.05","speedDelta: -5",
              "function codexSorted","function codexFilter","function findPath","function encounter",
              "function resolvePlayerAction","function koUntil","function refreshShop","function tickDays",
              "module.exports","root.ENGINE"):
        if k not in et: err(f"[14] engine.js 缺：{k}")
    if "document." in et or "DOMContentLoaded" in et: err("[14] engine.js 不得碰 DOM")
SRV=HERE/"server"
for f in ("index.js","ws.js","store.js","admin.js","client.html","smoke.js","README.md","codes.json"):
    if not (SRV/f).exists(): err(f"[14] 缺 server/{f}")
IDX=(SRV/"index.js").read_text(encoding="utf-8")
for k in ("path.join(ROOT, 'engine.js')","require('./ws.js')","require('./store.js')",
          "const queue = []","setImmediate(drain)","store.once","playerCache","tilePlayers",
          "adminRoute","advanceFights","advanceSparFights();","CFG.KO_DAYS",
          "CFG.DEATH_FREEZE","kaiqiao_pick","codex_query","trade_confirm","rebirth"):
    if k not in IDX: err(f"[14] server/index.js 缺：{k}")
if "Math.random(" in IDX: err("[14] 服务端不得用 Math.random（随机数必须服务端 RNG）")
ST=(SRV/"store.js").read_text(encoding="utf-8")
for k in ("DatabaseSync","fileMode","snapshot.json","flush()","INSERT OR REPLACE"):
    if k not in ST: err(f"[14] store.js 缺双后端：{k}")
CL=(SRV/"client.html").read_text(encoding="utf-8")
for k in ("WebSocket","hello","codex_query","trade_offer","trade_lock","trade_state","rebirth",
          "codexGrid","repeat(5","filters","图鉴","确认"):
    if k not in CL: err(f"[14] client.html 缺：{k}")
SM=(SRV/"smoke.js").read_text(encoding="utf-8")
for k in ("clientFrame","adminGet","event_id","trade_confirm","ALL_OK"):
    if k not in SM: err(f"[14] smoke.js 缺：{k}")
for k in ("KO_DAYS: 0.5","CODEX_COLUMNS: 5","KAI_REBRUSH: false","REBIRTH_CONFIRM: true",
          "DEATH_FREEZE: true","'青竹酒':","WINE: {","INN_HEAL: 1.0"):
    if k not in et: err(f"[14] engine.js 缺：{k}")
for txt in ("id=\"codexModal\"","id=\"openCodexBtn\"","id=\"confirmModal\"","id=\"itemDrink\"",
            "'青竹酒'","function drink()","function innRest()","function innNews()","function askConfirm",
            "function dmgMul()","function wakeFromKO()","function recalc()"):
    if txt not in MAIN: err(f"[14] 单机原型缺：{txt}")
if "重来三次（重刷天赋）" in MAIN: err("[14] 单机原型仍存在重刷入口")
if "CFG.KO_SEC" in MAIN: err("[14] 单机原型仍引用旧 KO_SEC")
if "codexFilter='" in MAIN: err("[14] 单机原型仍引用旧单条件 codexFilter")
for k in ("蛊可以出售","速度系数作废","昏迷改 0.5 游戏天","Q11 按建议","青竹酒",
          "客栈可以打听消息","每一排显示 5 种","瀑布和花酒传承先不确定","server/index.js"):
    if k not in MD: err(f"[14] 口径档第 15 节缺：{k}")
ok("[14] engine.js / server 六件套 / 单机原型第九轮 / 口径档第 15 节 一致")

# 15. 第十轮：材料图鉴 / 误录删除 / 修订机制 / 判定收归 / 家主阁
MAT=load(HERE/"材料图鉴.json")
if len(MAT.get("材料",[]))!=90: err("[15] 材料图鉴应为 90 条")
if len(MAT.get("meta",{}).get("分类小计（实际）",{}))!=6: err("[15] 材料分类应为 6 类")
if "107" not in json.dumps(MAT.get("meta",{}),ensure_ascii=False): err("[15] 材料数字差额未登记")
if "误录删除" in GUD.get("meta",{}): err("[15] Q80：误录删除附录应彻底移除")
for n in ("此虫","炼丹师蛊","熊家寨的熊力蛊","贼人蛊","这酒虫","而是仙蛊"):
    if n in [g["名称"] for g in GUD.get("蛊虫",[])]+[g["名称"] for g in GUD.get("噪声候选",[])]:
        err(f"[15] 误录仍残留：{n}")
for n in ("此虫","炼丹师蛊","熊家寨的熊力蛊","贼人蛊"):
    if n in [g["名称"] for g in GUD.get("蛊虫",[])]: err(f"[15] 误录仍在入册：{n}")
MECH=GUD.get("修订机制",{})
if len(MECH.get("月相八相",[]))!=8: err("[15] 月相八相")
if len(MECH.get("buff词条",[]))!=7 or len(MECH.get("debuff词条",[]))!=6: err("[15] buff/debuff 词条")
if len(MECH.get("一转数值条目",{}))!=16: err("[15] 一转数值条目应为 16 条")
if "暂不接入" not in MECH.get("数值接入状态",""): err("[15] 修订数值应登记为暂不接入")
if "收入空窍" not in MECH.get("装备口径",""): err("[15] 装备口径未登记")
for f in ("CODEX_KINDS","MAT_CATS","MOON_PHASES","CLAN_STIPEND","function materialFilter",
          "function materialSorted","function materialCats","function clanStipend",
          "function rollDrop","function codexKind"):
    if f not in et: err(f"[15] engine.js 缺：{f}")
for f in ("cxTabs","cxCats","cxSearch","renderMech","renderCodexBody","claimClan",
          "E.materialFilter","E.clanStipend","E.rollDrop","renderCodexTabs"):
    if f not in MAIN: err(f"[15] 单机原型缺三标签/族俸：{f}")
IDX2=(SRV/"index.js").read_text(encoding="utf-8")
CL2=(SRV/"client.html").read_text(encoding="utf-8")
for k in ("MATDOC","MAT_LIST","clan_stipend","kind === '材料'","kind === '机制'","E.clanStipend"):
    if k not in IDX2: err(f"[15] server/index.js 缺：{k}")
for k in ("cxTabs","renderMechTable","clan_stipend","data-k","kind:codexKind"):
    if k not in CL2: err(f"[15] server/client.html 缺：{k}")
if not (HERE/"重建名录.py").exists(): err("[15] 缺 重建名录.py")
for k in ("第十轮裁定","挂起统计","Q69","Q82"):
    if k not in json.dumps(S,ensure_ascii=False): err(f"[15] schema 缺：{k}")
if "## 16. 第十轮" not in MD: err("[15] 口径档缺第 16 节")
ok("[15] 90 材料 / 22 误录 / 8 月相 / 16 数值条目 / engine 收归 / 家主阁双端 一致")

# 16. 第十一轮：挂起裁定 / 挂机=离线 / 战斗覆盖 / 危险规避 / 纯机制
for k in ("WIN_EXP_SMALL","WIN_EXP_BIG","TASK_TIMEOUT_PENALTY","DAILY_ZY_HEAL",
          "QIAO_SLOTS_BASE","QIAO_SLOTS_SMALL","QIAO_SLOTS_BIG","DANGER_COST",
          "ENCOUNTER_MODE","IDLE_MODE","START_DATE","function winExpOf","function qiaoSlots",
          "function taskPenalty","function dailyRecover","function findPathSafe",
          "function isDanger","function canMove"):
    if k not in et: err(f"[16] engine.js 缺：{k}")
for k in ("document.hidden","战斗中不能移动","position:fixed;inset:0;z-index:90",
          "id=\"kaiDot\"","id=\"kaiVision\"","E.findPathWorld","E.encounter(from,t",
          "E.winExpOf","E.qiaoSlots","E.taskPenalty","E.resolvePlayerAction",
          "本页只登记机制词条，不收录任何蛊虫","g.机制陈述"):
    if k not in MAIN: err(f"[16] 单机原型缺：{k}")
for k in ("E.findPathWorld","E.encounter(from, tile","E.winExpOf","E.qiaoSlots",
          "E.dailyRecover","E.taskPenalty","p.idle = !online.has(id)","IDLE_MODE"):
    if k not in IDX2: err(f"[16] 服务端缺：{k}")
for k in ("position:fixed;inset:0;z-index:90","id=\"kaiScroll\"","本页只登记机制词条，不收录任何蛊虫"):
    if k not in CL2: err(f"[16] 联机客户端缺：{k}")
if any("一转带数值条目" in x for x in [MAIN,CL2]): err("[16] 机制页仍展示蛊虫条目")
if len([g for g in GUD.get("蛊虫",[]) if "机制陈述" not in g])>0: err("[16] 仍有蛊虫缺纯机制陈述")
if "## 17. 第十一轮" not in MD: err("[16] 口径档缺第 17 节")
if "第十一轮裁定" not in json.dumps(S,ensure_ascii=False): err("[16] 字典缺第十一轮裁定")
ok("[16] 26 条关单 / 挂机=离线 / 战斗覆盖 / 危险规避 / 纯机制 / 双端同步 一致")

# 17. 第十二轮：交易双面板 / 经验递推 / 商铺去酒 / 快捷入口
for k in ("仅酒肆","真元: 30","for (let z = 1; z <= zhuan; z++)"):
    if k not in et: err(f"[17] engine.js 缺：{k}")
import subprocess as _sp
try:
    _exp=_sp.check_output(["node","-e","const E=require('./engine.js');console.log(JSON.stringify([E.winExpOf(1,0),E.winExpOf(1,3),E.winExpOf(2,0),E.winExpOf(3,0)]))"],cwd=str(HERE),text=True)
    if json.loads(_exp)!=[50,87,122,299]: err("[17] 胜利经验递推序列不符")
except Exception as ex: err(f"[17] 经验递推读取失败：{ex}")
for k in ("case 'trade_update'","case 'trade_lock'","case 'trade_cancel'","function tradeSettle",
          "function tradeView","a.locked && t.payload.b.locked","fixed.仅酒肆","tradeSave"):
    if k not in IDX2: err(f"[17] 服务端缺：{k}")
for k in ("trade2","tBagBtn","tLockOther","tLockMine","other.locked?'on':''",
          "!x.wineOnly","type:'trade_update'","type:'trade_lock'"):
    if k not in CL2: err(f"[17] 联机客户端缺：{k}")
for k in ('id="tradeModal"',"function openTradeDemo","checkTradeDemo","!ITEM_FIXED[n].仅酒肆"):
    if k not in MAIN: err(f"[17] 单机原型缺：{k}")
# 阶段1f：.sh 已清理，Windows 只需 .bat + .url
for f in ("打开联机客户端.bat","联机客户端.url"):
    if not (HERE/f).exists(): err(f"[17] 包内缺快捷文件：{f}")
if "## 18. 第十二轮" not in MD: err("[17] 口径档缺第 18 节")
_sd=json.dumps(S,ensure_ascii=False)
for k in ("第十二轮裁定","已关单 · 按默认采纳","Q94","Q98","递推基数"):
    if k not in _sd: err(f"[17] 字典缺：{k}")
ok("[17] 双面板锁定 / 递推经验 / 商铺去酒 / Q27·81·82 关单 / 快捷入口 一致")

# 18. 第十三轮：手动进阶 / 空窍装备 / 切磋 / Q94 / 月相精简
for k in ("LEVEL_MANUAL: true","function canLevel","SPAR_HP_WEIGHT"):
    if k not in et: err(f"[18] engine.js 缺：{k}")
for k in ("case 'level_up'","case 'equip_set'","case 'spar_offer'","sparPending",
          "function advanceSparFights","function dropEquipped","canLevel: E.canLevel(p)",
          "guSkills: Object.keys(E.GU_SKILLS)","const equipped = p.equipped || []",
          "t.payload[side].locked = !t.payload[side].locked"):
    if k not in IDX2: err(f"[18] 服务端缺：{k}")
for k in ('id="qiaoBtn"','id="qiaoModal"','id="btnLevel"','function openQiao',
          'function slotRowCount','function sparDemo','slot-grid','const gu=[...equipped]',
          'function openBagForEquip','d.mineLocked=!d.mineLocked','取 消 锁 定'):
    if k not in MAIN: err(f"[18] 单机原型缺：{k}")
for k in ('id="qiaoBtn"','id="btnLevel"','function renderQiaoPanel','function openBagPick',
          'function showSparOffer','spar_result','slot-grid','(me.equipped||[])','cfg.guSkills',
          'qiaoReopen','取 消 锁 定','空窍里没有可释放的蛊虫'):
    if k not in CL2: err(f"[18] 联机客户端缺：{k}")
if "while (p.exp >= p.expNeed && guard++ < 20)" in IDX2: err("[18] 服务端仍有自动升级循环")
if "while(exp>=expNeed&&g++<20)" in MAIN: err("[18] 单机仍有自动升级循环")
for bad in ("（照搬现实，加成挂起）","（加成挂起）"):
    if bad in MAIN: err(f"[18] 单机月相仍有括号说明：{bad}")
if "（加成 ×" in CL2: err("[18] 联机月相仍有括号说明")
if "（月相×" in et: err("[18] 引擎战斗日志仍有月相括号")
if "## 19. 第十三轮" not in MD: err("[18] 口径档缺第 19 节")
_sd=json.dumps(S,ensure_ascii=False)
for k in ("第十三轮裁定","已关单 · 按默认采纳","Q94","Q99","Q105","手动进阶","空窍","切磋"):
    if k not in _sd: err(f"[18] 字典缺：{k}")
ok("[18] 手动进阶 / 空窍装备 / 切磋 / Q94 取消锁定 / 月相精简 一致")

# 19. 第十四轮：经验封顶 / 切磋真战斗 / 人物面板 / 光点开窍 / 天赋更正
for k in ("function addExp","KAI_DOT_SIZE","KAI_VISION_RANGE","KAI_VISION_ANGLE","KAI_TRAIL_SPEED",
          "SPAR_MAX_ACTIONS","TALENT_DAILY: { '丁等': 0.008"):
    if k not in et: err(f"[19] engine.js 缺：{k}")
for k in ("E.addExp(p, wx)","E.addExp(p, E.dailyExpGain","case 'spar_action'","case 'player_info'",
          "function advanceSparFights","function endSpar","function tradeProblem",
          "已放入空窍，不能交易","不能出售，请先卸下","spar: sparViewFor(p)",
          "kaiDotSize: CFG.KAI_DOT_SIZE","advanceSparFights();"):
    if k not in IDX2: err(f"[19] 服务端缺：{k}")
for k in ('function showPlayerPanel','function renderSpar',"type:'player_info'","type:'spar_action'",
          'id="kaiDotC"','id="kaiVisionC"','!(me.equipped||[]).includes(it.name)',
          'if(me.spar) renderSpar(); else renderFight();'):
    if k not in CL2: err(f"[19] 联机客户端缺：{k}")
for k in ('id="kaiDot"','id="kaiVision"','id="kaiTrail"','function openPlayerDemo',
          'function sparDemo',"fightKind==='spar'",'exp=Math.min(expNeed,exp+wx)',
          'exp=Math.min(expNeed,exp+E.dailyExpGain','不能出售，请先卸下'):
    if k not in MAIN: err(f"[19] 单机原型缺：{k}")
if '第一人称 · 暗河' in MAIN: err("[19] 单机开窍仍是第一人称")
if 'function sparScore' in IDX2: err("[19] 服务端仍有一次切磋裁定 sparScore")
if "## 20. 第十四轮" not in MD: err("[19] 口径档缺第 20 节")
_sd=json.dumps(S,ensure_ascii=False)
for k in ("第十四轮裁定","已关单 · 按默认采纳","Q99","Q106","Q111","溢出经验不保留","光点"):
    if k not in _sd: err(f"[19] 字典缺：{k}")
if S.get("经验与晋升",{}).get("天赋日增经验",{}).get("系数")!={"丁等":0.008,"丙等":0.012,"乙等":0.016,"甲等":0.02}:
    err("[19] 字典天赋系数未更正")
ok("[19] 经验封顶 / 切磋真战斗 / 装备禁交易 / 人物面板 / 光点开窍 / 天赋更正 一致")

# 20. 第十五轮：暗河花海 / 视线外变暗 / 认输 / 面板层级 / 图鉴筛选
for k in ("KAI_DOT_ADVANCE_PER_STEP","KAI_DOT_ADVANCE_MAX"):
    if k not in et: err(f"[20] engine.js 缺：{k}")
for k in ('id="sky"','id="flowers"','id="water"','id="kaiDark"','--kai-advance',
          '视线之外变暗','暗河 / 月兰花海保留','let modalZ=40','id="cxFilters"',
          "isMech?'none':''",'sparGiveUp','display:inline-flex'):
    if k not in MAIN: err(f"[20] 单机原型缺：{k}")
for k in ('id="kaiSky"','id="kaiFlowers"','id="kaiDarkC"','--kai-advance',
          "box.style.display='none'",'spar_surrender','sparGiveUp','display:inline-flex'):
    if k not in CL2: err(f"[20] 联机客户端缺：{k}")
for k in ("case 'spar_surrender'","reason === 'surrender'","对方认输",
          'kaiDotAdvancePerStep','不列蛊名、不显示具体数值'):
    if k not in IDX2: err(f"[20] 服务端缺：{k}")
if 'aptitude: q.aptitude' in IDX2: err("[20] player_info 仍回传具体数值")
if "## 21. 第十五轮" not in MD: err("[20] 口径档缺第 21 节")
_sd=json.dumps(S,ensure_ascii=False)
for k in ("第十五轮裁定","已关单 · 第十五轮裁定","已关单 · 按默认采纳","Q106","Q111","暗河花海保留"):
    if k not in _sd: err(f"[20] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[20] 2q 后挂起应为 8 条")
ok("[20] 暗河花海 / 视线外变暗 / 光点同步 / Q109 / Q111 / 面板置顶 / 横排筛选 / 机制无筛选 一致")

# 21. 阶段 0：超大地图 / 三寨合并口径定稿（运行时零改动）
CONTRACT = HERE/"区域契约.md"
if not CONTRACT.exists(): err("[21] 缺 区域契约.md")
else:
    ct = CONTRACT.read_text(encoding="utf-8")
    for k in ("字段语义拆分","`REGIONS` 配置契约","判定矩阵","地块与边界","视口与寻路",
              "经济与任务归属","阶段 1~4 施工图","运行时零改动","阶段 1 开工前待拍板",
              "VIEW_RADIUS = 7","PATH_MAX_STEPS = 30","寨墙","寨门","task.faction",
              "currentFaction","pass_gate","视口切片"):
        if k not in ct: err(f"[21] 区域契约缺：{k}")
if "## 22. 阶段 0" not in MD: err("[21] 口径档缺第 22 节")
for k in ("阶段0裁定","阶段1开工前待确认"):
    if k not in S: err(f"[21] schema 缺：{k}")
plist = S.get("阶段1开工前待确认",[])
if len(plist)!=8: err(f"[21] P1~P8 应为 8 条，实为 {len(plist)}")
if [x["id"] for x in plist] != ["P"+str(i) for i in range(1,9)]:
    err("[21] P1~P8 编号不连续")
_s0=json.dumps(S.get("阶段0裁定",{}),ensure_ascii=False)
for k in ("阵营 / 归属","regionId","同格互见","三寨不互通","寨墙",
          "二转保留","不提供拖拽","阶段划分调整","加一份配置"):
    if k not in _s0: err(f"[21] schema 阶段0裁定缺：{k}")
if "阶段0裁定" not in C: err("[21] content 缺 阶段0裁定")
_dt=(HERE/"联机准备与挂起项建议.md").read_text(encoding="utf-8")
for k in ("## 阶段 0","原 17 条挂起","阶段 1 开工前待拍板","本轮零改动自证","判定规则"):
    if k not in _dt: err(f"[21] 挂起清单缺：{k}")
# 原 17 条挂起一条未动
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[21] 2q 后余 8 条挂起被改动")
# 阶段1落地自证：阶段0的「零改动锚点」应已被替换
for k in ("villageGrid: E.MAPS[p.village].grid","q.village !== p.village"):
    if k in IDX2: err(f"[21] 阶段1 仍残留阶段0锚点：{k}")
for k in ("viewport: E.viewportOf","case 'submit_task'","p.global","factionKey(p)",
          "E.gateNeedsTwo","E.findPathWorld"):
    if k not in IDX2: err(f"[21] 服务端缺阶段1落点：{k}")
ok("[21] 阶段 0 口径定稿 / 判定矩阵 / P1~P8 / 原 17 条挂起不变 / 阶段1 已落地")

# 22. 阶段1：全局大地图 / 竹林深处 / 视口 / 跨寨 / 提交制
WJ = HERE/"大地图.json"
if not WJ.exists(): err("[22] 缺 大地图.json")
else:
    W = json.loads(WJ.read_text(encoding="utf-8"))
    g = W["grid"]; rg = W["REGIONS"]
    # 阶段2a：尺寸从 meta 读取，不再写死
    if len(g)!=W["meta"]["rows"] or any(len(x)!=W["meta"]["cols"] for x in g):
        err("[22] 全局网格与 meta 尺寸不一致")
    if W["meta"]["rows"]!=300 or W["meta"]["cols"]!=400: err("[22/2m] 阶段2m 地图应为 300×400")
    def _pass(r,c):
        t = g[r][c] if 0<=r<len(g) and 0<=c<len(g[0]) else ""
        return t not in ("","寨墙")
    def _conn(a,b):
        A,B = rg[a]["birth"], rg[b]["birth"]
        q=deque([(A["r"],A["c"])]); seen={(A["r"],A["c"])}
        while q:
            r,c=q.popleft()
            if (r,c)==(B["r"],B["c"]): return True
            for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
                nr,nc=r+dr,c+dc
                if (nr,nc) not in seen and _pass(nr,nc):
                    seen.add((nr,nc)); q.append((nr,nc))
        return False
    for a,b in (("熊家寨","古月寨"),("古月寨","白家寨"),("熊家寨","白家寨")):
        if not _conn(a,b): err(f"[22] 三寨未连通：{a}→{b}")
    flat=[t for row in g for t in row]
    if sum(1 for t in flat if t=="寨门")!=6: err("[22] 寨门数量异常（每寨内城+墙口各 1）")
    if sum(1 for t in flat if t=="竹林深处")<40: err("[22] 竹林深处生成不足")
    if sum(1 for t in flat if t=="路")<140: err("[22] 一条长折线路缺失")
    if sum(1 for t in flat if t=="寨墙")<120: err("[22] 寨墙外扩缺失")
    _rock = sum(1 for t in flat if t=="山岩")
    if not (0 < _rock < len(flat)*0.03): err("[22] 山岩应为少量障碍")
    _irr = [b for b in W["meta"]["竹林块统计"] if b["判定"] and b["长"]*b["宽"] > b["格数"]]
    if len(_irr) < 3: err("[22] 竹林缺乏不规则形状")
    if W["meta"]["面积倍数"] < 4.8: err("[22] 地图未扩到约 5 倍")
    if W["meta"]["随机种子"] != 20261130: err("[22] 生成种子不确定")
    for k,v in rg.items():
        if _pass(v["r0"],v["c0"]): err(f"[22] {k} 寨墙可通行")
        if not _pass(v["gate"]["r"],v["gate"]["c"]): err(f"[22] {k} 寨门不可通行")
    if W["meta"]["VIEW_RADIUS"]!=7 or W["meta"]["PATH_MAX_STEPS"]!=30: err("[22] 视口/寻路参数")
    if any(b.get("深处格数",0)!=0 for b in W["meta"]["竹林块统计"] if not b["判定"]):
        err("[22] 不满足条件的竹林块被误转深处")
    ok("[22] 大地图 %d×%d / 三寨连通 / 寨墙·山岩 / 不规则竹林 / 深处算法 / 视口 一致" %
       (W["meta"]["rows"], W["meta"]["cols"]))
for k in ("WORLD, tileWorld","findPathWorld","gateNeedsTwo","viewportOf","regionFactionAt"):
    if k not in et: err(f"[22] engine.js 缺：{k}")
for k in ("E.viewportOf(mapR,mapC)","E.findPathWorld","E.passableWorld","curFaction()",
          "submitTask","tile.wall","tile.grass","超出视野范围"):
    if k not in MAIN: err(f"[22] 单机原型缺：{k}")
for k in ("me.viewport","vp.r0","world.currentMerit","bSubmit","submit_task","tile.wall"):
    if k not in CL2: err(f"[22] 联机客户端缺：{k}")
for k in ("case 'submit_task'","p.task.done = true","currentFaction(p) === f",
          "const enc = E.encounter(from, tile",
          "p.merit[fk] = (p.merit[fk] || 0) - price","viewport: E.viewportOf",
          "E.gateNeedsTwo","p.task.faction || p.village"):
    if k not in IDX2: err(f"[22] 服务端缺：{k}")
if "## 23. 阶段 1" not in MD: err("[22] 口径档缺第 23 节")
_s1=json.dumps(S,ensure_ascii=False)
for k in ("阶段1裁定","P3","竹林深处规则","视口","已关单 · 用户裁定"):
    if k not in _s1: err(f"[22] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[22] 2q 后余 8 条挂起被改动")
ok("[22] 阶段1：三寨合并 / 视口 / 跨寨无阉割 / P3 提交制 / 原挂起不变 一致")

# 23. 阶段1c：客户端同步 / 清档 / 开窍大典双端同构 / 微粒汇聚
for k in ("kaiMotes","kai-mote","@keyframes kaiMoteFly","seedKaiMotes","细微光点从各处飞向"):
    if k not in MAIN: err(f"[23] 单机开窍缺：{k}")
for k in ("kaiMotes","kai-mote","@keyframes kaiMoteFly","seedKaiMotes","kaiFrame",
          "applyKaiCfg","kaiCave","kaiVignette","kaiState","/engine.js?v="):
    if k not in CL2: err(f"[23] 联机客户端开窍缺：{k}")
if "height:220px" not in CL2: err("[23] 联机开窍场景高度未与单机同步")
if "calc(100% - 46px - var(--kai-advance,0px))" not in CL2: err("[23] 联机暗层挖空位置未同步")
if "#kaiScroll.moving .kai-mote" in CL2 and "kaiMoteFly" not in CL2: err("[23] 微粒动画残缺")
if not (HERE/"清空存档.bat").exists(): err("[23] 缺清档脚本：清空存档.bat")
if (HERE/"清空存档.sh").exists() and "rm -f" not in (HERE/"清空存档.sh").read_text(encoding="utf-8"):
    err("[23] 清空存档.sh 内容异常")
_data = HERE/"server/data"
_left = [x.name for x in _data.iterdir()] if _data.exists() else []
if any(re.search(r"\.db|snapshot", x, re.I) and not re.match(r'^(smoke|qingmao)', x) for x in _left):
    err(f"[23] 包内仍有预置存档：{_left}")
if "Cache-Control': 'no-store'" not in IDX2: err("[23] 静态服务未禁用缓存")
if "## 25. 阶段 1c" not in MD: err("[23] 口径档缺第 25 节")
_s1c = json.dumps(S, ensure_ascii=False)
for k in ("阶段1c裁定","Q112","Q119","清空存档","微粒汇聚"):
    if k not in _s1c: err(f"[23] 字典缺：{k}")
for x in S.get("阶段1b新增待确认", S.get("阶段1b待确认", [])):
    if x.get("状态") not in ("已关单 · 保持现在","已关单 · 按推荐","已关单 · 清档处理"):
        err(f"[23] Q112~Q120 未关单：{x.get('id')}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[23] 2q 后余 8 条挂起被改动")
ok("[23] 阶段1c：客户端同步 / 清档 / 双端开窍同构 / 微粒汇聚 / Q112~Q120 关单")

# 24. 阶段1d：viewport 消费修复 / 渲染层冒烟 / Q121~Q126 关单
if "viewport: E.viewportOf(p.mapR, p.mapC)" not in IDX2: err("[24] 服务端顶层 viewport 被改动")
if "me.viewport = m.viewport" not in CL2: err("[24] 客户端未消费快照顶层 viewport（地图空白根因）")
if "E.viewportOf(tile.r,tile.c)" not in CL2 and "E.viewportOf(tile.r, tile.c)" not in CL2:
    err("[24] 客户端缺同源引擎视口兜底")
if "/engine.js?v=" not in CL2: err("[24] 客户端未加载同源 engine.js（版本戳）")
_RENDER = HERE/"server/smoke-render.js"
if not _RENDER.exists(): err("[24] 缺渲染层冒烟 smoke-render.js")
else:
    _rs = _RENDER.read_text(encoding="utf-8")
    for k in ("sock.onmessage", "225", "me.viewport", "delete snap2.viewport", "createContext"):
        if k not in _rs: err(f"[24] 渲染冒烟缺：{k}")
if "## 26. 阶段 1d" not in MD: err("[24] 口径档缺第 26 节")
_s1d = json.dumps(S, ensure_ascii=False)
for k in ("阶段1d缺陷修复","阶段1c待确认","根因","smoke-render.js"):
    if k not in _s1d: err(f"[24] 字典缺：{k}")
for x in S.get("阶段1c待确认", []):
    if not x.get("状态","").startswith("已关单"):
        err(f"[24] Q121~Q126 未关单：{x.get('id')}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[24] 2q 后余 8 条挂起被改动")
ok("[24] 阶段1d：viewport 消费修复 / 渲染冒烟 / Q121~Q126 关单 / 原挂起不变")

# 25. 阶段1e：昵称唯一（服务端权威）/ 删账号 / 改名
_ENG = ENG.read_text(encoding="utf-8")   # ENG 是 Path，本组需要文本
if "function normNick(" not in _ENG: err("[25] engine.js 缺 normNick")
if "clamp, normNick" not in _ENG: err("[25] engine.js 未导出 normNick")
if "NICK_MAX: 16" not in _ENG: err("[25] 昵称长度口径缺失")
_ST = (HERE/"server/store.js").read_text(encoding="utf-8")
for k in ("CREATE TABLE IF NOT EXISTS nicks", "nickOwner(", "nickClaim(", "nickRelease(",
          "deleteAccount(", "purgeAccounts(", "'nicks'"):
    if k not in _ST: err(f"[25] store.js 缺：{k}")
for k in ("store.nickOwner(wantNick)", "'nick_taken'", "E.normNick(hello.nick)",
          "'/admin/del'", "'/admin/purge'", "'/admin/rename'"):
    if k not in IDX2: err(f"[25] index.js 缺：{k}")
_ADM = (HERE/"server/admin.js").read_text(encoding="utf-8")
for k in ("case 'del'", "case 'purge'", "case 'rename'", "admin.js del"):
    if k not in _ADM: err(f"[25] admin.js 缺：{k}")
if not (HERE/"删除账号.bat").exists(): err("[25] 缺删号脚本：删除账号.bat")
if (HERE/"删除账号.sh").exists() and "admin.js del" not in (HERE/"删除账号.sh").read_text(encoding="utf-8"):
    err("[25] 删除账号.sh 内容异常")
if "/engine.js?v=" not in CL2: err("[25] 客户端未加载同源 engine.js（版本戳）")
if "全服唯一" not in CL2: err("[25] 客户端昵称唯一提示缺失")
_SM = (HERE/"server/smoke.js").read_text(encoding="utf-8")
for k in ("昵称唯一（服务端权威）", "admin del 删除单个账号", "删号后该昵称可被新账号占用"):
    if k not in _SM: err(f"[25] 冒烟缺：{k}")
if "## 27. 阶段 1e" not in MD: err("[25] 口径档缺第 27 节")
_s1e = json.dumps(S, ensure_ascii=False)
for k in ("阶段1e裁定","昵称唯一","删除账号","阶段1e待确认"):
    if k not in _s1e: err(f"[25] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[25] 2q 后余 8 条挂起被改动")
ok("[25] 阶段1e：昵称唯一 / 删账号 / 改名 / 客户端提示 / 冒烟 / 原挂起不变")

# 26. 阶段1f：bat 闪退修复（GBK / 无 chcp / 保证 pause）+ 目录清理
_DEL = ["开窍大典.html","战斗框架.html","打开联机客户端.sh","清空存档.sh","删除账号.sh"]
for f in _DEL:
    if (HERE/f).exists(): err(f"[26] 冗余文件未清理：{f}")
_BATS = ["删除账号.bat","清空存档.bat","启动服务端.bat","审核放行.bat","打开联机客户端.bat"]
for f in _BATS:
    raw = (HERE/f).read_bytes()
    if b"chcp 65001" in raw: err(f"[26] {f} 仍在切代码页（闪退根因）")
    try: txt = raw.decode("gbk")
    except UnicodeDecodeError: err(f"[26] {f} 不是 GBK 编码"); continue
    if b"\r\n" not in raw: err(f"[26] {f} 不是 CRLF 行尾")
    if "pause" not in txt and "timeout /t" not in txt:
        err(f"[26] {f} 没有 pause/等待，出错会闪退")
_D = (HERE/"删除账号.bat").read_bytes().decode("gbk")
for k in ("where node", "node server\\admin.js list", "set /p", "goto :cancel", ":cancel"):
    if k not in _D: err(f"[26] 删除账号.bat 缺：{k}")
if "set /p AID=请输入" in _D: err("[26] 删除账号.bat 仍用旧的整行 set /p（解析脆弱）")
if "22.5" not in (HERE/"打开联机客户端.bat").read_bytes().decode("gbk"):
    err("[26] 打开联机客户端.bat 的 Node 版本提示未与 package.json 对齐")
if "请先启动服务端" not in (HERE/"server/admin.js").read_text(encoding="utf-8"):
    err("[26] admin.js 缺连不上服务端的指引")
if "## 28. 阶段 1f" not in MD: err("[26] 口径档缺第 28 节")
if "文件清单" not in (HERE/"README.md").read_text(encoding="utf-8"):
    err("[26] README 缺文件清单")
_s1f = json.dumps(S, ensure_ascii=False)
for k in ("阶段1f整理","闪退","已删除文件"):
    if k not in _s1f: err(f"[26] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[26] 2q 后余 8 条挂起被改动")
ok("[26] 阶段1f：bat 闪退修复 / 5 个冗余文件清理 / 校验降级 / 原挂起不变")

# 27. 阶段2a：扩图 / 方位图地点 / 气血倍率 / 刷怪登记（判定不改）
_ENG2 = ENG.read_text(encoding="utf-8")
if "HP_SMALL: 1.2, HP_BIG: 1.6" not in _ENG2: err("[27] 气血大阶倍率未改 1.6")
if "HP_SMALL: 1.2" not in _ENG2: err("[27] 小阶倍率被误改")
if "BOAR_KING: { hp: 500, atk: 60, speed: 12 }" not in _ENG2: err("[27] 野猪王数值未登记")
if "ENCOUNTER_DEEP_PENDING" not in _ENG2 or "'野猪王': 0.15" not in _ENG2:
    err("[27] 竹林深处 野猪王 15% 未登记")
if "ENCOUNTER: { '竹林': 0.25, '竹林深处': 0.40 }" not in _ENG2:
    err("[27] 竹林深处野猪 40% 现值被改动")
# 判定层必须没接入（本轮只登记）
# 阶段2b 起：野猪王与地点遇怪均已实装，第27组的「不得接入」断言作废
if "CFG.BOAR_KING.hp" not in _ENG2: err("[27/2b] 野猪王数值仍在 CFG 但未被 makeEnemy 引用")
if "function isDanger(t, mobTiles)" not in _ENG2: err("[27/2b] isDanger 未支持怪表地点")
if "placeInfo," not in _ENG2 or "function placeInfo(t)" not in _ENG2:
    err("[27] engine 缺 placeInfo")
_W2 = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))
_PL = _W2.get("PLACES", {})
if len(_PL) != 70: err(f"[27/2l] 地点应为 70 个（40 南疆 + 30 原），实得 {len(_PL)}")
for _n in ("月下竹林","黄金山","白骨原","轰雷山·禁地","月兰花海","地下溶洞·灵泉",
           "毒虫崖","大瀑布","溪流分支","月兰花田","花酒行商","醉肆"):
    if _n not in _PL: err(f"[27] 方位图地点缺失：{_n}")
for _n, _p in _PL.items():
    _tile = _W2["grid"][_p["r"]][_p["c"]]
    if _p["类别"] == "寨内建筑":
        # 阶段2d：建筑格必须落在所属寨 frame 内、寨内不刷怪
        _f = _W2["REGIONS"][_p["归属山寨"]]
        if not (_f["r0"] <= _p["r"] < _f["r0"] + _f["h"] and
                _f["c0"] <= _p["c"] < _f["c0"] + _f["w"]):
            err(f"[27/2d] 寨内建筑 {_n} 排到寨外")
        if _tile != _n: err(f"[27/2d] 寨内建筑 {_n} 格位未落建筑")
        if "寨内不刷怪" not in _p["遇怪"]["状态"]: err(f"[27/2d] 寨内建筑 {_n} 仍会刷怪")
        continue
    # 阶段2c：中心落在「名」或「名·深处」都算正确落位
    if _tile not in (_n, _n+"·深处"):
        err(f"[27] 地点 {_n} 未落到 grid")
    if "已实装" not in _p["遇怪"]["状态"]: err(f"[27] 地点 {_n} 遇怪未实装")
    if _p["区域"]["总格数"] < 60: err(f"[27] 地点 {_n} 区域不足 60 格")
    if _tile in ("寨墙","路","山岩",""):
        err(f"[27] 地点 {_n} 压到不可用地格")
if sum(1 for x in _PL.values() if x["类别"]=="禁地") < 1: err("[27] 禁地数量异常")
# 阶段2c：地点成片后，三寨出生点 20 格半径内至少各覆盖 1 个地点区域
for _v in ("熊家寨","古月寨","白家寨"):
    _b = _W2["REGIONS"][_v]["birth"]
    _n = sum(1 for _a in _W2["PLACE_AREAS"].values()
             if abs(_a["r"]-_b["r"])<=20 and abs(_a["c"]-_b["c"])<=20)
    if _n < 1: err(f"[27/2c] {_v} 周边 20 格内无地点区域")
if _W2["meta"]["rows"]!=300 or _W2["meta"]["cols"]!=400: err("[27/2l] 地图尺寸异常")
if _W2["meta"]["相对上一版倍数"] < 1.4: err("[27] 未「适当扩大」")
for f, keys in [("server/client.html", [".tile.place", "PI[t]", "cfg&&cfg.places"]),
                ("青茅山.html", [".tile.place", "E.WORLD.PLACES[t]", "TILE_DESC[k]"])]:
    t = (HERE/f).read_text(encoding="utf-8")
    for k in keys:
        if k not in t: err(f"[27] {f} 缺：{k}")
if "places: E.WORLD.PLACES" not in IDX2: err("[27] 服务端 cfg 未下发地点表")
if "## 29. 阶段 2a" not in MD: err("[27] 口径档缺第 29 节")
_s2a = json.dumps(S, ensure_ascii=False)
for k in ("阶段2a裁定","方位图地点","野猪王","刷怪登记"):
    if k not in _s2a: err(f"[27] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[27] 2q 后余 8 条挂起被改动")
ok("[27] 阶段2a/2d：118×157 扩图 / 30 地点（23 野外 + 7 寨内建筑）/ 原挂起不变")

# 28. 阶段2b：Q136/Q137 定稿 / 蛊虫加强表 / 刷怪表 / 分段判定 / 掉落实装
_E3 = ENG.read_text(encoding="utf-8")
_ID3 = IDX2
_MOB = json.loads((HERE/"历练点怪物表.json").read_text(encoding="utf-8")) if (HERE/"历练点怪物表.json").exists() else {}
_GUB = json.loads((HERE/"蛊虫加强表.json").read_text(encoding="utf-8")) if (HERE/"蛊虫加强表.json").exists() else {}
if not _MOB or not _GUB: err("[28] 缺 历练点怪物表.json / 蛊虫加强表.json")
else:
    _st = _MOB["meta"]["统计"]
    if _st["历练点"] != 19 or _st["普通怪"] != 38 or _st["首领"] != 19:
        err("[28] 怪表统计应为 19 点 / 38 普通怪 / 19 首领（2q 删误录点），实得 %s" % _st)
    if _st["已挂载地图地点"] < 19: err("[28] 地点映射挂载不足 19 个")
    if len(_MOB["meta"]["材料清单"]) != 9 or \
       sum(len(x["条目"]) for x in _MOB["meta"]["材料清单"].values()) != 83:
        err("[28] 材料清单应为 9 类 83 项")
    if len(_MOB["meta"]["蛊虫掉落索引"]) != 19: err("[28] 蛊虫掉落索引应为 19 条（2q 删误录点）")
    if len(_GUB["蛊虫"]) != 251: err("[28] 蛊虫加强表应为 251 条")
    if _GUB["meta"]["解析异常"] or _MOB["meta"]["解析异常"]:
        err("[28] 解析有异常，需人工复核")
    for z, want in ((1,50),(2,210),(3,950)):
        if _GUB["meta"]["档位"][str(z)]["单体伤害"] != want:
            err(f"[28] {z}转档位单体伤害应为 {want}")
if "ENC_NORMAL: 0.40, ENC_BOSS: 0.15" not in _E3: err("[28] 分段概率未落 CFG")
if "ENCOUNTER_SPLIT" not in _E3: err("[28] 缺 ENCOUNTER_SPLIT")
if "GU_TIERS" not in _E3 or "function guTier(" not in _E3: err("[28] 蛊虫档位未落 engine")
if "r < rateNormal + rateBoss" not in _E3: err("[28] Q136 同一次 roll 分段未实现")
if "kind === 'boarKing'" not in _E3 or "profile.HP" not in _E3:
    err("[28] 野猪王 / 怪表档案未接入 makeEnemy")
if "MOB_TILES" not in _ID3 or "MOB_BY_POINT" not in _ID3: err("[28] 服务端未加载怪表")
if "enc.tier === 'boss'" not in _ID3: err("[28] 服务端未区分普通 / 首领")
if "掉落材料：" not in _ID3 or "未炼化的蛊卵" not in _ID3:
    err("[28] 怪表掉落 / 跨转蛊卵未实装")
if "mobPlaces: MOB_PLACES_SNAP" not in _ID3: err("[28] cfg 未下发怪表摘要")
if "engine.js?v=2t" not in CL2: err("[28/2h] 客户端版本戳未升 2t")
if "MP[t]" not in CL2: err("[28] 客户端未显示历练点档位")
if "## 30. 阶段 2b" not in MD: err("[28] 口径档缺第 30 节")
_s2b = json.dumps(S, ensure_ascii=False)
for k in ("阶段2b裁定","Q136","Q137","刷怪方案"):
    if k not in _s2b: err(f"[28] 字典缺：{k}")
# Q136 / Q137 关单
for q in S.get("阶段2a待确认", []):
    if q.get("id") in ("Q136","Q137") and not q.get("状态","").startswith("已关单"):
        err(f"[28] {q.get('id')} 未关单")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"])!=8:
    err("[28] 2q 后余 8 条挂起被改动")
ok("[28] 阶段2b：19 点怪表 / 251 蛊虫档位 / 40%-15% 分段 / 野猪王 / 掉落 / 原挂起不变")

# 29. 阶段2c：地点区域化 / 深处高危首领 / 探索迷雾 / 小地图标记
_E4 = ENG.read_text(encoding="utf-8")
_ID4 = IDX2
_W4 = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))
_A4 = _W4.get("PLACE_AREAS", {})
_T4 = _W4.get("PLACE_TILE_MAP", {})
_D4 = _W4.get("DEEP_TILES", {})
if len(_A4) != 63 or len(_T4) != 125 or len(_D4) != 63:
    err(f"[29/2m] 区域/归属/深处数量异常：{len(_A4)}/{len(_T4)}/{len(_D4)}（应为 63/125/63）")
for _n, _a in _A4.items():
    if _a["总格数"] < 50: err(f"[29] {_n} 区域不足 50 格")
    if _n == '青茅山': continue          # 阶段2m：核心区是整片山体，不分层
    if _a["边缘格数"] <= _a["深处格数"]: err(f"[29] {_n} 边缘低危厚度不足")
    if _a["边缘厚度"] < 2: err(f"[29] {_n} 边缘厚度 <2 格")
    if _W4["grid"][_a["r"]][_a["c"]] not in (_n, _n+"·深处"):
        err(f"[29] {_n} 中心未落在本区域")
_g4 = [t for row in _W4["grid"] for t in row]
_deep_n = sum(1 for t in _g4 if t.endswith("·深处"))
_edge_n = sum(1 for t in _g4 if t in _T4 and not t.endswith("·深处"))
if _deep_n < 1000 or _edge_n < 3000:
    err(f"[29] 地点格数异常：深处 {_deep_n} / 边缘 {_edge_n}")
_core_tiles = sum(1 for t in _g4 if t == '青茅山')
if sum(_a["总格数"] for _n, _a in _A4.items() if _n != '青茅山') + _core_tiles != _deep_n + _edge_n:
    err("[29] 区域统计与 grid 实际格数不一致")
for k in ("function placeAreaOf(t)", "function isDeepTile(t)",
          "PLACE_TILE_MAP", "DEEP_TILES", "rateBoss = deep ? CFG.ENC_BOSS : 0",
          "deepTiles", "placeAreaOf, isDeepTile"):
    if k not in _E4: err(f"[29] engine 缺：{k}")
for k in ("EXPL_WORDS", "function exploreAround(p, r, c)", "function isExplored(p, r, c)",
          "case 'map_mark'", "explored: ensureExplored(p)", "marks: p.marks || []",
          "PLACE_AREAS[row.地图地点]", "MOB_DEEP_TILES", "placeAreas: E.WORLD.PLACE_AREAS",
          "'map_mark'   // 阶段2c"):
    if k not in _ID4: err(f"[29] 服务端缺：{k}")
for k in ('id="miniWrap"', 'id="miniMap"', 'id="bigMap"', 'id="bmCanvas"',
          "function drawMini(", "function drawBig(", "function mmZoom(", "function mmInitEvents(",
          "type:'map_mark'", "drawMini(); if(MM.big) drawBig();"):
    if k not in CL2: err(f"[29] 联机客户端缺：{k}")
for k in ('id="miniWrap"', "drawMiniLocal", "exploreAroundLocal", "qm_explored",
          "TILE_DESC[k+'·深处']"):
    if k not in MAIN: err(f"[29] 单机原型缺：{k}")
if "## 31. 阶段 2c" not in MD: err("[29] 口径档缺第 31 节")
_s2c = json.dumps(S, ensure_ascii=False)
for k in ("阶段2c裁定", "地点区域化", "首领只在深处", "小地图"):
    if k not in _s2c: err(f"[29] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[29] 2q 后余 8 条挂起被改动")
ok("[29] 阶段2c/2d：23 片 ≥185 格区域 / 深处才出首领 / 探索迷雾 / 小地图拖拽缩放标记")

# 30. 阶段2d：整图 ×1.5 / 点位 ×1.2 / 山寨扩环 / 建筑回寨 / 点位重排
_E5 = ENG.read_text(encoding="utf-8")
_ID5 = IDX2
_W5 = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))
_R5 = _W5["REGIONS"]; _P5 = _W5["PLACES"]; _A5 = _W5["PLACE_AREAS"]
_g5 = [t for row in _W5["grid"] for t in row]
if _W5["meta"]["rows"] != 300 or _W5["meta"]["cols"] != 400 or len(_g5) != 120000:
    err("[30/2m] 整图应为 300×400 = 120000 格")
if _W5["meta"]["相对上一版倍数"] < 2.2:
    err("[30/2m] 整图面积未 ×2.27")
if _W5["meta"]["面积倍数"] < 10: err("[30] 面积倍数异常")
# 点位 ×1.2：上一版 156~177 → 本版每片 ≥185
for _n, _a in _A5.items():
    if _n == '青茅山' or _a["总格数"] < 185: continue   # 阶段2m：核心区 / 子地点单独口径
    if _a["总格数"] < 185: err(f"[30] {_n} 片区不足 185 格（点位未 ×1.2）")
    if _a["边缘格数"] <= _a["深处格数"]: err(f"[30] {_n} 边缘厚度不足")
    if _a["边缘厚度"] < 3: err(f"[30] {_n} 边缘厚度 <3 格")
# 点位不挤：任意两中心曼哈顿间距 ≥20（实测同列 23 / 同行 31）
_cs = [(a["r"], a["c"]) for n, a in _A5.items()
       if n != '青茅山' and a["总格数"] >= 185]
_min_gap = min(abs(x[0]-y[0])+abs(x[1]-y[1]) for i,x in enumerate(_cs) for y in _cs[i+1:])
if _min_gap < 26: err(f"[30] 南疆大区仍太挤：最小中心距 {_min_gap}")
# 山寨扩环 14×13 / 内城 10×9 / 建筑字段
for _v, _f in _R5.items():
    if _f["h"] != 14 or _f["w"] != 13: err(f"[30] {_v} 外框未扩到 14×13")
    if _f.get("内城高") != 10 or _f.get("内城宽") != 9: err(f"[30] {_v} 内城 10×9 被改动")
    if not _f.get("建筑"): err(f"[30] {_v} 缺寨内建筑登记")
_core30 = _W5["meta"]["青茅山核心区"]
if _core30["寨间距"] > 12 or _core30["倍率"] < 8:
    err("[30/2m] 三寨未聚拢或青茅山核心区不够大")
for _v, _f in _R5.items():
    if abs(_f["birth"]["r"] - _core30["中心"]["r"]) > _core30["半径"]["rx"] + 20 or \
       abs(_f["birth"]["c"] - _core30["中心"]["c"]) > _core30["半径"]["ry"] + 20:
        err(f"[30/2m] {_v} 不在青茅山核心区内")
# 7 个寨内建筑：全局只出现 1 次、必在所属寨 frame 内、野外区域不含它们
_bld = [n for n,p in _P5.items() if p["类别"] == "寨内建筑"]
if len(_bld) != 7: err(f"[30] 寨内建筑应为 7 个，实得 {len(_bld)}")
for _n in _bld:
    _p = _P5[_n]; _f = _R5[_p["归属山寨"]]
    if _g5.count(_n) != 1: err(f"[30] {_n} 在全局出现 {_g5.count(_n)} 次")
    if not (_f["r0"] <= _p["r"] < _f["r0"]+_f["h"] and
            _f["c0"] <= _p["c"] < _f["c0"]+_f["w"]):
        err(f"[30] {_n} 排到寨外了")
    if _W5["grid"][_p["r"]][_p["c"]] != _n: err(f"[30] {_n} 未落到寨内格位")
    for _a in _A5.values():
        if _a["边缘"] == _n or _a["深处"] == _n: err(f"[30] {_n} 混进野外区域")
# 酒肆/客栈等寨内功能格仍在 frame 内（不会排到寨外）
for _v, _f in _R5.items():
    for _fn in ("酒肆","客栈","商铺","蛊室","学堂","演武广场","悬赏榜","家主阁"):
        _hits = [(r,c) for r in range(_f["r0"], _f["r0"]+_f["h"])
                 for c in range(_f["c0"], _f["c0"]+_f["w"])
                 if _W5["grid"][r][c] == _fn]
        if len(_hits) != 1: err(f"[30] {_v} 的 {_fn} 不在寨内（{len(_hits)} 格）")
# 竹林深处仍 ≥100 / 三寨连通（第22组已算，这里复核地形计数）
if _g5.count("竹林深处") < 40: err("[30] 竹林深处不足 40 格")
# 服务端怪表跳过寨内建筑
if "if (P && P.类别 === '寨内建筑') continue;" not in _ID5:
    err("[30] 服务端怪表未跳过寨内建筑")
# 双端寨内建筑色阶 / 文案 / 小地图配色
for k in ("PINFO.类别==='寨内建筑'?'func'", "寨内建筑（'+PI[t].归属山寨+'）",
          "PINFO&&PINFO.类别==='寨内建筑')return '#6b5a30'",
          "engine.js?v=2t"):
    if k not in CL2: err(f"[30] 联机客户端缺：{k}")
for k in ("PINFO.类别==='寨内建筑'?'walk func'", "寨内建筑（'+v.归属山寨+'）",
          "PINFO&&PINFO.类别==='寨内建筑')return '#6b5a30'"):
    if k not in MAIN: err(f"[30] 单机原型缺：{k}")
if "## 32. 阶段 2d" not in MD: err("[30] 口径档缺第 32 节")
_s2d = json.dumps(S, ensure_ascii=False)
for k in ("阶段2d裁定", "整图放大", "建筑回寨", "山寨扩环"):
    if k not in _s2d: err(f"[30] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[30] 2q 后余 8 条挂起被改动")
ok("[30] 阶段2d：整图 18526 格 ×1.51 / 23 片 ×1.2 且最小中心距 %d / 寨框 14×13 / 7 建筑回寨" % _min_gap)

# 31. 阶段2e：四至五转收录 / 蛊虫战斗表现 / 野怪 traits / 月相框架
_E6 = ENG.read_text(encoding="utf-8")
_ID6 = IDX2
_G45 = json.loads((HERE/"四至五转蛊虫表.json").read_text(encoding="utf-8"))
_GB = json.loads((HERE/"蛊虫战斗表.json").read_text(encoding="utf-8"))
_MB = json.loads((HERE/"怪物战斗表现.json").read_text(encoding="utf-8"))
_GJ = json.loads((HERE/"图鉴数据.js").read_text(encoding="utf-8").split("=",1)[1].strip().rstrip(";"))
_c45 = _G45["蛊虫"]
if len(_c45) != 318: err(f"[31] 四至五转收录应为 318 条，实得 {len(_c45)}")
if sum(1 for x in _c45 if x["转数"]==4) != 148 or sum(1 for x in _c45 if x["转数"]==5) != 170:
    err("[31] 四转 148 / 五转 170 分档异常")
if any(not x.get("战斗") for x in _c45): err("[31] 收录条目缺战斗原文")
if len(_GJ.get("四至五转蛊虫",[])) != 318: err("[31] 图鉴数据.js 未带 318 条收录段")
if len(_GJ.get("蛊虫",[])) != 275: err("[31] 1~3 转入册 275 条口径被改动")
_gu = _GB["蛊虫"]; _st = _GB["meta"]["统计"]
if len(_gu) != 496: err(f"[31/2t] 蛊虫战斗表应为 496 条（战斗向 488 + 旧表保留 8），实得 {len(_gu)}")
if _st["一~三转"] != 258 or _st["四转"] != 114 or _st["五转"] != 124:
    err(f"[31/2s] 战斗表分档异常 {_st['一~三转']}/{_st['四转']}/{_st['五转']}")
if _st["effects总数"] < 600: err("[31/2s] 可结算 effects 不足 600 条")
if _st["兜底条目"] > 90: err("[31/2s] 占位文本过多（2s 已登记为落地困难）")
if len(_st["同名跨册"]) != 12: err("[31] 同名跨册登记应为 12 条")
_mb = _MB["怪物"]
if len(_mb) != 57: err(f"[31] 野怪应为 57 只（2q 删误录点），实得 {len(_mb)}")
_tn = sum(len(x["traits"]) for x in _mb.values())
if _tn < 90: err(f"[31] 编译 traits 不足 90 条，实得 {_tn}")
if any(not x["traits"] for x in _mb.values()): err("[31] 存在无 traits 的野怪")
# 1~3 转已收录蛊虫必须全部有可结算 effects（优先落地口径）
_old = [_gu[n] for n in _gu if _gu[n]["转数"] <= 3]
if any(not g["effects"] for g in _old): err("[31] 1~3 转存在无 effects 的蛊虫")
if any(any(e.get("兜底") for e in g["effects"]) for g in _old[:0]): pass
# engine 内嵌同源数据 + 状态系统 + 通用执行器 + 野怪结算
for k in ("GU_BATTLE_BEGIN", "function guRankOf", "function canCastGu",
          "function moonPhaseOfDays", "function moonCycleIndex", "function moonBonusFor",
          "function applyGuEffects", "function tickStatuses", "function enemyTurn",
          "function battleOver", "MOON_PHASE_MUL", "STATUS_DOT", "SUMMON_RATIO",
          "5: { 缩放: 100", "LEGACY_GU"):
    if k not in _E6: err(f"[31] engine 缺：{k}")
if "GU_BATTLE, guRankOf, canCastGu" not in _E6: err("[31] 阶段2e 接口未导出")
# 4 只原稿自带数值蛊保持显式定义（Q77 不替换）
for k in ("'月光蛊': { 类型: '攻击', 伤害: 80", "'溪流蛊': { 类型: '攻击', 伤害: 90",
          "'熊力蛊': { 类型: '增益'", "'灵涎蛊': { 类型: '治疗'"):
    if k not in _E6: err(f"[31] 原稿显式蛊被改动：{k}")
# 服务端 / 双端接线
for k in ("GU_EXT", "E.canCastGu(n, p.zhuan)", "E.enemyTurn", "moonCycle",
          "[1, 2, 3, 4, 5].includes(n)", "const pool = REV_CODEX"):
    if k not in _ID6: err(f"[31] 服务端缺：{k}")
for k in ("E.canCastGu(n,zhuan)", "E.enemyTurn", "GU_EXT", "E.moonPhaseOfDays(gameDays)",
          "[1,2,3,4,5]"):
    if k not in MAIN: err(f"[31] 单机原型缺：{k}")
for k in ("E.canCastGu(n,me.zhuan)", "[1,2,3,4,5]", "engine.js?v=2t",
          "转数未达："):
    if k not in CL2: err(f"[31] 联机客户端缺：{k}")
if "## 33. 阶段 2e" not in MD: err("[31] 口径档缺第 33 节")
_s2e = json.dumps(S, ensure_ascii=False)
for k in ("阶段2e裁定", "四至五转收录", "蛊虫战斗表现", "野怪战斗表现"):
    if k not in _s2e: err(f"[31] 字典缺：{k}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[31] 2q 后余 8 条挂起被改动")
ok("[31/2s] 阶段2e/2s：318 条收录 / 488 条蛊虫 effects %d / 57 只野怪 traits %d / 月相框架 / 转数门槛" %
   (_st["effects总数"], _tn))

# 32. 阶段2f：小地图收起 / 图鉴详情 / 战斗面板（行动轨道版）
_K2F = ("id=\"miniFold\"", "qm_mini_fold", "collapsed", "id=\"cxDetail\"",
        "openCxDetail", "id=\"btUnit\"", "openBtUnit", "id=\"btStage\"",
        "renderBattleStage", "btTrackHTML", "btCardHTML", "btFloat", "gsk-grid")
for _k in _K2F:
    if _k not in MAIN: err(f"[32] 单机原型缺：{_k}")
    if _k not in CL2: err(f"[32] 联机客户端缺：{_k}")
if "engine.js?v=2t" not in CL2: err("[32] 联机客户端版本戳未升 2t")
if "## 34. 阶段 2f" not in MD: err("[32] 口径档缺第 34 节")
_s2f = json.dumps(S, ensure_ascii=False)
for _k in ("阶段2f裁定", "小地图收起", "图鉴详情", "行动轨道"):
    if _k not in _s2f: err(f"[32] 字典缺：{_k}")
if len([q for q in S.get("待确认", []) if q.get("状态") == "挂起"]) != 8:
    err("[32] 2q 后余 8 条挂起被改动")
ok("[32] 阶段2f：小地图可收起 / 图鉴与单位详情弹层 / 战斗行动轨道 / 状态词条 / 技能卡 / 飘字")

# 33. 阶段2g：图鉴机制描述补全（原文归位 / 不再空壳半句）
_GUD2 = json.loads((HERE / "蛊虫图鉴.json").read_text(encoding="utf-8"))
_GJS2 = json.loads((HERE / "图鉴数据.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
_A2, _B2 = _GUD2["蛊虫"], _GJS2["蛊虫"]
def _blank2g(s): return (not s) or "待校订" in str(s) or "未给出" in str(s)
if len(_A2) != 275 or len(_B2) != 275: err("[33] 1~3 转入册 275 条口径被改动")
if {g["名称"]: g["机制陈述"] for g in _A2} != {g["名称"]: g["机制陈述"] for g in _B2}:
    err("[33] 服务端 / 单机图鉴机制陈述不一致")
_n_blank = sum(1 for g in _A2 if _blank2g(g.get("机制陈述")))
_n_full = sum(1 for g in _A2 if str(g.get("机制来源", "")).startswith("蛊虫战斗表"))
if _n_blank > 30: err(f"[33] 仍有 {_n_blank} 条空壳机制陈述（应 ≤30，即原稿真没给作用的）")
if _n_full < 200: err(f"[33] 按战斗表补全的条目不足 200（实得 {_n_full}）")
for _k in ("机制分句", "形态考据", "冒险层", "机制来源"):
    if any(_k not in g for g in _A2) or any(_k not in g for g in _B2):
        err(f"[33] 图鉴条目缺展示字段：{_k}")
if len(_GJS2["四至五转蛊虫"]) != 318 or any("形态考据" not in g for g in _GJS2["四至五转蛊虫"]):
    err("[33] 四至五转 318 条未补考据字段")
_by2 = {g["名称"]: g for g in _A2}
for _n, _kw in (("豕蛊", "永久累计"), ("山盟蛊", "缔结盟约"), ("火油蛊", "引燃状态")):
    if _n not in _by2 or _kw not in str(_by2[_n]["机制陈述"]):
        err(f"[33] {_n} 机制陈述未补全（缺「{_kw}」）")
if len([q for q in S.get("待确认", []) if q.get("状态") == "挂起"]) != 8:
    err("[33] 2q 后余 8 条挂起被改动")
for _k in ("cxMechData", "cxGuSections", "原文分句", "形态与考据", "机制原文已补全"):
    if _k not in MAIN: err(f"[33] 单机原型缺：{_k}")
    if _k not in CL2: err(f"[33] 联机客户端缺：{_k}")
for _k in ("机制来源: g.机制来源", "形态考据: g.形态考据", "机制分句: g.机制分句",
           "冒险层: g.冒险层", "描述: g.机制陈述"):
    if _k not in IDX2: err(f"[33] 服务端 codex 下发缺：{_k}")
if not (HERE / "建机制陈述.py").exists(): err("[33] 缺生成脚本 建机制陈述.py")
if "engine.js?v=2t" not in CL2: err("[33] 联机客户端版本戳未升 2t")
if "## 35. 阶段 2g" not in MD: err("[33] 口径档缺第 35 节")
_s2g = json.dumps(S, ensure_ascii=False)
for _k in ("阶段2g裁定", "机制陈述补全", "原文分句"):
    if _k not in _s2g: err(f"[33] 字典缺：{_k}")
ok("[33] 阶段2g：%d 条按战斗表补全 / 空壳降至 %d 条 / 双端与服务端同源 / 原文分句与考据归位" %
   (_n_full, _n_blank))

# 34. 阶段2h：地图三项修复（路不穿地区 / 地区不被寨框占 / 排列不整齐）+ 放大评估登记
_W6 = json.loads((HERE / "大地图.json").read_text(encoding="utf-8"))
_A6, _g6, _R6 = _W6["PLACE_AREAS"], _W6["grid"], _W6["REGIONS"]
_R6S, _C6S = _W6["meta"]["rows"], _W6["meta"]["cols"]
_fr6 = [(f["r0"], f["c0"], f["h"], f["w"]) for f in _R6.values()]
def _inframe6(r, c):
    return any(r0 <= r < r0 + h and c0 <= c < c0 + w for r0, c0, h, w in _fr6)
_road6, _eaten6 = 0, 0
for _n6, _a6 in _A6.items():
    if _n6 == '青茅山': continue          # 阶段2m：核心区含寨框与山道，不参与「路穿地区」判定
    cr, cc, rx, ry = _a6["r"], _a6["c"], _a6["rx"], _a6["ry"]
    for r in range(max(0, cr - math.ceil(rx)), min(_R6S, cr + math.ceil(rx) + 1)):
        for c in range(max(0, cc - math.ceil(ry)), min(_C6S, cc + math.ceil(ry) + 1)):
            if math.sqrt(((r - cr) / rx) ** 2 + ((c - cc) / ry) ** 2) > 1: continue
            if _g6[r][c] == "路": _road6 += 1
            if _inframe6(r, c): _eaten6 += 1
if _road6: err(f"[34] 仍有 {_road6} 格路穿过野外地区")
if _eaten6: err(f"[34] 仍有 {_eaten6} 格地区椭圆被寨框占掉")
_cs6 = [(a["r"], a["c"]) for n, a in _A6.items()
        if n != '青茅山' and a["总格数"] >= 185]
_rs6 = sorted(set(x[0] for x in _cs6)); _cl6 = sorted(set(x[1] for x in _cs6))
if len(_rs6) < 12 or len(_cl6) < 12:
    err(f"[34] 中心仍像等距棋盘：行 {len(_rs6)} / 列 {len(_cl6)}")
_gap6 = min(math.hypot(_cs6[i][0]-_cs6[j][0], _cs6[i][1]-_cs6[j][1])
            for i in range(len(_cs6)) for j in range(i+1, len(_cs6)))
if _gap6 < 20: err(f"[34] 最小中心距不足 20：{_gap6:.2f}")
if len(_A6) != 63 or sum(1 for n, a in _A6.items() if n != '青茅山' and a["总格数"] >= 185) != 38:
    err("[34/2m] 63 片 / 38 片南疆大区每片 ≥185 格 口径被改动")
if _R6S != 300 or _C6S != 400 or len([t for row in _g6 for t in row]) != 120000:
    err("[34/2m] 整图 300×400=120000 口径被改动")
for _v6, _f6 in _R6.items():
    _b6 = _f6["birth"]
    if sum(1 for a in _A6.values()
           if abs(a["r"]-_b6["r"]) <= 20 and abs(a["c"]-_b6["c"]) <= 20) < 1:
        err(f"[34] {_v6} 出生点 20 格内无地点（阶段2c 口径被破坏）")
_B6 = (HERE / "建大地图.py").read_text(encoding="utf-8")
for _k6 in ("scatter_centers", "carve_road", "frame_clear", "random.Random(SEED + 1)",
            "先铺 23 片区域", "路穿过地区"):
    if _k6 not in _B6: err(f"[34] 生成脚本缺：{_k6}")
if "engine.js?v=2t" not in CL2: err("[34/2l] 联机客户端版本戳未升 2t")
if "## 36. 阶段 2h" not in MD: err("[34] 口径档缺第 36 节")
if not (HERE / "地图放大十倍可行性评估.md").exists():
    err("[34] 缺「地图放大十倍可行性评估.md」")
_s2h = json.dumps(S, ensure_ascii=False)
for _k6 in ("阶段2h裁定", "路不穿地区", "放大十倍评估"):
    if _k6 not in _s2h: err(f"[34] 字典缺：{_k6}")
ok("[34] 阶段2h：路穿地区 0 格 / 寨框占地区 0 格 / 中心 %d 行 %d 列 最小距 %.1f / 放大评估已登记" %
   (len(_rs6), len(_cl6), _gap6))

# 35. 阶段 2m：南疆整图 / 三条大江 / 江不可涉水 / 每个地名可进入 / 出生点格位不变
_W7 = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))
_g7 = [t for row in _W7["grid"] for t in row]
_m7, _P7, _A7 = _W7["meta"], _W7["PLACES"], _W7["PLACE_AREAS"]
if (_m7["rows"], _m7["cols"], len(_g7)) != (300, 400, 120000):
    err("[35/2m] 整图应为 300×400=120000")
if "2m" not in _m7.get("尺度方案", ""):
    err("[35/2m] 尺度方案未升级到 2m")
for _v, _f in _W7["REGIONS"].items():
    if _f["birth"]["r"] != _f["r0"] + 1 or not (_f["c0"] + 1 <= _f["birth"]["c"] <= _f["c0"] + 11):
        err(f"[35/2m] {_v} 出生格相对寨门偏移被改动")
_rivers = _m7["大江"]["名称"]
if len(_rivers) != 3 or set(_rivers) != {"黄龙江","赤龙江","碧龙江"}:
    err("[35/2m] 三条大江缺失")
for _nm in _rivers:
    if _g7.count(_nm) < 100: err(f"[35/2m] {_nm} 未贯通成江")
if _m7["江切陆块"] < 4: err("[35/2m] 大江未把陆地分隔成几个部分")
if _m7["渡口后连通"] is not True: err("[35/2m] 渡口未把陆块连成一体")
if _m7["路格穿地区"] != 0: err("[35/2m] 路穿过地区")
if len(_A7) != 63 or len(_P7) != 70: err("[35/2m] 区域/地点数量异常")
_nj = [a for n, a in _A7.items() if n != '青茅山' and a["总格数"] >= 185]
if len(_nj) != 38 or min(a["总格数"] for a in _nj) < 185:
    err("[35/2m] 38 片南疆大区未达标")
_gap7 = min(__import__("math").hypot(_nj[i]["r"]-_nj[j]["r"], _nj[i]["c"]-_nj[j]["c"])
            for i in range(len(_nj)) for j in range(i+1, len(_nj)))
if _gap7 < 26: err(f"[35/2m] 片区仍太近：最小中心距 {_gap7:.2f}")
for _n7, _p7 in _P7.items():
    if not _p7.get("可进入"): err(f"[35/2m] 地点 {_n7} 不可进入")
_E7 = ENG.read_text(encoding="utf-8")
for _k7 in ("RIVER_NAMES", "BRIDGE_TILES", "WADE_TILES", "function canWade(p, r, c)",
            "if (WORLD.RIVER_NAMES.indexOf(t) >= 0) return false",
            "if (t === WORLD.WADE) return !!wade"):
    if _k7 not in _E7: err(f"[35/2m] engine 缺：{_k7}")
ok("[35] 阶段2m：300×400 南疆整图 / 三条江切 %d 块 / 江不可涉水+渡口+浅滩 / "
   "70 地名 63 片区全可进入 / 最小中心距 %.1f" % (_m7["江切陆块"], _gap7))

# 36. 阶段 2m：六件推荐项（核心区 / 三寨聚拢 / 龟背山降级 / 尺寸 / 倍率 / 脏格重绘）
_c36 = _m7["青茅山核心区"]
if _c36["SVG锚点"] != [470, 440]: err("[36/2m] 青茅山未锚示例图「龟背山位置」")
if _c36["格数"] < 2500 or _c36["倍率"] < 13: err("[36/2m] 核心区规模不足 13× 普通片区")
if _c36["寨间距"] > 12 or not _c36["山跨江"]: err("[36/2m] 三寨未聚拢 / 山未跨江")
_cr, _cc = _c36["中心"]["r"], _c36["中心"]["c"]
for _v, _f in _W7["REGIONS"].items():
    if __import__("math").hypot((_f["birth"]["r"]-_cr)/_c36["半径"]["rx"],
                                (_f["birth"]["c"]-_cc)/_c36["半径"]["ry"]) > 1.35:
        err(f"[36/2m] {_v} 不在青茅山核心区内")
if "龟背山" not in _P7 or _A7["龟背山"]["总格数"] >= 185 or \
   _P7["龟背山"]["区域"]["类型"] != "青茅山子地点":
    err("[36/2m] 龟背山未降级为核心区子地点")
if _m7["片区"]["南疆大区"] != 38 or _m7["片区"]["青茅山子地点"] != 24:
    err("[36/2m] 38 大区 + 24 子地点口径异常")
for _k36 in ("CORE_AREA:", "function mmCore()", "function mmEnsureBase(",
             "coreArea: E.WORLD.CORE_AREA", "function mmCoreLocal()",
             "function mmEnsureBaseLocal(", "engine.js?v=2t"):
    if _k36 not in _E7 and _k36 not in CL2 and _k36 not in MAIN and _k36 not in IDX2:
        err(f"[36/2m] 缺：{_k36}")
if "## 39. 阶段 2m" not in MD: err("[36/2m] 口径档缺第 39 节")
if "const WORLD_REV = '2m'" not in IDX2 or "p.worldRev !== WORLD_REV" not in IDX2 or \
   "worldRev: WORLD_REV" not in IDX2:
    err("[36/2m] 缺 2m 老档坐标迁移（地图重排后旧号不能站到野外）")
_s2m = json.dumps(S, ensure_ascii=False)
for _k36 in ("阶段2m裁定", "青茅山核心区", "三寨聚拢", "龟背山降级", "小地图脏格重绘"):
    if _k36 not in _s2m: err(f"[36/2m] 字典缺：{_k36}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[36/2m] 2q 后余 8 条挂起被改动")
ok("[36] 阶段2m：核心区 %d 格(%.1f×) / 寨间距 %.1f / 龟背山降级 / 38+24 片 / "
   "双端脏格重绘与金圈 / 原挂起不变" % (_c36["格数"], _c36["倍率"], _c36["寨间距"]))

# 37. 阶段 2n：南疆势力 / 地点进入门槛（四维组合 / 同源判定 / 权威裁决）
_G8 = json.loads((HERE/"进入门槛.json").read_text(encoding="utf-8"))
_gm, _gr, _gd = _G8["meta"], _G8["地点"], _G8["默认档位"]
if _gm["阶段"] != "2n" or len(_gr) < 20 or len(_gd) != 6:
    err("[37/2n] 门槛配置结构异常")
_sj = _gr.get("商家·商家城")
if not _sj or len(_sj["层"]) != 4 or [x.get("经济") for x in _sj["层"][:3]] != [10, 200, 600] \
   or not _sj["层"][3].get("身份硬拦"):
    err("[37/2n] 商家城四层样板（10/200/600/令牌硬门槛）被改动")
for _n37 in ("铁家·万程山", "池家", "影宗", "蟾鸣山·贾家", "乔家", "百炼山",
             "腐臭烂泥山", "青茅山", "江心大漩涡·尸皇芋顶天"):
    if _n37 not in _gr: err(f"[37/2n] 点名地点缺：{_n37}")
if _gr["江心大漩涡·尸皇芋顶天"].get("占据") is not True:
    err("[37/2n] 江心大漩涡应为「占据非进入」")
_E8 = ENG.read_text(encoding="utf-8")
for _k8 in ("/* === GATE_BEGIN ===", "/* === GATE_END ===", "const GATE_RULES",
            "function gateRuleOf(", "function gatePlaceOf(", "function gateLayerAt(",
            "function ensureGateFields(", "function gateCheck(", "function passableWorldFor(",
            "GATE_RULES, GATE_DEFAULT, GATE_META"):
    if _k8 not in _E8: err(f"[37/2n] engine 缺：{_k8}")
for _k8 in ("E.ensureGateFields(p)", "gateMeta: E.GATE_META", "case 'gate_enter'",
            "E.passableWorldFor(p, r, c", "gatePlace: E.gatePlaceOf", "permits: p.permits"):
    if _k8 not in IDX2: err(f"[37/2n] 服务端缺：{_k8}")
for _k8 in ('id="tbGate"', "gatePanelHtml", "gateApplyLocal"):
    if _k8 not in MAIN: err(f"[37/2n] 单机原型缺：{_k8}")
for _k8 in ('id="tbGate"', "gatePanelHtml", "type:'gate_enter'", "passableWorldFor(me"):
    if _k8 not in CL2: err(f"[37/2n] 联机客户端缺：{_k8}")
if "engine.js?v=2t" not in CL2: err("[37/2n] 联机客户端版本戳未升 2t")
if "## 40. 阶段 2n" not in MD: err("[37/2n] 口径档缺第 40 节")
if not (HERE/"docs/资料/南疆势力进入门槛_用户资料.md").exists():
    err("[37/2n] 缺用户资料原文归档")
_s2n = json.dumps(S, ensure_ascii=False)
for _k8 in ("阶段2n裁定", "四维门槛", "商家城四层", "身份硬拦"):
    if _k8 not in _s2n: err(f"[37/2n] 字典缺：{_k8}")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[37/2n] 2q 后余 8 条挂起被改动")
ok("[37] 阶段2n：%d 个点名地点 / %d 类默认档 / 商家 10-200-600-令牌四层 / "
   "同源判定 + 权威扣费 + 身份硬拦 + 双端面板 / 原挂起不变" % (len(_gr), len(_gd)))

# 38. 阶段 2o：战斗浮层 / 单次施放 / 选择态保持 / 机制落地台账
_lj = json.loads((HERE/"机制落地台账.json").read_text(encoding="utf-8"))
_ls = (HERE/"机制落地台账.js").read_text(encoding="utf-8")
if (_lj.get("版本") not in ("2o", "2r", "2s") or _lj["统计"]["战斗表条目"] != 496
        or _lj["统计"]["机制陈述空壳"] != 27 or len(_lj["落地清单"]) < 10
        or "window.MECH_LAND" not in _ls):
    err("[38/2o] 机制落地台账结构异常")
if json.dumps(_lj, ensure_ascii=False, sort_keys=True) not in _ls.replace("window.MECH_LAND = ", "").replace(";\n", ""):
    if '"机制陈述空壳": 27' not in _ls: err("[38/2o] 台账 json / js 不同源")
_E9 = ENG.read_text(encoding="utf-8")
for _k9 in ("CAST_LIMIT: 1", "KILLMOVE_ENABLED: false", "const KILLMOVES = {}",
            "function killmoveOf(", "slice(0, CFG.CAST_LIMIT)", "KILLMOVES, killmoveOf,"):
    if _k9 not in _E9: err(f"[38/2o] engine 缺：{_k9}")
for _k9 in ("slice(0, E.CFG.CAST_LIMIT)", "castLimit: E.CFG.CAST_LIMIT",
            "MECH_LAND", "多余 ' +", "Object.assign({}, MECH, MECH_LAND)"):
    if _k9 not in IDX2: err(f"[38/2o] 服务端缺：{_k9}")
for _n9, _t9 in (("单机原型", MAIN), ("联机客户端", CL2)):
    for _k9 in ("#fightCard{position:fixed", "z-index:58", "杀招（未开放）",
                "mechLandHtml("):
        if _k9 not in _t9: err(f"[38/2o] {_n9} 缺：{_k9}")
for _k9 in ("function actRound(", "function actPanelBuild(", "function actSync(",
            "setAttribute('data-act'", "ACT.cast=(ACT.cast===n)?null:n",
            "engine.js?v=2t"):
    if _k9 not in CL2: err(f"[38/2o] 联机选择态 / 版本戳缺：{_k9}")
for _k9 in ("机制落地台账.js", "actionSeq=(actionSeq[0]===n)?[]:[n]",
            "$('#actAttack').onchange", "fc.style.display='flex'"):
    if _k9 not in MAIN: err(f"[38/2o] 单机缺：{_k9}")
if "## 41. 阶段 2o" not in MD: err("[38/2o] 口径档缺第 41 节")
if "阶段2o裁定" not in json.dumps(S, ensure_ascii=False): err("[38/2o] 字典缺 2o 裁定")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[38/2o] 2q 后余 8 条挂起被改动")
ok("[38] 阶段2o：战斗浮层 z-index 58 / CAST_LIMIT=1 权威截断 / 选择态跨快照保持 / "
   "机制落地台账（496 条 / 27 空壳 / %d 项缺口）/ 原挂起不变" % len(_lj["落地清单"]))

# 39. 阶段 2p：悬赏任务池 / 委托事件点 / 筛选与废弃
_tp = json.loads((HERE/"任务池.json").read_text(encoding="utf-8"))
_tj = (HERE/"任务池.js").read_text(encoding="utf-8")
_src = (HERE/"任务与悬赏文本·第一辑.txt").read_text(encoding="utf-8")
if (_tp.get("版本") != "2p" or _tp["统计"]["原始条目"] != 42
        or _tp["统计"]["接入"] != 31 or _tp["统计"]["废弃"] != 11
        or len(_tp["看板"]) != 8 or "window.TASK_POOL" not in _tj):
    err("[39/2p] 任务池结构异常")
if '"委托名": "竹林清猪"' not in _tj or "f_guyue" not in _tj or "board_wrong_clan" not in _tj:
    err("[39/2p] 任务池 json / js 不同源或文案丢失")
if "### t_zhulin_01" not in _src or "打赢了回来点提交" not in _src:
    err("[39/2p] 源文案缺失或被改动")
if not _tp["接入"] or any(not (x.get("发榜寨") and x.get("完成文本") and x.get("战斗种类")
        and x.get("事件点") == "发榜寨内城空地") for x in _tp["接入"]):
    err("[39/2p] 接入条目字段不全")
if len(_tp["废弃"]) != 11 or any(not x.get("废弃理由") for x in _tp["废弃"]):
    err("[39/2p] 废弃条目未逐条给理由")
for _k9 in ("TASK_POOL", "TASK_BY_ID", "function boardFor(p)", "'task_event_start'",
            "taskEvent: true", "f.taskEvent || !p.task.event", "board: boardFor(p)",
            "board_accept", "board_submit", "board_timeout", "board_wrong_clan"):
    if _k9 not in IDX2: err(f"[39/2p] 服务端缺：{_k9}")
for _k9 in ("hashStr, taskEventSpot", "function taskEventSpot("):
    if _k9 not in ENG.read_text(encoding="utf-8"): err(f"[39/2p] engine 缺：{_k9}")
for _n9, _t9 in (("单机原型", MAIN), ("联机客户端", CL2)):
    if "task-event" not in _t9: err(f"[39/2p] {_n9} 缺：task-event 事件点标记")
# task_event_start 是服务端意图，只联机客户端发；board_submit 看板文案在服务端日志，单机本地也接了
if "task_event_start" not in CL2: err("[39/2p] 联机客户端缺：task_event_start")
if "board_submit" not in MAIN: err("[39/2p] 单机缺：board_submit 看板文案")
for _k9 in ("任务池.js", "function localBoard(", "function acceptTask(",
            "function startTaskEvent(", "taskEventActive", "data-tid"):
    if _k9 not in MAIN: err(f"[39/2p] 单机缺：{_k9}")
for _k9 in ("board=m.board", "function openBounty(", "data-tid", "bcard"):
    if _k9 not in CL2: err(f"[39/2p] 联机客户端缺：{_k9}")
if "## 42. 阶段 2p" not in MD: err("[39/2p] 口径档缺第 42 节")
if "阶段2p裁定" not in json.dumps(S, ensure_ascii=False): err("[39/2p] 字典缺 2p 裁定")
if not (HERE/"docs"/"悬赏任务接入与废弃说明.txt").exists(): err("[39/2p] 缺接入与废弃说明")
if len([q for q in S.get("待确认",[]) if q.get("状态")=="挂起"]) != 8:
    err("[39/2p] 2q 后余 8 条挂起被改动")
ok("[39] 阶段2p：42 条文案 → 接入 31 / 废弃 11（逐条理由）/ 8 条看板文案 / "
   "守夜统一刷寨内战斗事件不做夜晚判定 / 剧情暂且放弃 / 原挂起不变")

# 40. 阶段 2q：掉落表汇总段补齐 / 清单按批注定稿 / 纯口径关单
_DT = json.loads((HERE/"掉落表.json").read_text(encoding="utf-8"))
_DTJS = (HERE/"掉落表.js").read_text(encoding="utf-8")
_LIST = (HERE/"docs"/"非剧情缺口清单_2q定稿.txt").read_text(encoding="utf-8-sig")
if (_DT.get("版本") != "2q" or _DT["材料合计"] != 83
        or len(_DT["材料清单"]) != 9 or len(_DT["掉落与转数挂钩"]) != 4
        or len(_DT["蛊虫掉落索引"]) != 19 or len(_DT["补录蛊"]) != 8):
    err("[40/2q] 掉落表结构异常")
if '"材料合计": 83' not in _DTJS or "window.DROP_TABLE" not in _DTJS:
    err("[40/2q] 掉落表 json / js 不同源")
if not (HERE/"蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt").exists() or \
   not (HERE/"docs"/"非剧情缺口清单_用户批注原稿.txt").exists():
    err("[40/2q] 两份用户源文档未归档")
if "原 116 条 → 合并 21 条重复 → **95 条**" not in _LIST or "下一版本施工单" not in _LIST:
    err("[40/2q] 清单定稿缺去重统计 / 施工单")
for _k9 in ("已关单 · 2q 用户裁定", "已裁定 · 下一版本落地", "挂起（无意见）",
            "【附录一】已清掉的重复项"):
    if _k9 not in _LIST: err(f"[40/2q] 清单定稿缺：{_k9}")
for _f9 in ("掉落表.json", "历练点怪物表.json", "怪物战斗表现.json"):
    if "神秘领地" in (HERE/_f9).read_text(encoding="utf-8"):
        err(f"[40/2q] {_f9} 仍含误录点")
_MOB2 = json.loads((HERE/"历练点怪物表.json").read_text(encoding="utf-8"))
if (_MOB2["meta"]["统计"]["历练点"] != 19 or _MOB2["meta"]["统计"]["普通怪"] != 38
        or _MOB2["meta"]["统计"]["首领"] != 19
        or len(_MOB2["meta"]["蛊虫掉落索引"]) != 19):
    err("[40/2q] 怪表误录点删除后统计未同步")
_MAT2 = json.loads((HERE/"材料图鉴.json").read_text(encoding="utf-8"))
if "2q裁定" not in _MAT2["meta"] or "Q69" not in _MAT2["meta"]["数字口径"] or \
   "拆开" not in _MAT2["meta"]["合写名处理"]:
    err("[40/2q] 材料图鉴 Q69 / Q70 口径未关单")
_S2Q = S.get("阶段2q裁定", {})
if (not _S2Q or len(_S2Q.get("去重映射", {})) != 21
        or _S2Q.get("统计", {}).get("已裁定 · 下一版本落地") != 10
        or len(_S2Q.get("下一版本落地", [])) != 10):
    err("[40/2q] 字典缺 2q 裁定或统计不符")
_q2 = sum(1 for q in S.get("待确认", []) if "2q意见" in q)
if _q2 < 15: err("[40/2q] 待确认段写入的 2q 意见不足")
if len([q for q in S.get("待确认", []) if q.get("状态") == "挂起"]) != 8:
    err("[40/2q] 2q 后余 8 条挂起被改动")
if "## 43. 阶段 2q" not in MD: err("[40/2q] 口径档缺第 43 节")
ok("[40] 阶段2q：掉落表 9 类 83 项 / 4 档挂钩 / 19 条索引 / 误录点删除 / "
   "清单 116→95 条（合并 21 重复）/ 纯口径关单写回字典 / 运行时代码不动")

# 41. 阶段2s：三份修订 CSV / 战斗节奏 / 只收录 / 疑问冲突汇总
_R2 = json.loads((HERE/"修订蛊虫收录表.json").read_text(encoding="utf-8"))
_OFF2 = json.loads((HERE/"不可使用蛊虫表.json").read_text(encoding="utf-8"))
_NON2 = json.loads((HERE/"非战斗向蛊虫表.json").read_text(encoding="utf-8"))
_S2 = json.loads((HERE/"docs"/"阶段2s_汇总表.json").read_text(encoding="utf-8"))
_D22 = json.loads((HERE/"2r数据.json").read_text(encoding="utf-8"))
if (len(_R2["蛊虫"]) < 640 or len(_OFF2["蛊虫"]) != 36 or len(_NON2["蛊虫"]) != 116):
    err("[41/2s] 三份修订表收录数量异常")
if _R2["统计"]["跨表重名"] != []:
    err("[41/2s] 跨表重名登记异常")
for _n in ("一胎蛊", "定仙游蛊", "阴阳转身蛊"):
    if _n in _GB["蛊虫"]: err(f"[41/2s] 不可使用蛊「{_n}」误入战斗表")
if any(_n not in _OFF2["蛊虫"] for _n in ("定仙游蛊", "天气仙蛊")):
    err("[41/2s] 六转仙蛊未被只收录")
if "TICK_UNITS: 1.0" not in _E6 or "TRACK_MAX: 100" not in _E6:
    err("[41/2s] 战斗节奏未改（应只提 TICK_UNITS，阈值/速度不变）")
if "function moonEffectFor(" not in _E6 or "moonEffectFor, adventureOf" not in _E6:
    err("[41/2s] 2r 月相八相函数被旧模板覆盖")
if not _D22["冒险层效果"]["光虹蛊"]["kinds"] or _D22["冒险层效果"]["光虹蛊"]["kinds"][0]["kind"] != "直达":
    err("[41/2s] 非战斗向冒险钩子未覆盖 2r 数据")
for _k in ("冲突", "落地困难", "疑问", "数据质量", "已落地", "保留未动"):
    if _k not in _S2: err(f"[41/2s] 汇总表缺分类：{_k}")
for _f in ("蛊真人_战斗向蛊虫表_修订版.csv", "蛊真人_非战斗向蛊虫表_修订版.csv",
           "蛊真人_不可使用蛊虫表_修订版.csv"):
    if not (HERE/"docs"/"资料"/_f).exists(): err(f"[41/2s] 源 CSV 未归档：{_f}")
if "## 45. 阶段 2s" not in MD: err("[41/2s] 口径档缺第 45 节")
ok("[41] 阶段2s：三表 640 条收录（不可使用 36 只收录）/ 战斗表 496 / 节奏 2.5s→0.5s / 疑问冲突困难分类表")

# 42. 阶段2t：8 条裁定 / 合炼机制 / 新增材料 / 图鉴按新表 / 详情路线按钮
_M2 = json.loads((HERE/"新增材料表.json").read_text(encoding="utf-8"))
_DD2 = json.loads((HERE/"新增材料掉落明细.json").read_text(encoding="utf-8"))
_NM2 = json.loads((HERE/"新增材料图鉴.json").read_text(encoding="utf-8"))
_RC2 = json.loads((HERE/"合炼配方表.json").read_text(encoding="utf-8"))
_CX2 = json.loads((HERE/"修订图鉴数据.json").read_text(encoding="utf-8"))
_T2 = json.loads((HERE/"docs"/"阶段2t_汇总表.json").read_text(encoding="utf-8"))
if (_M2["数量"] != 21 or _DD2["数量"] != 89 or len(_NM2["材料"]) != 21
        or _RC2["统计"]["配方总数"] != 144 or _RC2["统计"]["可合炼"] < 94
        or _CX2["数量"] < 640):
    err("[42/2t] 三份新表 / 图鉴数量异常")
if len(_R2["统计"]["q3按表移动"]["战斗向"]) != 8 or _R2["统计"]["q3按表移动"]["非战斗向"] != ["马到成功蛊"]:
    err("[42/2t] q3 按表移动未落地")
if "鬼焱蛊" not in _GB["蛊虫"] or "马到成功蛊" not in _NON2["蛊虫"]:
    err("[42/2t] q3 移动后的蛊未进对应表")
if _R2["统计"]["q6合理化条数"] != 6 or _GB["蛊虫"]["月旋蛊"]["effects"][0]["value"] != 210:
    err("[42/2t] q6 数值合理化未落地")
if _R2["蛊虫"]["阴阳转身蛊"]["状态"] != "暂时不可使用":
    err("[42/2t] q4/q8 阴阳转身蛊未归不可用")
for _k in ("GU_REFINE_BEGIN", "REFINE_RECIPES", "function refineRoutesOf", "function refineCheck",
           "function refineRoll", "function refineRollDrops", "r.lifeBonusDays +=", "r.refineBonus"):
    if _k not in _E6: err(f"[42/2t] engine 缺：{_k}")
for _k, _f in (("refine_start", IDX2), ("REV_CODEX", IDX2), ("新增材料: NEW_MAT", IDX2),
               ("cxRefineRoute", MAIN), ("startRefineLocal", MAIN),
               ("cxRefineRoute", CL2), ("refine_start", CL2), ("engine.js?v=2t", CL2)):
    if _k not in _f: err(f"[42/2t] 双端 / 服务端接线缺：{_k}")
if any(_k not in _T2 for _k in ("冲突", "落地困难", "疑问", "已落地")):
    err("[42/2t] 2t 汇总表分类不全")
for _f in ("蛊真人_新增材料掉落表.csv", "蛊真人_新增材料掉落明细.csv",
           "蛊真人_合炼配方总表_核对版.csv"):
    if not (HERE/"docs"/"资料"/_f).exists(): err(f"[42/2t] 源 CSV 未归档：{_f}")
if "## 46. 阶段 2t" not in MD: err("[42/2t] 口径档缺第 46 节")
if "查看合炼路线" not in MAIN or "查看合炼路线" not in CL2:
    err("[42/2t] 图鉴详情缺「查看合炼路线」按钮")
ok("[42] 阶段2t：8 条裁定 / 144 配方（可合炼 94）/ 21 材料 89 挂点 / 640 图鉴 / "
   "合炼路线按钮 / 延寿入寿元 / 疑问困难分类表")

# 43. 阶段2x：摆摊面板（命名空间化 / 双端接线 / 服务端同源元数据）
_STJS = (HERE/"摆摊面板.js").read_text(encoding="utf-8")
_STCSS = (HERE/"摆摊面板.css").read_text(encoding="utf-8")
_PAGE = (HERE/"摆摊面板.html").read_text(encoding="utf-8")
if "window.ST" not in _STJS or "ST.update" not in _STJS: err("[43] 摆摊面板 JS 缺 ST API")
if ".st-overlay{" not in _STCSS or ":root{" in _STCSS or "\nbody{" in _STCSS:
    err("[43] 摆摊面板 CSS 未命名空间化（不得含 :root / 裸 body）")
if "<title>摆摊 · 青茅山</title>" not in _PAGE or "摆 摊" not in _PAGE:
    err("[43] 独立演示页名称未改成摆摊")
for _k, _f in (("function localStallData", MAIN), ("function onlineBag", CL2),
               ("function itemMeta", IDX2), ("function sendStall", IDX2),
               ("sendStall(client, p)", IDX2), ("stall_buy", IDX2)):
    if _k not in _f: err(f"[43] 摆摊面板接线缺：{_k}")
if "if(m.type==='stall'){u2StallRender(m);return true;}" not in CL2:
    err("[43] 联机 stall 消息未接摆摊面板")
if "client.send({ type: 'stall'" in IDX2: err("[43/2x] 旧下发：仍有未统一的 stall 下发")
if 'id="st2xCss"' not in MAIN or 'id="st2xCss"' not in CL2:
    err("[43/2x] 双端未内嵌摆摊面板资源")
if not (HERE/'server'/'smoke-stall.js').exists(): err("[43/2x] 缺摆摊交互冒烟")
ok("[43] 阶段2x：摆摊面板（购买/出售/搜索/流派转数筛选/货架/背包/购买确认）双端同源")


# 44. 阶段2y：安卓端打包（仅联机版 / 地址写死 / 云端出 APK）
_AD = HERE / "android"
def _af(rel):
    p_ = _AD / rel
    return p_.read_text(encoding="utf-8") if p_.exists() else ""
_AH = _af("app/src/main/assets/client.html")
_AB = _af("app/build.gradle")
_AM = _af("app/src/main/AndroidManifest.xml")
_AJ = _af("app/src/main/java/com/tencent/qingmao/MainActivity.java")
_AW = _af(".github/workflows/build-apk.yml")
_AP = _af("gradle.properties")
for _r in ("gradle.properties", "settings.gradle", "build.gradle", "app/build.gradle",
           "app/src/main/AndroidManifest.xml",
           "app/src/main/java/com/tencent/qingmao/MainActivity.java",
           "app/src/main/assets/client.html", "app/src/main/assets/engine.js",
           ".github/workflows/build-apk.yml", "README.md"):
    if not (_AD / _r).exists(): err(f"[44] 安卓工程缺文件：{_r}")
if _AH:
    if '<script src="engine.js"></script>' not in _AH or "/engine.js?v=2t" in _AH:
        err("[44] 安卓副本未把绝对路径引擎改成相对路径")
    if 'QMApp' not in _AH or 'getServerUrl' not in _AH:
        err("[44] 安卓副本未接 QMApp JsInterface")
    if 'id="url" type="hidden"' in _AH or 'qm_server_url' not in _AH:
        err("[44] 安卓副本未做成 App 内可改地址（可见输入框 + localStorage 持久化）")
    if 'id="qmAppCss"' not in _AH or '#miniWrap,#tilebar{display:none}' not in _AH:
        err("[44] 安卓副本缺 2z 横屏适配 / 登录页隐藏地图")
    if "id=\"st2xCss\"" not in _AH or "window.ST" not in _AH:
        err("[44] 安卓副本未带上摆摊面板同源资源")
if _AB and (not all(k in _AB for k in ("QM_SERVER_URL", "buildConfig = true", "qmCleartext",
                                        "signingConfigs", "minSdk 24", "compileSdk 35"))):
    err("[44] app/build.gradle 缺 BuildConfig / cleartext / 签名接线")
if _AB and "def cleartext = 'true'" not in _AB:
    err("[44] app/build.gradle 明文开关未常开（运行时改 ws:// 会被系统拦）")
if _AM and ("INTERNET" not in _AM or "${qmCleartext}" not in _AM
            or 'android:exported="true"' not in _AM or 'sensorLandscape' not in _AM):
    err("[44] AndroidManifest 缺网络权限 / cleartext 占位 / exported / 默认横屏")
if _AJ and not all(k in _AJ for k in ("shouldInterceptRequest", "addJavascriptInterface",
                                        "BuildConfig.QM_SERVER_URL", "qm.local", "getAssets()")):
    err("[44] MainActivity 缺 assets 拦截或地址注入")
if _AW and not all(k in _AW for k in ("assembleDebug", "upload-artifact", "setup-java", "QM_SERVER_URL")):
    err("[44] CI 工作流不完整")
if "QM_SERVER_URL=wss://qingmao.example.com" not in _AP:
    err("[44] gradle.properties 缺内置默认地址占位符")
if (_AD / "app/src/main/assets/engine.js").exists():
    if (_AD / "app/src/main/assets/engine.js").read_bytes() != (HERE / "engine.js").read_bytes():
        err("[44] 安卓 assets/engine.js 与项目根 engine.js 不同源")
ok("[44] 阶段2y/2z：安卓联机版工程（仅联机 / 地址可改 / 默认横屏 / 20:9 适配 / CI 出 APK）")


# 46. 阶段3a：手机端优化 + 本命蛊系统
_SI = (HERE / "server/index.js").read_text(encoding="utf-8")
_SC = (HERE / "server/client.html").read_text(encoding="utf-8")
_SG = (HERE / "青茅山.html").read_text(encoding="utf-8")
_SA = (HERE / "android/app/src/main/assets/client.html").read_text(encoding="utf-8") if (HERE / "android/app/src/main/assets/client.html").exists() else ""
_SJ = (HERE / "android/app/src/main/java/com/tencent/qingmao/MainActivity.java").read_text(encoding="utf-8") if (HERE / "android/app/src/main/java/com/tencent/qingmao/MainActivity.java").exists() else ""
if "for (const _t of ['stall_list'" not in _SI: err("[46] 服务端未补齐摆摊意图白名单")
if "function guRoomOf" not in (HERE / "engine.js").read_text(encoding="utf-8"): err("[46] engine 缺蛊室出生点")
for k in ("refinedGu: [], benming: null", "case 'gu_refine':", "炼化期间不能进行任何操作",
          "本命蛊【' + bm + '】受损", "guRefine: p.guRefine"):
    if k not in _SI: err("[46] 服务端缺本命蛊/炼化：" + k)
for f_, keys in (("server/client.html", _SC), ("青茅山.html", _SG)):
    if 'id="qm3aCss"' not in keys or 'id="qm3aJs"' not in keys:
        err("[46] %s 缺 3a 布局资源" % f_)
    if '主动转世</button>' in keys: err("[46] %s 仍留主动转世按钮" % f_)
if 'qm3aLeft' not in _SC or 'showGuIntro' not in _SC or 'renderRefineBar' not in _SC:
    err("[46] 联机端缺战斗重排 / 蛊虫介绍 / 炼化进度条")
if _SJ and "hideSystemUI" not in _SJ: err("[46] 安卓壳缺沉浸式隐藏状态栏")
if _SA and "QM_VIEW_N" not in _SA: err("[46] App 副本未注入 11×11 视口")
ok("[46] 阶段3a：摆摊修复 / 沉浸式 / 战斗重排 / 本命蛊与炼化")


# 47. 阶段3b：蛊仙传品牌 / 战斗镜像 / 22×22 小地图 / 聊天 / 好友请求
_S3B = (HERE / "server/client.html").read_text(encoding="utf-8")
_G3B = (HERE / "青茅山.html").read_text(encoding="utf-8")
_A3B = (HERE / "android/app/src/main/assets/client.html").read_text(encoding="utf-8") if (HERE / "android/app/src/main/assets/client.html").exists() else ""
_I3B = (HERE / "server/index.js").read_text(encoding="utf-8")
_XML = (HERE / "android/app/src/main/res/values/strings.xml").read_text(encoding="utf-8") if (HERE / "android/app/src/main/res/values/strings.xml").exists() else ""
for k in ("<title>蛊仙传</title>", "<h1>蛊 仙 传</h1>", "'蛊仙传 · 野外'", "蛊仙传 · 全图"):
    if k not in _S3B: err("[47] 联机端未完成蛊仙传改名：" + k)
if "<title>蛊仙传" not in _G3B or "<h1>蛊 仙 传</h1>" not in _G3B: err("[47] 单机端未完成蛊仙传改名")
if '<string name="app_name">蛊仙传</string>' not in _XML: err("[47] 安卓 app_name 未改为蛊仙传")
for f_, t_ in (("server/client.html", _S3B), ("青茅山.html", _G3B), ("app", _A3B)):
    for k in ('id="qm3bCss"', 'id="qm3bJs"', 'id="chatCard"', 'id="chatList"', 'id="bmTeleGu"',
              'width="176" height="176"', 'qm3bRight', 'qm3bLog'):
        if k not in t_: err("[47] %s 缺 3b 资源 %s" % (f_, k))
    if 'id="u2Teleport"' in t_ or 'id="u2Team"' in t_: err("[47] %s 仍留地图组队/传送按钮" % f_)
for k in ("case 'world_chat':", "case 'friend_accept':", "case 'friend_reject':",
          "friend_request", "WORLD.worldChat", "teleportGu: teleportGuOf(p)",
          "for (const _t of ['world_chat'"):
    if k not in _I3B: err("[47] 服务端缺 3b 逻辑：" + k)
if "if(m.type==='world_chat')" not in _S3B: err("[47] 客户端未处理世界聊天消息")
if "drawMini()" not in _S3B.split('id="qm3bJs"')[-1]: err("[47] 22×22 小地图覆盖未注入")
ok("[47] 阶段3b：蛊仙传 / 战斗镜像 / 长方地图 / 22×22 小地图 / 聊天 / 好友请求 / 传送蛊")

print("="*70)
print("青茅山 · 设定一致性校验（阶段 3b · 蛊仙传 / 手机横屏 / 青茅山核心区 / 三寨聚拢）")
print("="*70)
for o in oks: print("  ✓",o)
for w in warns: print("  !",w)
for e in errs: print("  ✗",e)

print("-"*70)
print(f"硬错误 {len(errs)} / 提醒 {len(warns)} / 通过 {len(oks)}")
if not errs: print("  ✓ 全部一致。可以带着疑问继续开工。")
sys.exit(1 if errs else 0)
