# -*- coding: utf-8 -*-
"""07 自主科研 · 汇报用短版：按 docs/01_设计_自主科研.md 的章节组织，只放结论与表格。"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.oxml.ns import qn

FONT = "Microsoft YaHei"
INK = RGBColor(0x1F, 0x29, 0x33)
SUB = RGBColor(0x5F, 0x6B, 0x7A)
ACC = RGBColor(0x2F, 0x5E, 0x8C)
LINE = RGBColor(0xD9, 0xDE, 0xE5)
HEAD_BG = RGBColor(0x2B, 0x3A, 0x48)
ZEBRA = RGBColor(0xF6, 0xF7, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BOX = RGBColor(0xF3, 0xF6, 0xFA)

W, H = 13.333, 7.5
prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]


def set_font(run, size, bold=False, color=INK, italic=False):
    f = run.font
    f.size, f.bold, f.italic = Pt(size), bold, italic
    f.name = FONT
    f.color.rgb = color
    rPr = f._rPr
    latin = rPr.find(qn("a:latin"))
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        latin.addnext(ea)
    ea.set("typeface", FONT)
    cs = rPr.find(qn("a:cs"))
    if cs is None:
        cs = rPr.makeelement(qn("a:cs"), {})
        ea.addnext(cs)
    cs.set("typeface", FONT)


def tx(sl, l, t, w, h, text, size=12, bold=False, color=INK, align=PP_ALIGN.LEFT,
       spacing=1.3, gap=0, italic=False):
    tb = sl.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, ln in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(gap)
        r = p.add_run()
        r.text = ln
        set_font(r, size, bold, color, italic)
    return tb


def rule(sl, y, x1=0.62, x2=12.71, color=LINE, w=1.0):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y), Inches(x2), Inches(y))
    c.line.color.rgb = color
    c.line.width = Pt(w)


def head(sl, title, no):
    tx(sl, 0.62, 0.42, 11.9, 0.55, title, 21, True, INK)
    rule(sl, 1.06)
    tx(sl, 12.2, 7.08, 0.51, 0.25, str(no), 9, False, SUB, align=PP_ALIGN.RIGHT)


def rect(sl, l, t, w, h, fill=BOX, edge=LINE, dash=None):
    s = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if edge is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = edge
        s.line.width = Pt(0.75)
        if dash:
            s.line.dash_style = dash
    s.text_frame.word_wrap = True
    return s


def box_text(s, text, size=10.5, bold=False, color=INK):
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, ln in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.line_spacing = 1.12
        r = p.add_run()
        r.text = ln
        set_font(r, size, bold, color)


def arrow(sl, x, y, w, h, down=False):
    s = sl.shapes.add_shape(MSO_SHAPE.DOWN_ARROW if down else MSO_SHAPE.RIGHT_ARROW,
                            Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    s.fill.solid()
    s.fill.fore_color.rgb = ACC
    s.line.fill.background()


def dashed(sl, x1, y1, x2, y2):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = SUB
    c.line.width = Pt(0.9)
    c.line.dash_style = MSO_LINE_DASH_STYLE.DASH


def table(sl, l, t, w, data, col_w, size=11, head_size=11, row_h=0.45, head_h=0.38,
          align=None, zebra=True):
    rows, cols = len(data), len(data[0])
    total = head_h + row_h * (rows - 1)
    gt = sl.shapes.add_table(rows, cols, Inches(l), Inches(t), Inches(w), Inches(total))
    tbl = gt.table
    tbl.first_row = True
    tbl.horz_banding = False
    for i, cw in enumerate(col_w):
        tbl.columns[i].width = Inches(cw)
    for r in range(rows):
        tbl.rows[r].height = Inches(head_h if r == 0 else row_h)
        for c in range(cols):
            cell = tbl.cell(r, c)
            cell.margin_left = Inches(0.09)
            cell.margin_right = Inches(0.07)
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = HEAD_BG if r == 0 else (ZEBRA if (zebra and r % 2 == 0) else WHITE)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if (align and align[c]) else PP_ALIGN.LEFT
            p.line_spacing = 1.08
            run = p.add_run()
            run.text = data[r][c]
            set_font(run, head_size if r == 0 else size, r == 0, WHITE if r == 0 else INK)
    return gt


# ---------------------------------------------------------------- 1 封面
s = prs.slides.add_slide(BLANK)
tx(s, 0.62, 2.28, 11.9, 0.7, "07 自主科研", 36, True, INK)
tx(s, 0.62, 2.98, 11.9, 0.45, "调研与设计", 18, False, SUB)
rule(s, 3.62)
tx(s, 0.62, 3.78, 11.9, 0.4, "pre-research/docs/07_自主科研.md　｜　2026-11-17　｜　pre-research@9f2279ce",
   11, False, SUB)

# ---------------------------------------------------------------- 2 §1 范围与约束
s = prs.slides.add_slide(BLANK)
head(s, "1.　范围与约束", 2)
table(s, 0.62, 1.2, 12.09, [
    ["项", "光球通道", "色球通道"],
    ["口径 / 焦距", "150 mm / 1200 mm（f/8）", "100 mm / 约 800 mm"],
    ["采样", "全日面 0.65″/px；加 2× 后 0.32″/px", "全日面 0.97″/px；加 2× 后 0.48″/px"],
    ["衍射极限", "0.92″", "1.65″"],
    ["滤光", "赫歇尔 + ND3 + 连续谱", "0.7 Å 带宽（双叠 0.5 Å）"],
    ["cadence", "全日面 30 s；活动区 5–10 s；事件窗 2 s", "同左"],
    ["视场", "全日面与 2× Barlow 为两套配置，不能同时成立", "—"],
], [2.0, 5.05, 5.04], size=11, head_size=11, row_h=0.5, head_h=0.36)
tx(s, 0.62, 4.72, 6.0, 0.3, "1.2　工程目标", 11, True, INK)
tx(s, 0.62, 5.04, 6.0, 1.7,
   "端到端实现：观测事件 → 工单 → 执行 → 回传 → 判定 全链，可在同类校园节点复现\n"
   "长时间稳定运行：状态一致性、命令幂等、故障恢复、资源互斥、可回放日志\n"
   "离线测试台：模拟设备 + 数据回放 + 故障注入，不依赖真机\n"
   "智能体侧约束：多智能体协同、事件驱动、长时程任务、物理安全",
   9.5, False, SUB, spacing=1.6)
tx(s, 6.95, 4.72, 5.76, 0.3, "1.3　调研问题", 11, True, INK)
tx(s, 6.95, 5.04, 5.76, 1.7,
   "1　在这套参数下，哪些天文假设是可判定的\n"
   "2　科研 agent 系统应采取什么形态\n"
   "3　现有数据能否支撑一次可验证的离线实验\n"
   "方法：文献调研、论文原文核对、可判定性换算、数据源探测",
   9.5, False, SUB, spacing=1.6)

# ---------------------------------------------------------------- 3 §2 文献概况
s = prs.slides.add_slide(BLANK)
head(s, "2.　文献概况", 3)
table(s, 0.62, 1.2, 7.35, [
    ["类别", "代表工作", "自动化的环节", "判据来源"],
    ["工具编排", "Coscientist、ChemCrow", "文献、实验设计、执行（真仪器）、分析", "仪器、人工"],
    ["假设生成", "AI co-scientist、AstroAgents、Mephisto", "文献、假设、排序（Mephisto 含模型拟合）", "模型评审"],
    ["端到端论文系统", "The AI Scientist v1 / v2", "全链路", "模型评审"],
], [1.35, 2.35, 2.35, 1.3], size=9, head_size=9, row_h=0.85, head_h=0.34)
tx(s, 8.2, 1.16, 4.51, 0.3, "2.2　验证环节的现状", 11, True, INK)
tx(s, 8.2, 1.5, 4.51, 3.4,
   "文献 [8] 审计 24 个可运行系统：83%（20/24）公开代码，38%（9/24）公开种子或执行轨迹，"
   "38%（9/24）报告新颖性验证方法。\n\n"
   "9 个闭环系统中 7 个为机械重跑、1 个为作者自述；LLM 时代没有在环内具备外部验证 oracle 的案例。\n\n"
   "已有工作覆盖生成与执行两端，缺口是“假设 → 观测 → 判定”的闭环。",
   9.5, False, SUB, spacing=1.35)
tx(s, 0.62, 4.32, 12.09, 1.0,
   "2.3　假设生成：Mephisto 把假设写成“前向模型 + 参数域”，使假设具备可计算、可判定的形式；自由文本假设不进入候选池。\n"
   "2.4　观测与实验设计：贝叶斯实验设计以期望信息增益为效用函数选择设计；持续多重检验允许连续观测并控制错误率；配套统计要求见 7.1。",
   9, False, SUB, spacing=1.4)
tx(s, 0.62, 5.12, 12.09, 0.3, "2.6　天文域现状", 11, True, INK)
tx(s, 0.62, 5.44, 12.09, 1.3,
   "自主观测执行：StarWhisper、JW-ASTClaw、SIDEST 已进入真实设备运行或原型阶段；观测调度以规则与启发式为主；"
   "太阳事件检测（HEK、Solar Demon）缺面向 agent 的订阅-触发接口；验证裁决（ASTRA、Mephisto）只验证分析结论，未接入新观测。\n"
   "JW-ASTClaw 实现七个子系统、五十余条指令的抽象与安全校验，并具备四级降级与决策审计；SIDEST 给出科学意图驱动的三层闭环概念。"
   "两者均未讨论运行时的状态一致性与故障恢复。",
   9.5, False, SUB, spacing=1.4)

# ---------------------------------------------------------------- 4 §3 可判定边界
s = prs.slides.add_slide(BLANK)
head(s, "3.　设备可判定边界", 4)
tx(s, 0.62, 1.22, 4.7, 0.8,
   "Hα 静止波长 6562.8 Å，1 km/s 对应 0.0219 Å；0.7 Å 通带全宽约合 32 km/s，该数字是通带宽度。",
   10.5, False, SUB, spacing=1.3)
tx(s, 0.62, 1.95, 4.7, 0.45, "F_band = ∫ T(λ) · I(λ) dλ", 19, True, INK)
tx(s, 0.62, 2.45, 4.7, 1.8,
   "其中同时包含线心强度、线宽（热与非热展宽）和通带中心相对线心的偏移。由于通带窄于色球 Hα 线宽（约 1 Å），"
   "展宽与调谐偏移都会改变 F_band；对纯多普勒位移的响应是二阶的，只有当发射成分窄于通带时才变成一阶。",
   10, False, SUB, spacing=1.35)
table(s, 5.56, 1.22, 7.15, [
    ["观测量", "可判定", "说明"],
    ["F_band 的时间序列、事件起止时刻", "是", "依赖线形与调谐状态，需绝对波长定标"],
    ["面积、形状、平面位移", "是", "2–3″ 以上结构（含视宁度与采样）"],
    ["白光与 Hα 的相对时序", "是", "需双通道时间同步"],
    ["视向速度、多普勒、线翼不对称、谱线宽度", "否", "需要可调谐扫描或光谱仪"],
    ["磁场（纵向、矢量）", "否", "无偏振测量"],
], [3.2, 0.75, 3.2], size=10, head_size=10, row_h=0.6, head_h=0.34, align=[False, True, False])
tx(s, 0.62, 4.5, 7.15, 0.3, "三项配套要求", 11, True, INK)
tx(s, 0.62, 4.82, 12.09, 1.4,
   "1　绝对波长定标：滤光器锁线心，或做 0 / ±0.5 Å 交替调谐反演调谐偏移；锁定值与漂移写入每帧头。\n"
   "2　双通道时间同步：两通道共同时基，逐帧记录曝光中点，同步精度由待测时延反推。\n"
   "3　动态范围：事件窗采用包围曝光或分档曝光，记录饱和标志，耀斑峰值不用最大像素值。",
   10, False, INK, spacing=1.5)
tx(s, 0.62, 6.35, 12.09, 0.5,
   "结论：入池算子限四类；速度场、谱线轮廓、磁场类假设在入口拒绝，并记入拒绝日志。",
   10, False, SUB, spacing=1.3)

# ---------------------------------------------------------------- 5 §4 科学假设规格
s = prs.slides.add_slide(BLANK)
head(s, "4.　科学假设规格", 5)
table(s, 0.62, 1.2, 6.35, [
    ["要素", "要求"],
    ["H0 / H1", "互斥且可判定"],
    ["前向模型", "给定对象与条件，预测观测量随时间变化"],
    ["可观测量", "必须落在第 3 节可判定范围内"],
    ["统计量", "明确的计算式，如双通道时延估计、命中率"],
    ["判定规则", "四档结论的阈值与置信区间"],
    ["观测预算", "时间窗、cadence、样本量、预计机时"],
    ["新颖性检查", "与事件表、已发表案例、组内结论比对"],
], [1.35, 5.0], size=9, head_size=9, row_h=0.52, head_h=0.32)
table(s, 7.3, 1.2, 5.41, [
    ["4.2 结论", "条件"],
    ["支持", "置信区间整体在 H1 方向，下界超过 δ"],
    ["不支持", "区间整体落在 (−δ, δ) 内"],
    ["不确定", "数据可用，但两边都没达到"],
    ["不可判定", "预注册的无效性条件触发"],
], [1.35, 4.06], size=9.5, head_size=9.5, row_h=0.6, head_h=0.32)
tx(s, 0.62, 5.5, 6.35, 1.2,
   "δ 为等价界，观测前按物理下限或可忽略效应确定；显著但方向相反的结果记为反号事件，需新的预注册。不确定与不可判定分别计数。",
   9, False, SUB, spacing=1.4)
tx(s, 7.3, 4.5, 5.41, 1.9,
   "4.3　新颖性检查：事件表与已发表案例、组内结论；已研究则须说明差异（更高 cadence、双通道同时性、更长基线）。\n"
   "4.4　候选假设：H-A（Hα 与白光时序关系，S1 校准题）、H-B（时延随调谐/温漂/饱和的系统变化）、H-C（检出率与占空比的无偏估计）。",
   9, False, SUB, spacing=1.45)

# ---------------------------------------------------------------- 6 §5 数据 Gate
s = prs.slides.add_slide(BLANK)
head(s, "5.　数据可得性与数据 Gate", 6)
tx(s, 0.62, 1.2, 12.09, 0.5,
   "5.1　数据源：GONG Hα（1995 年至今，导出方式待确认）；国家空间科学数据中心 Hα（开放状态待确认）；"
   "Kanzelhöhe、云南天文台、ChroTel（当前网络不可达，需换网络复测）；SDO/AIA、GOES/XRS、SILSO（可获得）。",
   9, False, SUB, spacing=1.3)
table(s, 0.62, 1.82, 12.09, [
    ["#", "5.2 条件", "说明"],
    ["1", "可批量下载", "有接口或稳定路径，不依赖人工逐日获取"],
    ["2", "时间跨度满足样本量", "由事件率 × 有效占空比 × 检出完备度 × 双通道同时率，按目标功效反推所需月数"],
    ["3", "cadence 满足判据", "由待测时延的不确定度与目标样本量联立反推，而非固定阈值"],
    ["4", "事件级连续序列", "非仅每日单帧；需覆盖事件上升与衰减相"],
    ["5", "许可允许研究使用", "明确引用与致谢要求"],
    ["6", "逐帧质量标记", "云、视宁度、对焦、滤光器温度至少有一项可用"],
    ["7", "位深与定标", "至少 12 bit 或已定标的浮点数据；8 bit 图像不用于光度分析"],
    ["8", "配准与时基", "有逐帧时间戳；双通道数据需可配准"],
    ["9", "事件真值口径", "事件定义与所用事件表版本写明"],
    ["10", "功效分析", "给出该假设的最小可测效应与所需样本量"],
], [0.45, 3.0, 8.64], size=9, head_size=9, row_h=0.36, head_h=0.3, align=[True, False, False])
tx(s, 0.62, 6.14, 12.09, 0.7,
   "条件 3 决定 S2 的判据档位：公开全日面 Hα 归档多为分钟级，时延判据相应改到分钟级，秒级判据需要真机数据。"
   "任一条件不满足时记录原因，S2 状态置为“数据受限”；S1 不受本 Gate 约束，可先行。",
   9, False, SUB, spacing=1.35)

# ---------------------------------------------------------------- 7 §6.1 系统组成
s = prs.slides.add_slide(BLANK)
head(s, "6.　系统设计　／　6.1　系统组成", 7)
b = rect(s, 0.62, 1.22, 2.5, 0.76); box_text(b, "环境事件\n天气与云 · 遥测 · 相机质量", 10)
arrow(s, 3.17, 1.5, 0.32, 0.18)
b = rect(s, 3.56, 1.22, 2.15, 0.76); box_text(b, "两级过滤\nGate 确定性 / Assessment", 10)
arrow(s, 5.76, 1.5, 0.32, 0.18)
b = rect(s, 6.15, 1.22, 2.2, 0.76); box_text(b, "编排层\n全局路由 · 授权 · 汇报", 10, True)
arrow(s, 8.4, 1.5, 0.32, 0.18)
b = rect(s, 8.79, 1.22, 2.6, 0.76); box_text(b, "多信道\n面板 · 日报 · 值班人 · 人工审批", 10)
arrow(s, 7.06, 2.02, 0.18, 0.42, down=True)
b = rect(s, 6.0, 2.48, 2.5, 0.72); box_text(b, "观测工单\n隔离执行 · 实时 · 可抢占", 10)
b = rect(s, 8.68, 2.48, 2.75, 0.72); box_text(b, "验证工单\n跨时间窗 · 预注册", 10)
dashed(s, 4.64, 1.98, 6.0, 2.46)
arrow(s, 7.22, 3.24, 0.18, 0.44, down=True)
tx(s, 7.46, 3.34, 1.4, 0.28, "MCP 工具面", 9.5, False, ACC)
b = rect(s, 5.9, 3.74, 2.7, 0.76); box_text(b, "设备运行时\n安全闸 · 命令队列 · 租约", 10, True)
b = rect(s, 9.12, 3.74, 2.33, 0.76); box_text(b, "证据与状态库\n授权 · 命令 · 状态版本 · 结果", 10)
dashed(s, 8.4, 3.22, 9.3, 3.72)
dashed(s, 10.0, 3.22, 10.2, 3.72)
dashed(s, 7.0, 4.5, 7.0, 4.86)
dashed(s, 10.1, 4.5, 10.1, 4.86)
b = rect(s, 5.6, 4.86, 5.9, 0.48, fill=None, edge=SUB, dash=MSO_LINE_DASH_STYLE.DASH)
box_text(b, "Watchdog：心跳监控 · 超时判定 · 重启 · 安全态切换", 9.5, False, SUB)
table(s, 0.62, 5.6, 12.09, [
    ["模块", "职责", "可替换性"],
    ["编排层", "事件订阅、准入判断、授权、工单与报告", "可替换"],
    ["设备运行时", "权威状态、互斥、准入校验、命令执行、日志", "自研，承载设备状态与安全语义"],
], [1.8, 8.2, 2.09], size=10, head_size=10, row_h=0.44, head_h=0.34)
tx(s, 0.62, 6.86, 12.09, 0.3,
   "设计约束：编排层只签发授权，工具归执行器；设备状态由运行时独占；自愈进程外置。", 9, False, SUB)

# ---------------------------------------------------------------- 8 §6.5 设备运行时
s = prs.slides.add_slide(BLANK)
head(s, "6.5　设备运行时", 8)
table(s, 0.62, 1.2, 6.35, [
    ["组件", "职责"],
    ["权威状态", "设备状态的唯一来源，每次变更产生新版本"],
    ["互斥锁与租约", "取得控制权并设定有效期；超时自动失效"],
    ["安全闸", "执行前的确定性校验：范围、状态、模式、曝光、限位"],
    ["命令队列", "异步执行，支持取消、超时与重试上限"],
    ["日志", "追加记录授权、命令、状态变更与结果，可回放"],
    ["Watchdog", "独立守护进程：心跳监控、超时判定、重启与安全态切换"],
], [1.4, 4.95], size=9.5, head_size=9.5, row_h=0.6, head_h=0.32)
tx(s, 7.25, 1.16, 5.46, 0.3, "6.5.1　执行权与令牌", 11, True, INK)
tx(s, 7.25, 1.5, 5.46, 4.4,
   "租约：取得设备控制权并设定有效期，到期失效；有效期不短于最长命令时长加两倍最大网络延迟。\n\n"
   "epoch：与状态解耦的单调计数器，每次授予递增并持久化，重启时预留区间防回退。状态版本只用于读一致性；"
   "命令未改动状态时版本不变，用作令牌会得到相同令牌，故互斥改用 epoch。\n\n"
   "执行点：设备链路与固件不识别版本或 epoch，租约有效物化为电气使能闭合，失效即断使能并使制动生效。",
   9.5, False, INK, spacing=1.35)
tx(s, 0.62, 5.6, 12.09, 0.5,
   "设备不能回滚；部分执行或超时后，以读回的实际状态为准，不重发命令。", 9.5, False, SUB)

# ---------------------------------------------------------------- 9 §6.6 接口与安全
s = prs.slides.add_slide(BLANK)
head(s, "6.6　接口与安全", 9)
tx(s, 0.62, 1.2, 12.09, 0.5,
   "工具面按子系统划分，统一以 MCP 暴露：赤道仪（指向、跟踪、停止、回零、翻转）、调焦、滤光、相机（曝光与增益、ROI、开始与停止采集）、"
   "雨棚或圆顶、电源、环境（温度、湿度、云量、风速、太阳高度）。",
   9, False, SUB, spacing=1.3)
tx(s, 0.62, 1.74, 12.09, 0.3,
   "MCP 只提供工具接口，不承担认证与授权；认证在运行时入站完成，授权来自签名的 Mandate 与带外审批令牌。",
   9, False, SUB)
table(s, 0.62, 2.22, 5.5, [
    ["6.6.1 层", "措施"],
    ["输出约束", "结构化 schema、工具白名单"],
    ["应用校验", "范围与状态校验、拒绝越权"],
    ["控制", "限位、看门狗、急停"],
    ["硬件", "继电器、机械限位、断电制动"],
    ["人工", "急停、远程断电"],
], [1.6, 3.9], size=9.5, head_size=9.5, row_h=0.62, head_h=0.32)
table(s, 6.4, 2.22, 6.31, [
    ["6.6.2 级别", "动作", "授权方式"],
    ["保护动作", "关棚、关快门、停止跟踪、断电制动", "运行时自主执行，优先级最高"],
    ["常规", "状态查询、遥测上报、范围内曝光与增益", "自动执行"],
    ["须人工批准", "切滤光片、改 ROI、开棚、长时连续跟踪、改计划", "带外签名令牌确认"],
    ["禁止模型发起", "断电、强制停赤道仪、覆写限位、关温控", "仅人工执行"],
], [1.45, 3.0, 1.86], size=8.5, head_size=8.5, row_h=0.86, head_h=0.32)
tx(s, 0.62, 6.18, 12.09, 0.6,
   "模型产生的指令须依次通过各层，任一层拒绝即终止；审批只约束模型的发起，运行时保护动作不经审批。",
   9, False, SUB, spacing=1.3)

# ---------------------------------------------------------------- 10 §7 / §8
s = prs.slides.add_slide(BLANK)
head(s, "7.　验证协议　／　8.　离线实验设计", 10)
table(s, 0.62, 1.2, 6.6, [
    ["7.1 组件", "内容"],
    ["假设登记表", "ID、版本、H0/H1、前向模型、判据、创建时间与哈希"],
    ["预注册", "观测前锁定判据、α、最小效应量与停止规则；修改生成新版本"],
    ["分析账本", "每次分析尝试（时间窗、ROI、统计量、p 或 e 值），含未通过结果"],
    ["序贯推断", "e-value 或置信序列，控制反复查看数据带来的错误率"],
    ["确认划分", "按活动区或自转周切分发现集与确认集，并按相位分层"],
], [1.4, 5.2], size=9.5, head_size=9.5, row_h=0.62, head_h=0.32)
table(s, 7.45, 1.2, 5.26, [
    ["8.1 阶段", "数据", "验证对象"],
    ["S1 系统验证", "SDO/AIA 序列", "编排层、运行时、验证协议、证据链"],
    ["S2 科学验证", "真实 Hα 归档", "科学算子、数据质量控制、假设判定"],
], [1.55, 1.6, 2.11], size=8.5, head_size=8.5, row_h=0.66, head_h=0.32)
tx(s, 7.45, 3.2, 5.26, 0.6,
   "S1 先于 S2 执行；AIA 只用于 S1 的流程验证，不作为 Hα 判定能力的依据。", 9, False, SUB, spacing=1.35)
table(s, 0.62, 4.66, 12.09, [
    ["8.5 指标", "内容"],
    ["工程", "工单成功率、无效指令率、状态过期率、恢复时间、证据链可复现性"],
    ["科学", "正确判定率、错误发现率、不可判定识别率、单位观测时间的信息收益、无效观测比例"],
], [1.35, 10.74], size=10, head_size=10, row_h=0.6, head_h=0.32)
tx(s, 0.62, 6.42, 12.09, 0.5,
   "7.2　期望信息增益只用于选择观测，序贯检验只用于裁决结论，两者不混用。",
   9, False, SUB, spacing=1.3)

# ---------------------------------------------------------------- 11 §9 / §10
s = prs.slides.add_slide(BLANK)
head(s, "9.　里程碑　／　10.　待补调研与未决事项", 11)
table(s, 0.62, 1.2, 7.25, [
    ["里程碑", "内容", "通过条件"],
    ["G0", "设计确认", "第 10 节四个问题有答复"],
    ["G1", "参数与数据 Gate", "设备参数定稿；第 5.2 节十项条件逐项核完"],
    ["G2", "假设定稿", "满足第 4.1 节全部要素并通过新颖性检查"],
    ["G3", "验证协议模块", "五项组件可独立运行，含分析账本与预注册"],
    ["G4", "S1 系统验证", "AIA 回放下全链路可运行，故障注入有结果"],
    ["G5", "S2 科学验证", "判定与实测 cadence 匹配；Gate 未过则记录阻塞"],
    ["G6", "运行时整合与真机", "与设备联调，人工授权分级生效"],
], [0.85, 2.1, 4.3], size=9, head_size=9, row_h=0.58, head_h=0.3, align=[True, False, False])
table(s, 8.1, 1.2, 4.61, [
    ["优先级", "问题", "需得到的结果"],
    ["P0", "研究哪个太阳物理问题", "一条具体、可证伪、过新颖性检查的假设"],
    ["P0", "用什么公开数据验证", "可下载数据与事件样本，十项 Gate 逐项确认"],
    ["P1", "什么算作科学判定成功", "统计量、阈值、错误率与判定分区"],
    ["P1", "自主观测相对固定策略有何改善", "可执行的对照实验与指标"],
], [0.7, 1.95, 1.96], size=8, head_size=8, row_h=0.9, head_h=0.28)
tx(s, 0.62, 6.2, 12.09, 0.6,
   "其他未决：实现语言 TypeScript（与现有 agent 框架同栈）；编排层选型未定，候选为现有 agent 框架。",
   9, False, SUB, spacing=1.3)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "07_自主科研_汇报_v2.pptx")
prs.save(OUT)

chk = Presentation(OUT)
print("slides:", len(chk.slides), "->", OUT)
bad = 0
for i, sl in enumerate(chk.slides, 1):
    for sh in sl.shapes:
        if sh.left is None:
            continue
        if sh.left + sh.width > prs.slide_width + 9144 or sh.top + sh.height > prs.slide_height + 9144:
            bad += 1
            print("  bounds p%d" % i)
print("bounds violations:", bad)
