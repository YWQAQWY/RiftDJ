"""Fill the report draft from measured experiment results; leave game verification explicit."""
from pathlib import Path
from statistics import mean, pstdev
import json
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[2]
results = json.loads((ROOT/'ml_runs/results/metrics.json').read_text(encoding='utf-8'))
doc = Document(ROOT/'deliverables/课程设计报告_草稿_待实验.docx')

def change_prefix(prefix, replacement):
    matches = [p for p in doc.paragraphs if p.text.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f'报告段落定位失败: {prefix!r} ({len(matches)})')
    p = matches[0]
    if p.runs:
        p.runs[0].text = replacement
        for run in p.runs[1:]: run.text = ''
    else:
        p.add_run(replacement)
    return p

def fig_before(prefix, filename, caption, introduction, explanation=None):
    p = next(p for p in doc.paragraphs if p.text.startswith(prefix))
    intro = p.insert_paragraph_before(introduction)
    intro.paragraph_format.first_line_indent = Pt(24)
    pic = p.insert_paragraph_before(); pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.line_spacing = 1.0
    pic.add_run().add_picture(str(ROOT/'deliverables'/filename), width=Cm(14.3))
    title = p.insert_paragraph_before(caption); title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in title.runs: r.font.size = Pt(10.5)
    if explanation:
        detail=p.insert_paragraph_before(explanation)
        detail.paragraph_format.first_line_indent=Pt(24)

change_prefix('报告草稿：', '实验报告：机器学习实验已基于真实 DEAM 数据运行；Windows 国服实际对局与播放效果仍需实机验证。封面个人信息及验收截图待填写。')
for p in doc.paragraphs:
    if p.text.startswith('音乐情绪以效价'):
        p.add_run('数据和模型分别来自公开数据集［3］与模型仓库［4］。')
change_prefix('拟使用 DEAM 静态曲目情绪标签', '本实验使用 DEAM 静态曲目情绪标签［3］。音频由第三方镜像副本获取［5］，压缩包 CRC 检查通过；标注包的校验值与 Zenodo 页面［6］一致。1802 首音频均匹配标注，没有缺失；这些检查不能证明第三方音频副本与官方包逐字节一致。以固定随机种子 42 在歌曲级划分训练、验证和测试集，分别为 1261、270 和 271 首，避免同一首歌的片段跨集合；如果同一艺人有多首歌，歌曲级划分仍可能存在相关性，不能据此声称跨艺人泛化。')
change_prefix('本节的数据必须来自真实 DEAM 运行', '本节使用 1802 首真实 DEAM 歌曲及其歌曲级情绪标注。表2列出测试集的比较结果；MAE 与 RMSE 越小表示误差越小，Pearson 相关系数越接近1表示线性相关越强。为了便于理解，MAE 与 RMSE 均换算回原始 1—9 分制，效价和唤醒度分别报告。MLP 行为 3 个随机种子的均值，“±”后是种子间标准差。')
change_prefix('表2 待完成的真实数据对照实验', '表2 DEAM 测试集上的模型对照结果')
change_prefix('真实训练后应补充有效歌曲数', '表2各模型使用相同歌曲划分；岭回归正则化强度与 MLP 提前停止轮次通过验证集确定。随机种子重复只反映模型训练波动，不等价于重复数据划分。模型部署候选范围在首次测试结果可见后进行了调整，因而所选模型的测试结果不能作为独立盲测性能估计。测试指标未截断；部署时输出限制在播放器坐标范围内。')
change_prefix('冻结 MERT 编码器', '冻结 MERT 编码器［4］，对每个窗口提取特征并对三个窗口取均值，得到768维向量。回归头包含128维隐藏层、ReLU 激活、Dropout 和二维输出层；使用 AdamW 优化器，通过误差反向传播更新回归头，不更新编码器。普通 MLP 使用两个维度的均方误差；加权版本按每个维度标准差 s 构造权重 1/(0.2+s²)，并在训练集上归一化。')
env=next(p for p in doc.paragraphs if p.text.startswith('使用验证集 MAE'))
loss=env.insert_paragraph_before('训练目标为 L = (1/2N)∑ᵢ∑𝒅 wᵢ𝒅(ŷᵢ𝒅−yᵢ𝒅)²。其中 N 是批量样本数，d 表示效价或唤醒度，y 为标注，ŷ 为回归头预测；普通损失的 w 恒为1，加权损失使用标注分歧计算并归一化的权重。')
loss.paragraph_format.first_line_indent=Pt(24)
env_intro=env.insert_paragraph_before('实验使用 NVIDIA GeForce RTX 4060 Laptop GPU（8 GB 显存）提取 MERT 特征，Python 3.12、PyTorch 2.4.1 和 CUDA 12.1；回归头在 CPU 上训练。批大小为64，最多训练250轮，验证集连续25轮无改善则提前停止；MLP 随机种子为11、42、123。环境包版本和数据划分保存在实验目录。')
env_intro.paragraph_format.first_line_indent=Pt(24)
selection=next(p for p in doc.paragraphs if p.text.startswith('客户端接口用于获取选将'))
after=selection.insert_paragraph_before('选曲时，设目标情绪为 (v₀,a₀)，候选曲目的情绪为 (v,a)，排序分数为 √[(v−v₀)²+1.25²(a−a₀)²]，对近期播放且不是当前曲目的歌曲再加 0.07 重复惩罚；得分越小越优。实际切换还受冷却时间与手动选择影响。')
after.paragraph_format.first_line_indent=Pt(24)
change_prefix('本设计将公开音乐情绪数据上的监督学习', '本设计将公开音乐情绪数据上的监督学习与游戏中的规则驱动选曲结合，形成从曲库导入、音频表征、情绪回归到场景播放的方案。已完成真实数据特征提取和对照实验，Windows 国服实机验证及播放体验评价仍待完成。')
fig_before('系统将运行过程分为', '图_系统结构.png', '图1 系统结构与数据流', '为展示机器学习模块和游戏配乐之间的联系，图1给出系统结构与主要数据流。')
fig_before('音频由 FFmpeg 解码为', '图_歌曲情绪标注分布.png', '图2 DEAM 歌曲级情绪标注与数据划分', '为观察标签分布与数据划分，图2展示各歌曲在原始效价和唤醒度坐标中的位置。', '图2中每个点代表一首歌曲，颜色区分数据集合。标签主要集中在坐标中部，极端情绪样本相对较少；因此总体误差不能完整代表极端场景下的性能。')

