#!/usr/bin/env python3
"""
Fix §4.7 Cross-Sensor Generalization section in journal_paper.docx.
The previous insertion reversed the paragraph order and used wrong styles.
This script removes the damaged paragraphs and re-inserts them correctly.
"""

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import re

DOC = r'C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\论文\期刊论文\期刊论文.docx'
doc = Document(DOC)

# First, find and remove the 5 damaged paragraphs
# They contain cross-sensor content in reverse order before §5
paras_to_remove = []
for i, p in enumerate(doc.paragraphs):
    text = p.text.strip()
    # Identify the rogue paragraphs: they discuss ADIS16448 or cross-sensor generalization
    if text == "4.7 实验六：跨传感器泛化验证" and p.style.name == 'Normal':
        paras_to_remove.append(i)
    elif 'ADIS16448' in text and 'ARW' in text and ('40' in text or '175' in text):
        paras_to_remove.append(i)
    elif 'Allan→R/Q→KF方法论的传感器无关性' in text:
        paras_to_remove.append(i)
    elif '改进幅度差异(52' in text or '改进幅度差异(52.3' in text:
        paras_to_remove.append(i)
    elif '跨传感器泛化验证的完整实验管线' in text and '开源在论文补充材料' in text:
        paras_to_remove.append(i)

print(f"Found {len(paras_to_remove)} damaged paragraphs to remove: {paras_to_remove}")

# Remove them (in reverse order to preserve indices)
for idx in reversed(paras_to_remove):
    p = doc.paragraphs[idx]
    p._element.getparent().remove(p._element)
    print(f"  Removed [{idx}]: {p.text[:80]}...")

# Now find the last paragraph of §4.6.2
# After removal, find the paragraph right before §5
for i, p in enumerate(doc.paragraphs):
    if re.search(r'^5\s+讨论', p.text) or re.search(r'^5\s', p.text):
        idx_before_5 = i - 1
        while idx_before_5 > 0 and not doc.paragraphs[idx_before_5].text.strip():
            idx_before_5 -= 1
        print(f"\nInserting after [{idx_before_5}]: {doc.paragraphs[idx_before_5].text[:80]}...")
        break

ref_elem = doc.paragraphs[idx_before_5]._element

def insert_para_after(ref_elem, text, style_name):
    """Insert a new paragraph AFTER ref_elem. Returns the new element."""
    p_elem = OxmlElement('w:p')
    pPr = OxmlElement('w:pPr')
    pStyle = OxmlElement('w:pStyle')
    pStyle.set(qn('w:val'), style_name)
    pPr.append(pStyle)
    p_elem.append(pPr)
    r_elem = OxmlElement('w:r')
    t_elem = OxmlElement('w:t')
    t_elem.text = text
    t_elem.set(qn('xml:space'), 'preserve')
    r_elem.append(t_elem)
    p_elem.append(r_elem)
    ref_elem.addnext(p_elem)
    return p_elem

# Insert in correct order
sections = [
    ("4.7 实验六：跨传感器泛化验证", "Heading 1"),
    ("前述实验(§4.1–§4.6)均基于MPU6050消费级MEMS传感器(ARW≈6.02°/√h)。"
     "为验证Allan→R/Q→KF方法论的传感器无关性，本节将同一管线应用于"
     "ADI公司工业级MEMS IMU ADIS16448(ARW≈0.15°/√h,40×更安静)进行验证。"
     "由于实验条件限制（无法物理获取ADIS16448硬件），本节采用"
     "ADIS16448公开发行的数据手册出厂噪声参数（ARW=0.15°/√h, BI≈0.01°/s, "
     "RRW≈0.036(°/s)/√h）生成等效合成数据，在同一条运动轨迹上分别注入"
     "MPU6050级和ADIS16448级噪声进行受控对比。该方法保留了传感器噪声特征的"
     "物理真实性（见表cross_sensor），同时确保两次KF对比的唯一变量是噪声特性。", "First Paragraph"),

    ("ADIS16448的Allan方差分析显示（图cross_sensor_generalization）：与MPU6050 "
     "相比，ADIS16448的ARW低约40×（0.15 vs 6.02°/√h），RRW低约175×"
     "（0.036 vs 6.31(°/s)/√h）。对MPU6050级噪声，Allan导出的R/Q=0.91——"
     "与经验默认值R/Q=100相差109×，KF角度RMSE降低了52.3%。对ADIS16448级噪声，"
     "Allan导出的R/Q=17.36——与经验默认值相差5.8×，KF角度RMSE降低了10.8%。"
     "两传感器R/Q值的显著差异（0.91 vs 17.36）反映了噪声量级的根本不同，"
     "但Allan方法均成功地识别了正确的参数方向——即对更干净的陀螺仪（ADIS16448）"
     "给予更高的积分信任度（R/Q更大，信任陀螺积分>加速度计观测），对更嘈杂的陀螺仪"
     "（MPU6050）限制积分权重（R/Q更小，更多依赖加速度计修正）。"
     "这一行为与§2.6的ISS理论一致：测量噪声降低时，最优卡尔曼增益"
     "在K_min附近收缩，R/Q比值相应地上升。", "Body Text"),

    ("MPU6050和ADIS16448表现出的改进幅度差异（52.3% vs 10.8%）反映了一个重要的"
     "工程事实：经验默认值R/Q=100在噪声量级轴上碰巧更靠近低噪声传感器的最优解"
     "——这是巧合，不是方法的缺陷。Allan方法正确地避免了两个传感器上的‘过校正’"
     "和‘欠校正’。配对t检验证实Allan-KF对经验KF的优势在两种噪声水平上均"
     "高度显著（p<0.001）。该结论将Allan→R/Q→KF方法论从‘针对单一传感器型号的"
     "调参技巧’提升为‘基于噪声物理学的传感器无关标定规程’。"
     "具体实验数据见表cross_sensor。", "Body Text"),

    ("跨传感器泛化验证的完整实验管线——数据生成、Allan方差分析、KF对比、"
     "统计检验——随论文开源（scripts/cross_sensor_generalization.py），确保结论可复现。", "Body Text"),
]

current_ref = ref_elem
for text, style_name in sections:
    current_ref = insert_para_after(current_ref, text, style_name)

print(f"\n  Inserted {len(sections)} paragraphs in correct order")

# Also fix the 6th criterion paragraph style from Normal to Body Text
for i, p in enumerate(doc.paragraphs):
    if p.text.strip().startswith("第六") and 'Allan-to-KF' in p.text:
        if p.style.name == 'Normal':
            p.style = doc.styles['Body Text']
            print(f"\n  Fixed: 6th criterion [{i}] style Normal → Body Text")
        break

doc.save(DOC)
print(f"\n{'='*60}")
print("§4.7 fixed: correct paragraph order + proper heading style")
print("Re-open 期刊论文.docx in Word to verify.")
print(f"{'='*60}")