runs=results['runs']
models=['train_mean','handcrafted_ridge','mert_ridge','mert_mlp','mert_mlp_weighted']
table=doc.tables[-1]
if len(table.rows)!=6: raise ValueError('结果表结构不符合预期')
def values(group, kind):
    vals=[]
    for dim,scale in [('valence',4),('arousal',8)]:
        xs=[r['test'][dim][kind] for r in group]
        if any(x is None for x in xs): vals.append('未定义');continue
        factor=scale if kind in ('mae','rmse') else 1
        avg=mean(xs)*factor
        vals.append(f'{avg:.3f}±{pstdev(xs)*factor:.3f}' if len(xs)>1 else f'{avg:.3f}')
    return ' / '.join(vals)
for row,name in zip(table.rows[1:],models):
    group=[r for r in runs if r['name']==name]
    if not group: raise ValueError('缺少实验结果: '+name)
    for cell,kind in zip(row.cells[1:],('mae','rmse','pearson')):
        cell.text=values(group,kind)
        for p in cell.paragraphs:
            p.paragraph_format.line_spacing=Pt(16)
            for run in p.runs: run.font.size=Pt(9)

labels={'train_mean':'均值基线','handcrafted_ridge':'手工特征岭回归','mert_ridge':'MERT 岭回归','mert_mlp':'MERT MLP','mert_mlp_weighted':'MERT 加权 MLP'}
best_by_dim={}
for dim in ('valence','arousal'):
    best_by_dim[dim]=min(models,key=lambda n: mean(r['test'][dim]['mae'] for r in runs if r['name']==n))
analysis=next(p for p in doc.paragraphs if p.text.startswith('表2各模型使用相同歌曲划分'))
analysis.add_run(f" 在本次固定划分中，效价 MAE 最低的是{labels[best_by_dim['valence']]}，唤醒度 MAE 最低的是{labels[best_by_dim['arousal']]}；这是描述性比较，不代表对其他数据集或所有划分都成立。")

chosen=results['chosen_by_validation']
detail = f"正则化系数 {chosen['alpha']}" if chosen['model']=='mert_ridge' else f"随机种子 {chosen['seed']}，最佳轮次 {chosen['best_epoch']}"
change_prefix('后续应根据真实实验结果分析泛化', f"最终播放器使用 MERT 特征上验证集 MAE 最低的回归头：{chosen['model']}，{detail}。部署候选范围是在首次测试结果可见后扩大到岭回归的，所选模型需要新的独立测试集验证。模型预测的是音乐平均情绪，不能据此证明玩家体验提升。预训练数据可能与评测歌曲存在未知重叠，本实验也未控制艺术家交叉；需要更严格的外部数据与实机用户评价。")
for citation in ['［5］herrjyj. herrjyj-deam-assets［DB/OL］. https://huggingface.co/datasets/herrjyj/herrjyj-deam-assets （访问日期：2026-12-22）.', '［6］DEAM annotations［DB/OL］. Zenodo, https://doi.org/10.5281/zenodo.11400122 （访问日期：2026-12-22）.']:
    p=doc.add_paragraph(citation)
    for r in p.runs: r.font.size=Pt(10.5)
out=ROOT/'deliverables/课程设计报告_实验版_待实机验收.docx'
doc.save(out)
print(out)
