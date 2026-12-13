"""Compile five explicitly non-release proofs from shared, checked evidence."""

import csv
import re
import shutil
import subprocess
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from src.project_paths import REPORTS, REPORT_NAMES, PUBLICATION
from src.report_cover import TEAM
from .baseline import BASELINE_COMMIT, baseline_blob
from .common import AUDIT, CLAIMS, FIGURE_REGISTRY, ROOT, TABLES, TEX, dump, fingerprint, load, relative
from .china import SOURCE, DEFINITIONS, AIRPORTS

ENG_SCRIPT = 'src/research/scan.py'
REPORTING='1987-10 至 1989-12；2000-01 至 2026-09'
TITLES = (
    '大规模航空运行数据的多源采集、覆盖审计与可复现数据资产构建',
    '超大规模航空运行数据的质量控制、状态识别与同机周转连接',
    '美国国内航班延误的多尺度时空异质性与运行网络统计',
    '航空延误的事前风险排序与固定预算周转缓冲回放',
    '美国国内航班延误传播、机场风险异质性与周转缓冲资源配置',
)
SHORTS = ('商务数据采集','商务数据预处理','商务数据统计分析','商务数据挖掘','期末研究报告')
ABSTRACTS = (
    '本报告从研究问题反推数据需求，区分 BTS 报告承运人版、营销版和 ASA 历史档案。实测重点是逐月归档与清洗产物的一一对应、数据缺档，以及中国公开统计的粒度与授权边界。',
    '本报告从逐航班事实视图复核互斥状态与分析分母，讨论时刻标准化、机场连续性、机尾匹配及异机对照留存。状态标志并非统一筛除条件；同机连接有独立的候选集合。',
    '本报告比较总延误负担、单位负担、条件晚到概率和分布尾部；以月度、星期时段、节假日、机场和有向航线网络为观察尺度。对相关航班不使用逐行独立假设。',
    '本报告按历史时间滞后构造月度运营场景，比较按量、历史分钟、Ridge 和梯度提升，在一致候选集合中评估固定名额覆盖，并重新分析冻结的等分钟预算回放。',
    '美国研究覆盖全体报告航段、有效到港、可配同机边及历史候选场景四类不同样本。报告将负担分布、同异机差异、排序回测和代理回放串联起来，并以中国民航局官方聚合统计检验跨国家比较的边界。',
)


def tex(v):
    chars = {'\\':r'\textbackslash{}', '&':r'\&', '%':r'\%', '$':r'\$', '#':r'\#', '_':r'\_',
             '{':r'\{', '}':r'\}', '~':r'\textasciitilde{}', '^':r'\textasciicircum{}', '–':'--', '×':r'\ensuremath{\times}'}
    return ''.join(chars.get(c,c) for c in str(v))


def fmt(v):
    return f'{int(v):,}'


def write(path, text):
    path.write_text(text+'\n', encoding='utf-8')


class Evidence:
    def __init__(self):
        self.snapshot = load(AUDIT/'scan.json')['frozen_snapshot']
        self.m = pd.read_csv(TABLES/'month-metrics.csv')
        self.s = self.m.select_dtypes('number').sum()
        self.mechanical = pd.read_csv(TABLES/'turn-effects.csv').query("design=='all' and contrast=='excess'").iloc[0]
        self.model = pd.read_csv(TABLES/'model-effects.csv').query("domain=='temporal' and rule=='gradient' and fraction==.1").iloc[0]
        self.replay = pd.read_csv(TABLES/'replay-effects.csv').query("budget==50 and efficiency==.7 and contrast=='risk_vs_uniform'").iloc[0]
        self.cn = load(AUDIT/'china-summary.json')
        self.cn_air = load(AUDIT/'china-attachments.json')['airport_workbook']
        self.rebuilt=load(AUDIT/'replay-rebuild.json')
        self.carriers=pd.read_csv(TABLES/'carrier-standardized.csv')
        self.binary=pd.read_csv(TABLES/'model-classification.csv').query("domain=='temporal'")
        self.regression=pd.read_csv(TABLES/'model-regression.csv').query("domain=='temporal'")
        self.archives=load(AUDIT/'archive-verification.json')['summary'] if (AUDIT/'archive-verification.json').is_file() else None
        with FIGURE_REGISTRY.open(encoding='utf-8-sig', newline='') as stream:
            self.figures = {r['figure_id']:r for r in csv.DictReader(stream)}
        self.claims = []

    def claim(self, ident, reports, dataset, metric, denominator, script, figure, value, *, snapshot=None, note=''):
        file = TABLES/dataset if (TABLES/dataset).is_file() else AUDIT/dataset
        self.claims.append(dict(claim_id=ident, report_id=reports, data_snapshot=snapshot or self.snapshot,
              dataset=relative(file), metric=metric, denominator=denominator, script=script, figure_id=figure,
              value=value, verification='recomputed_from_local_evidence' if snapshot is None else 'validated_official_aggregate',
              dataset_sha256=fingerprint(file), limitations=note))
        return value

    def setup(self):
        state = ['arrivals','cancellations','diversions','arrival_missing','status_conflict','bad_status']
        if not (self.m[state].sum(axis=1)==self.m.records).all():
            raise ValueError('Mutually exclusive status accounting does not close')
        self.records=self.claim('C001','01;02;03;05','month-metrics.csv','报告记录总数','报告行完整枚举',ENG_SCRIPT,'U03',fmt(self.s.records))
        self.months=self.claim('C002','01;05','month-metrics.csv','报告版不同月份数','审计通过且本地可读分区',ENG_SCRIPT,'U01',fmt(self.m.month.nunique()))
        self.arrivals=self.claim('C003','02;03;05','month-metrics.csv','有效正常到港','取消为零、备降为零、到港延误有限',ENG_SCRIPT,'U05',fmt(self.s.arrivals))
        self.arr15=self.claim('C004','03;05','month-metrics.csv','至少晚到15分钟的有效正常到港','同 C003',ENG_SCRIPT,'U13',fmt(self.s.late15),note='U13 仅使用三年子样本，不等于此全期总数。')
        self.rate=self.claim('C005','03;05','month-metrics.csv','全期 ARR15 (%)','有效正常到港',ENG_SCRIPT,'',f'{100*self.s.late15/self.s.arrivals:.2f}')
        self.cancel=self.claim('C006','02;03;05','month-metrics.csv','全期取消率 (%)','全体报告；取消且未备降',ENG_SCRIPT,'U05',f'{100*self.s.cancellations/self.s.records:.3f}')
        self.claim('C007','05','turn-effects.csv','同机差减异机差（百分点）','仅可配边；先序晚到状态分组','src/research/estimate.py','U15',f'{self.mechanical.effect_pp:.2f}',note='非因果；不排除调度和恢复策略混杂。')
        self.claim('C008','04;05','model-effects.csv','时间留出10%名额下梯度模型覆盖增量（百分点）','各月有观测结局候选的分钟总和；月等权','src/research/model.py','U17',f'{self.model.delta_pp:.2f}',note='真实历史发布时间未核验。')
        self.claim('C009','04;05','replay-effects.csv','风险相对均匀的代理吸收差','每实际投入100分钟；50分钟/百边预算、效率0.70；月等权','src/research/estimate.py','U19',f'{self.replay.effect:.2f}',note='冻结分配明细重汇总，不是逐边重放；不是经营收益。')
        self.claim('C010','01;05','china-summary.json','中国2025国内客运航班正常率 (%)','公开文章未给原始分母','src/research/china.py','',f"{self.cn['normal_rate_pct']:.2f}",snapshot='CAAC-2025')
        self.claim('C011','01;05','china-airports-2025.csv','机场旅客吞吐量（人次）','工作表非缺失机场吞吐量合计','src/research/china.py','U21',fmt(self.cn_air['reported_totals']['passengers_2025']),snapshot='CAAC-2025',note='含国内、国际的机场统计，非去重旅客流量；U21 是前十五机场。')
        g=self.binary.query("rule=='gradient'").iloc[0]
        self.claim('C012','04','model-classification.csv','时间留出梯度分类的平均精确率','训练域 P90 阈值；只评估已发行且结局有观测的候选','src/research/model.py','U24',f'{g.ap:.4f}',note='不是对全部航班的概率；未核验部署发行时间。')
        with CLAIMS.open('w',newline='',encoding='utf-8-sig') as file:
            wr=csv.DictWriter(file,list(self.claims[0])); wr.writeheader(); wr.writerows(self.claims)

    def picture(self, fid):
        f=self.figures[fid]
        parts=[fid,f['title'],f['question'],f['source']+'；'+f['sample'],f['denominator'],f['uncertainty']+'；'+f['limitation']]
        return r'\Evidence'+''.join('{'+tex(p)+'}' for p in parts)+'\n'

    def table(self, headers, rows, columns, caption=None, ident=None):
        def line(row):
            return ' & '.join(tex(x) for x in row)+r' \\'+'\n'
        t='\\par\\needspace{6\\baselineskip}\\noindent\\begin{tabularx}{\\linewidth}{@{}'+columns+'@{}}\n'+r'\toprule'+'\n'+line(headers)+r'\midrule'+'\n'
        t+=''.join(line(row) for row in rows)+r'\bottomrule'+'\n'+r'\end{tabularx}\par'+'\n'
        if not caption:
            return t
        return '\\begin{table}[!htbp]\n\\caption{'+tex(caption)+'}\\label{tab:'+ident+'}\n'+t+'\\end{table}\n'

    def state_table(self):
        rows=[(label,fmt(self.s[col]),f'{self.s[col]/self.s.records*100:.5f}') for label,col in [
              ('有效正常到港','arrivals'),('取消而未备降','cancellations'),('备降而未取消','diversions'),
              ('正常状态、到港延误不可用','arrival_missing'),('取消与备降冲突','status_conflict'),('非法状态代码','bad_status')]]
        return self.table(('互斥状态','记录数','占全部报告行（\u0025）'),rows,'Yrr',
                          '月分区逐行核算后的互斥状态。列合计仅可能受显示舍入影响。','state')

    def China(self):
        n=self.cn_air['validated_airport_rows']; missing=self.cn_air['passenger_count_missing']
        return fr'''
\section{{中国国内航空公开数据}}
中国民航局发布的统计公报和运行效率资料以年、机场或更高层级公布，不提供足以连接飞机前后序的公开逐行记录。研究对官方原文、机场表和效率报告分别归档，使用指纹验证本地缓存。机场表保留源行号、原名称和原单位，不从吞吐量反推航段。

2025 年国内客运航班正常率为 {self.cn['normal_rate_pct']:.2f}\%，平均延误为 {self.cn['mean_delay_minutes']:.0f} 分钟\cite{{caac-news,caac-def}}。公开文章未披露这个正常率的逐航班分母，因而不能和 BTS 有效到港晚点率求差。机场表有 {n} 个数据行，其中 {missing} 行当年旅客吞吐量空缺；其余已报告值加总与原表合计 {fmt(self.cn_air['reported_totals']['passengers_2025'])} 人次一致\cite{{caac-airports}}。官方表的机场规模含国内外业务，不能拿它替代国内客运航班量。
''' + self.table(('指标','美国 BTS 可复算口径','中国公开材料的可用性'),[
            ('准点及晚到','有效正常到港中的到港延误达阈值比例','公开正常率采用原口径；不换算、不作差'),
            ('机场规模','报告航段条数；或另取同粒度的旅客来源','旅客吞吐人次和起降架次；不能和报告到港条数直接比值'),
            ('周转及尾部','机尾与时刻满足条件后可做分层','无获授权逐班数据；不能估计航班分钟分布或周转效应'),
        ],r'p{.17\linewidth}YY','中美指标口径对照：可复算项目与不可复算项目','china-map')

    def first(self):
        core = fr'''
\section{{问题、证据粒度与采集边界}}
机场风险分析需要完整的报告航段分母；延误分钟分析需要保留已正常到港但无可用延误值的状态；同机传播则另外要求机尾与成套时刻。三者不是一个数据清单能无条件支持的任务。主分析因此用 BTS 报告承运人产品，外部源按各自统计单位独立保留。

\section{{从目录到可复算分区}}
采集入口先登记产品、月份、候选链接与实际取得的归档。落盘归档保留长度和 SHA-256。清洗程序读取 ZIP 中的 CSV，用 Arrow 按批处理列投影、数值和日期，并生成 Parquet。目录是发现记录，下载清单是回执，清洗审计才是进入分析的资格。冻结快照不是原始文件的替代品。

本轮对照清单长度、历史 SHA-256 关联以及本地 Parquet 元数据，再逐行核对主要数值。{self.archive_note()} 成功状态反映存量归档，不等于可估计历史网络请求成功率。

\section{{BTS 和 ASA：重叠与断档}}
报告承运人版共 {self.months} 个月、{self.records} 条报告记录。其本地范围为 {REPORTING}，不能把首月和末月之间视为完整区间。ASA 为中间非重叠历史月份提供历史派生统计，不能替代 BTS 现行机场和承运人标识，更不用于同机连接。本轮重新计算的 BTS 数字不含 ASA。

营销版从 2018 年起可做报告与营销口径的覆盖核对；同一物理航班可能被两个产品观察到，因此不能以两版记录相加代表运输规模。归档压缩率还受到字段、内容和编码影响，文件大小不得用于推算月度记录量。

记录规模与有效正常到港的分母并不同步。N05 保留 1990–1999 的空段，不以直线跨接；2000 年后两者同向增长，但到港分母的波动幅度小于记录规模。
'''
        return core+self.picture('U01')+self.picture('U02')+self.picture('U03')+self.picture('N05')+r'''
\section{覆盖日历与归档连续性}
N01 以年×月日历显示每月报告记录行数（对数色阶），空白格表示该月没有本地 BTS 存档，不是零记录；N04 在产品有效年代内标出缺失月份。两图共同区分“归档覆盖”与“分析分母”：归档连续不代表字段质量一致，后者见报告 02。
'''+self.picture('N01')+self.picture('N04')+r'''
\section{外部数据源与交叉核验的约束}
T-100 用于航段或市场运输业务对照；FAA 登机量反映机场旅客业务规模；OPSNET 反映其公布的系统、设施或延误报告口径。NOAA 站点观测通过地点、时区和向过去的匹配进入分析，不扩展未覆盖机场。已有项目的外部源 JSON 可以登记覆盖，但不是本轮从每个外部原始文件重估后的结果。
'''+self.China()+self.picture('U21')+r'''
\section{复现和归档说明}
复算路径由采集清单、月审计路径和快照指纹串联。中国材料另存于独立缓存，不进入 BTS 清洗器。未确认再分发及历史批量访问许可的机场网页、服务接口及研究样本只做来源调查，不作爬取。逐月数值随表提供，原档既不上传，也不在工程内做第二份复制。
'''

    def archive_note(self):
        if self.archives is None:
            return '本次构建没有 ZIP 的重新散列与 CRC 回执；快速清单对账不是完整重验。'
        a=self.archives
        return f"在清单列出的 {a['assets']} 个产品月档中，{a['validated']} 个通过了实际字节数、SHA-256、CSV 成员和表头、ZIP CRC 校验。"

    def second(self):
        return fr'''
\section{{逐行事实与质量状态}}
从 {self.records} 条 BTS 报告行构建只读事实视图。标识使用归档月份和 Parquet 物理行号，可定位文件，不等同于识别现实世界中唯一航段的业务键。实际航段可能共享日期、航班号和航线，未经核验不能依据弱键去重。原始投影未提供可信机型字段，事实视图置为空值并记录原因。

需要分别保留记录状态、时间质量和标识质量。取消率为 {self.cancel}\%，以所有报告记录为分母；比例不决定同机边筛选，也不用于填补取消航班的到港延误。{self.arrivals} 条有效正常到港才用于计算条件晚到率。表~\ref{{tab:state}} 检查互斥状态闭合。
'''+self.state_table()+self.picture('U05')+self.picture('U04')+r'''
\section{字段质量的年度结构}
字段质量并非随时间单调改善。N02 按年汇总机尾缺失、计划时钟非法、键缺失、到港延误缺失、状态冲突、无效状态与月份错配的比例；机尾缺失直接限制同机连接，计划时钟非法直接限制周转计算，两类标志在相邻年份间仍会跳变。年度率以当年全部报告记录为分母，标志之间可以重叠，不能相加为一个“总缺失率”。
'''+self.picture('N02')+r'''
\section{时刻标准化与夏令时}
事实视图保留本地 HHMM，不强行补绝对时间。周转入口先把起点的计划起飞换成 UTC，再用计划飞行时长推得计划到港；检查两端记录时钟，验证实际时钟与飞行时长。24:00 需处理日期进位。夏令时重复或不存在的墙上时刻没有唯一映射时，保守排除，不静默选一个时差。

\section{同机边和异机对照}
在同一机尾的计划时序中取直接前序，要求机场连续、前序实际到港不晚于后序实际起飞、且计划周转位于 20 至 240 分钟。月份边缘保守截去两天。异机对照来自同机场、承运人、日期、计划时段和周转箱，且机尾必须不同。对照不可用时仍可保留合格同机边用于描述，不能将两种分母混用。
'''+self.picture('U06')+r'''
\section{分母收缩与状态构成}
分母需要逐层可见。N03 把报告记录、有效正常到港与 15/60/180 分钟阈值并列；百分比以报告记录为分母，阈值层之间不是互斥子集，不能把 180 分钟层当成 60 分钟层的子样本份额。N06 进一步把非正常记录拆成延误缺失、取消、备降与无效/冲突四类；若用 100% 堆叠面积图，97% 的正常记录会把其余状态压成不可见的一层，因此正常占比与非正常计数分面板呈现。N08 用二项 p-chart 检查月度晚到率是否超出固定样本量下的抽样波动，超出 3σ 的月份单独标出，但不据此宣称结构性突变。
'''+self.picture('N03')+self.picture('N06')+self.picture('N08')+r'''
\section{留存解释和缺口}
机尾缺失、编码冲突和计划分钟无效可以重叠，图形的质量标志不是互斥分组。现有边缓存不保存完整机尾与每条实际周转间隔，不能从分组表逆推逐边连接；观察到短、中、长窗差异也不等于用其他时间窗重跑了匹配。完整漏斗需记录机尾、时区、邻接、边界及对照约束每一步的行数。
'''

    def third(self):
        return fr'''
\section{{估计对象}}
全期有效正常到港 {self.arrivals} 次，其中至少晚到 15 分钟 {self.arr15} 次，条件比例 {self.rate}\%。全部报告行取消率为 {self.cancel}\%。总晚到分钟是对拥堵和服务规模敏感的负担指标；除以报告行得到单位报告负担；尾部超过 60 或 180 分钟的比例又是不同风险量。它们不能通过一个综合名次互相代替。

\section{{时间结构与运营节律}}
季节分解限制于连续的 60 个观察月，不连接历史缺档。STL 使用 12 月周期，将近期系列分成趋势、季节项和残差，不能凭残差视觉判断结构断点。星期和小时分析以出发机场计划当地时钟划分，结果变量仍是到港晚点，横轴不能解读为到港当地小时。
'''+self.picture('U07')+self.picture('U08')+r'''
\section{季节子序列与年×月结构}
季节子序列把每个日历月单独展开，避免 12 个月共用一条趋势线掩盖月份差异；日历热力图则同时保留年与月的二维结构。两图都断开 1990–1999 的缺档，不把 ASA 历史段拼入 BTS 序列；颜色只表示晚到比例，不表示航班量。
'''+self.picture('N09')+self.picture('N10')+r'''
\section{日历窗口与多重比较}
节日前后两日分别与前后七天的同星期日期比较，将每年作为重复观察单元。窗口可以提示何时继续检查航班计划和需求，但未调节机场、承运人或天气构成。边际区间与 Holm 校正后的显著性检验是不同项目：边际区间不跨零不能直接写成多重校正后的发现。
'''+self.picture('U09')+r'''
\section{机场规模、单位风险与集中度}
机场风险区间将入选机场与同周其他机场配对，四周块保留短期序列相关。小机场要同时看样本支持和收缩后排序；固定先验权重只是敏感性参照，不声称具有逐机场后验覆盖率。地图点代表机场位置，不绘未匹配 IATA 或区域外机场；单位负担的图色表达不同于总分钟点径。
'''+self.picture('U10')+self.picture('U11')+self.picture('U12')+fr'''
\section{{机场规模、单位风险与风险维度}}
N18 以记录数为横轴、ARR15 为纵轴、气泡为总晚到分钟，四象限线取中位数；N19 把取消率与晚到率并列。两图说明“规模—单位风险”和“延误—取消”不是同一个维度：总分钟大的机场未必单位风险高，取消率高的机场也未必晚到率高。象限线与中位数只是阅读辅助，不是显著性边界，也不控制航线与班表构成。
'''+self.picture('N18')+self.picture('N19')+fr'''
\section{{承运人比较中的机场月构成}}
取 2023 至 2025 年有效到港量前五的报告承运人，只保留五家各至少 50 次有效到港的共同机场月。同一机场月的标准权重取五家合计有效到港，每家先算格内风险，再用这个权重平均。共同支持来自 {fmt(self.carriers.arrivals.sum())} 次有效到港；原始承运人样本有 {fmt(self.carriers.full_arrivals.sum())} 次。覆盖改变与权重改变是两步，不用全样本原始值直接减标准化值。
'''+self.picture('U22')+r'''
\section{分布尾部与有向网络}
延误频次表可精确计算经验尾部曲线，不用对数正态外推或对单航段重采样。年度网络以有合格联系的机场为节点、至少 52 条年度报告记录的有向 OD 为边；密度随节点集合与阈值共同变化，不能用作延误传播的直接测量。
'''+self.picture('U13')+self.picture('U14')+r'''
\section{分布的多重视角}
ECDF 显示常见延误区间的整体位移，分位趋势只保留若干尾部切点，平均超额函数描述超过阈值后的剩余期望。三者回答不同问题，不能互相替代；平均超额随阈值升高而样本减少，图中只给经验曲线，不拟合参数尾部，也不外推到观测范围之外。
'''+self.picture('N14')+self.picture('N16')+self.picture('N17')+r'''
\section{网络结构}
网络结构用四个视角交叉：度分布的厚尾程度、中心性与到港风险的散点、前十大机场的 OD 流量矩阵，以及控制规模后的主干图。节点与边均经阈值筛选，主干图不表示地理距离，中心性与风险的横截面相关也不构成因果；OD 矩阵只含前十大起点与前十大终点，矩阵外航线未显示。
'''+self.picture('N20')+self.picture('N21')+self.picture('N22')+self.picture('N23')+r'''
\section{解释边界}
机场层面存在共享天气、拥堵和管制冲击；相同承运人跨机场的记录也可能共同变化。运营周块和多重比较校正不能代替完整的多维聚类。承运人结果仅去除到港机场与月份构成差异，不调整航线构成。地理暴露及事件前趋势需要独立证据。
'''

    def fourth(self):
        rows=[(r.rule,f'{r.mae:,.1f}',f'{r.rmse:,.1f}',f'{r.r2:.3f}') for r in self.regression.itertuples()]
        errors=self.table(('连续分钟规则','MAE（分钟）','RMSE（分钟）','决定系数'),rows,'Yrrr',
                          '同一个具有可观测标签的时间留出集合；按场景等权。','model-error')
        g=self.binary.query("rule=='gradient'").iloc[0]; base=self.binary.query("rule=='volume_probability'").iloc[0]
        return fr'''
\section{{任务、候选和标签}}
排序单位是机场、报告承运人、四小时计划时段和目标月的组合，预测的是场景内晚起飞分钟总负担，不是单航班的准点概率。对目标月 $t$，在 $t-2$ 已有至少 50 条历史记录的场景才发出评分；结果不可见的候选仍参加排名。结果为缺失的候选不改成零，覆盖分母只用观测到的分钟。

\section{{按时点构造特征}}
历史量与单位风险来自 $t-2$；延伸历史特征使用 $t-3$ 和 $t-12$，缺失时采用明确的缺失指示并回退到 $t-2$。季节和当地时段是确定性特征。训练到 2024 年 10 月，时间测试为 2025 年 1 月至 2026 年 9 月。组留出排除训练组中的指定机场或承运人，但仍允许这些测试组的历史统计，不等于冷启动。尚未核验每份上游月档的真实发布日期，因而称历史滞后回测，不称已验证事前部署。

\section{{固定名额排序效果}}
同一场景、同一名额，梯度方法在 10\% 名额下相对按量覆盖增加 {self.model.delta_pp:.2f} 个百分点，三月块区间 [{self.model.lo_pp:.2f}, {self.model.hi_pp:.2f}]。这些比较应以历史分钟而不仅是按量作为强对照，不能由按量增量推断每个模型之间的配对差。各域候选集合不同，区间不用于直接比较哪个域更容易。
'''+self.picture('U17')+self.picture('U18')+fr'''
\section{{留出域上的泛化与概率诊断}}
N24 把四个留出域的 10\% 名额覆盖增益并排，暖色表示正增益；它检验的是“同一模型在不同切分下是否仍优于按量”，不是四个域之间的效应大小比较。N25 用三个面板分别给出平均精确率、ROC AUC 与 Brier 分数，避免把三个指标压成一个综合分；概率模型的分箱校准见 U24，二者不重复表达同一结论。
'''+self.picture('N24')+self.picture('N25')+fr'''
\section{{预测分钟误差与高负担事件}}
连续误差使用同一批 {fmt(g.n)} 个有观测结果的历史候选。分钟误差和名额覆盖不等价：前者惩罚点预测的幅度误差，后者只考察资源名额内捕获了多少分钟。表~\ref{{tab:model-error}} 不把无单位的流量分数当作分钟预测。
'''+errors+fr'''
概率任务另设训练期第九十分位阈值（时间域 {g.threshold_minutes:,.1f} 分钟）。留出期高负担为 {fmt(g.positives)} 个，比例 {g.prevalence*100:.2f}\%。梯度分类 AP 为 {g.ap:.4f}，仅历史量的基线为 {base.ap:.4f}；对应 Brier 分数为 {g.brier:.4f} 和 {base.brier:.4f}。不同留出域的训练阈值和流行率不同，不直接把 AP 差解释为域迁移效应，校准图也不代表做过再校准。
'''+self.picture('U24')+fr'''
\section{{固定分钟回放与决策边界}}
回放将同机边按既定规则置于固定预算内，比较均匀、按量和风险分配。复核要求同月候选数和实际投入完全配平；效率为零时代理吸收必须为零。在每百边 50 分钟、效率 0.70 的口径下，风险相对均匀的月均差为 {self.replay.effect:.2f}，区间 [{self.replay.lo:.2f}, {self.replay.hi:.2f}]，单位为每实际投入百分钟的代理分钟。
'''+self.picture('U19')+self.picture('U20')+fr'''
\section{{预算前沿、月度稳定性与后悔值}}
N26 在同一吸收效率下比较三种规则的预算—代理收益曲线，只连接已有的预算格点，不外推最优曲线。N27 用龙卷风图给出风险配置相对基线的月度区间：均值点、最好月与最差月同时显示，避免只看均值。N29 以 oracle 为事后上界计算后悔值，oracle 使用真实吸收结果，只作参照，不代表可实现的策略。N30 给出不同单元容量上限下的利用率矩阵，用于检查可行容量是否被耗尽；四图共用同一批测试月与代理口径，不能与经营收益混读。
'''+self.picture('N26')+self.picture('N27')+self.picture('N29')+self.picture('N30')+fr'''
\section{{缓存重跑和容量约束}}
以只读方式读取 {fmt(self.rebuilt['cached_edges'])} 条已通过连边筛选的缓存，按原哈希时钟类型重新执行 {self.rebuilt['equal_budget_rows']} 个等分钟分配场景，另计算 {self.rebuilt['capacity_rows']} 个容量约束场景。容量方案的共同可行边先确定，用相同实际投入比较分配方式。该压力测试并非机场门位或机组可行性核算。
'''+self.picture('U23')+r'''
\section{研发与部署之间的缺证}
预测效果、回放代理与真实经营收益是三个不同层级。现有分析未验证航空公司实际排班、机组和机场门位约束，也没有独立处理组实现现场效益估计。特征消融与不同发布迟滞压力测试尚未完成。
'''

    def final(self):
        return fr'''
\section{{研究设计与证据等级}}
延误传播研究既要区分物理飞机链，也要考虑机场和空域的共享运行状态。机场网络上的延误延续可以由容量排队和机组、飞机共享共同造成\cite{{pyrgiotis,fleurquin}}。因此，用高覆盖的历史记录定位负担，用更窄的配对样本检查机制，用时序留出考察排序，再用受约束的回放评价代理指标。这些部分不能因为来自同一架构而共享分母。

本报告分别提出五个问题：总负担和单位风险集中在哪里；同机和共同环境能如何分辨；历史信息能否帮助场景排序；缓冲分钟按什么规则分配；外部来源和中国聚合数据能验证哪些而不能验证哪些结论。证据分为描述性、机制相容性、预测和代理回放四级，不设置未经验证的因果标签。

\section{{Q1：负担、单位风险与尾部}}
BTS 报告版共 {self.months} 个月、{self.records} 条报告行。到港延误尾部只在 {self.arrivals} 次有效正常到港中估计，至少晚到 15 分钟 {self.arr15} 次。取消率并非条件到港晚点率的补集。资源管理上，可以先用分钟总量决定排查范围，再用标准化风险和尾部指标选择同规模机场的对照。地理位置和运量可能同时影响两种排序，不能用一种指标排定所有机场。
'''+self.picture('U12')+self.picture('U13')+fr'''
\section{{Q2：同机延续与共同环境}}
在 {fmt(self.mechanical.edges)} 条可配边中，先序晚到与正常组的后序晚起飞差，用同机差减去异机差后为 {self.mechanical.effect_pp:.2f} 个百分点，区间 [{self.mechanical.lo:.2f}, {self.mechanical.hi:.2f}]。这与同机运行链存在额外关联相容；不表明额外关联是机械传播的因果量。调度恢复、换机、航线选择和筛选后样本状态仍可解释差异。相同天气标签也不能排除共同空域和地面冲击。
'''+self.picture('U15')+self.picture('U16')+r'''
\section{Q3：从已知历史到事前排序候选}
时序回测用历史达到样本门槛的场景作候选，拒绝用目标月航班量确定名额。时间域结果描述历史信息的增量价值；组留出不说明没有历史的新机场也会获得同等效果。实际应用还需要检索上游发布日期，并在运营系统中按真正发行时点重建评分。
'''+self.picture('U17')+r'''
\section{Q4：预算约束与可归因性}
代理目标仅看额外缓冲对可吸收先序分钟的上界近似；它不计机队利用损失、连接旅客影响、门位及排班。本轮在冻结回放明细复核相同的候选、实际投入和零效率结果。评估差异主要用于识别应做现场试点的规则，而非估算商业收益。
'''+self.picture('U20')+r'''
\section{Q5：外部资料的证据边界}
T-100 运输业务、FAA 登机量、OPSNET 运行网络和 NOAA 气象变量各有特定粒度。共同支持总量级判断的来源不能自动验证按报告航段计算的晚到率。天气匹配采用先于计划起飞且间隔不超过 90 分钟的观测；缺配独立保留。将天气前后差写作因果冲击，需要独立事件定义、暴露和对照，不能由相关性直接推出。
'''+self.China()+r'''
\section{中国机场规模结构}
N31 比较前二十大机场 2024 与 2025 年旅客吞吐量，连线表示变化方向与幅度；2024 年数值取自官方表的“上年同期”列，两年口径以原表为准。N32 把 2025 年旅客吞吐量与起降架次并列，二者在对数尺度上近似线性，但平均载客量的差异未分解。两图都停留在机场年度聚合层，不能替代逐航班延误分布或周转比较。
'''+self.picture('N31')+self.picture('N32')+r'''
\section{综合结论、运营建议与未完成证据}
全期统计回答的是观察到的总负担，周转样本回答的是机制相容性，历史回测回答的是特定候选和时点下的排序表现。建议先在可完整观测的若干机场做按月预注册的排序和配对验证，再进行配平资源的试点。未经授权，不将中国数据补成逐航班；未经现场验证，不把代理差当成收益。

本校样没有给出完整新增图表或期末篇幅，不是正式交付。跨源逐行核验、完整触发时刻合规检查、机场及承运人构成标准化等工作仍需按审稿清单补齐。
'''


def font_config():
    def choose(candidates, required=True):
        for name in candidates:
            result = subprocess.run(['fc-match',name],capture_output=True,check=True).stdout.decode('utf-8',errors='replace')
            match = re.search(r':\s*"([^"]+)"',result)
            if match and name in [f.strip() for f in match[1].split(',')]:
                return name
        if required:
            raise RuntimeError(f'No supported local font from {candidates}')
        return None
    cjk=choose(['Noto Serif CJK SC','Source Han Serif SC','Noto Serif SC','SimSun'])
    title=choose(['Noto Sans CJK SC','Source Han Sans SC','Noto Sans SC','Microsoft YaHei','SimHei'])
    main=choose(['Libertinus Serif','TeX Gyre Termes'],required=False)
    if main:
        latin=r'\setmainfont{'+main+'}'
    else:
        path=subprocess.run(['kpsewhich','texgyretermes-regular.otf'],capture_output=True,text=True).stdout.strip()
        if path:
            latin=r'\setmainfont[Extension=.otf,UprightFont=*-regular,BoldFont=*-bold,ItalicFont=*-italic,BoldItalicFont=*-bolditalic]{texgyretermes}'
            main='TeX Gyre Termes (TeX distribution)'
        else:
            main=choose(['Times New Roman','Liberation Serif']); latin=r'\setmainfont{'+main+'}'
    sans=choose(['Noto Sans','Arial','Liberation Sans'])
    font_listing = subprocess.check_output(['fc-list']).decode('utf-8',errors='replace')

    def cjk_command(command, family, role):
        matched = subprocess.check_output(['fc-match',family]).decode('utf-8',errors='replace').partition(':')[0].strip()
        paths = {Path(line.split(': ',1)[0]) for line in font_listing.splitlines() if ': ' in line}
        paths = [p for p in paths if p.name==matched and p.is_file()]
        fallback = command+'[BoldFont={'+title+'}]{'+family+'}'
        if not paths:
            return fallback
        path=sorted(paths)[0]
        with TTFont(path,lazy=True) as f:
            if 'fvar' not in f or 'wght' not in {a.axisTag for a in f['fvar'].axes}:
                return fallback
        folder=TEX/'font-cache'; folder.mkdir(exist_ok=True)
        recipe=folder/f'{role}.json'
        weights={'Regular':400, 'Bold':700}
        cfg={'source_sha256':fingerprint(path),'weights':weights,'fonttools':version('fonttools')}
        if not recipe.is_file() or load(recipe)!=cfg or not all((folder/f'{role}-{style}.ttf').is_file() for style in weights):
            for style,weight in weights.items():
                with TTFont(path) as f:
                    instance=instantiateVariableFont(f,{'wght':weight},inplace=True,updateFontNames=True)
                    instance.save(folder/f'{role}-{style}.ttf')
            dump(recipe,cfg)
        return command+f'[Path=font-cache/,BoldFont={{{role}-Bold.ttf}}]{{{role}-Regular.ttf}}'

    body = cjk_command(r'\setCJKmainfont',cjk,'body')
    config='\n'.join([latin,r'\setsansfont{'+sans+'}',body,body.replace(r'\setCJKmainfont',r'\setCJKmonofont',1),
                      cjk_command(r'\setCJKsansfont',title,'title')])
    return config, {'cjk_body':cjk,'cjk_title':title,'latin_body':main,'latin_sans':sans}


def references():
    return r'''\begin{thebibliography}{9}
\bibitem{pyrgiotis} Pyrgiotis N, Malone K M, Odoni A. Modelling delay propagation within an airport network[J]. Transportation Research Part C, 2013, 27: 60--75. \url{https://doi.org/10.1016/j.trc.2011.05.017}.
\bibitem{fleurquin} Fleurquin P, Ramasco J J, Eguiluz V M. Systemic delay propagation in the US airport network[J]. Scientific Reports, 2013, 3: 1159. \url{https://doi.org/10.1038/srep01159}.
\bibitem{caac-news} 中国民用航空局. 中国民航局发布 2025 年民航行业发展统计公报[EB/OL]. 2026-04-17. \url{'''+SOURCE+r'''}.
\bibitem{caac-def} 中国民用航空局. 民航航班正常统计办法[EB/OL]. 2024. \url{'''+DEFINITIONS+r'''}.
\bibitem{caac-airports} 中国民用航空局. 2025 年全国民用运输机场吞吐量排名[DS/OL]. 2026. \url{'''+AIRPORTS+r'''}.
\end{thebibliography}'''


def compile_tex(stem, *, runs=3):
    flags=['-interaction=nonstopmode','-halt-on-error','-file-line-error']
    latexmk=shutil.which('latexmk')
    latexmk_ready=latexmk and subprocess.run([latexmk,'-v'],capture_output=True).returncode==0
    command=[latexmk,'-xelatex',*flags,stem+'.tex'] if latexmk_ready else ['xelatex',*flags,stem+'.tex']
    for i in range(1 if latexmk_ready else runs):
        p=subprocess.run(command,cwd=TEX,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (TEX/(stem+f'.pass-{i+1}.txt')).write_bytes(p.stdout)
        if p.returncode:
            print(p.stdout.decode('utf-8',errors='replace')[-6000:])
            raise RuntimeError(f'Compilation failed for {stem} pass {i+1}')
    return 'latexmk -xelatex' if latexmk_ready else f'xelatex ({runs} passes; latexmk unavailable)'


FROZEN_SECTIONS = (
    ('机场识别、口径与共同支持', ('G04', 'F06', 'F13', 'F14', 'F16')),
    ('周转链与共同环境', ('F17', 'F19', 'F20', 'F21', 'F22', 'F23', 'F24')),
    ('预测误差与配置边界', ('F30', 'F31', 'F35', 'F36', 'F37', 'F38', 'F39', 'F40', 'F48')),
    ('外部来源交叉核验', ('F41', 'F42', 'F43', 'F44', 'F45', 'F46')),
)


def frozen_appendix():
    """Register legacy evidence without re-typesetting non-compliant PDFs."""
    registry = load(ROOT / 'docs' / 'audit' / 'figure-registry.json')
    meta = {row['图号']: row for row in registry['figures']}
    parts = [r'\appendix',
             r'\section{冻结证据与源数据索引}',
             ('本附录登记仍作为数据血缘保留的旧版专题图，但本版不把其 PDF 重新置入版面：'
              '旧图按 229\\,mm 画布绘制，缩放到 162\\,mm 正文宽度后标签仅约 6.3\\,pt，'
              '且原 PDF 含 Type 3 字体，不满足本版排版标准。旧文件原样保留在 '
              r'\texttt{docs/figures/} 与固定提交 ' + BASELINE_COMMIT[:12] +
              ' 中供核对；下表给出图号、图名、来源与限制，正文的新证据由 U/N 系列承担。')]
    for topic, ids in FROZEN_SECTIONS:
        parts.append(r'\subsection{' + topic + '}')
        parts.append(r'\begin{itemize}\setlength{\itemsep}{2pt}')
        for ident in ids:
            row = meta.get(ident, {})
            parts.append('\\item \\textbf{' + ident + '\u3000' + tex(row.get('图名', '')) + '}。'
                         '来源：' + tex(row.get('来源', '')) + '。限制：' + tex(row.get('限制', '')) + '。')
        parts.append(r'\end{itemize}')
    return '\n'.join(parts)


def main():
    TEX.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(PUBLICATION/'flight-study.tex',TEX/'flight-study.tex')
    for design in sorted((ROOT/'docs'/'upgrade'/'latex').glob('*.tex')):
        shutil.copyfile(design, TEX/design.name)
    cfg, fonts = font_config(); write(TEX/'font-config.tex',cfg)
    evidence=Evidence(); evidence.setup()
    analyses=(evidence.first,evidence.second,evidence.third,evidence.fourth,evidence.final)
    compile_status={}
    date=datetime.now().astimezone()
    built=[]
    for i, render in enumerate(analyses,1):
        stem=f'report-{i:02}'
        team=''.join(' & '.join(tex(x) for x in row)+r'\\'+'\n' for row in TEAM)
        macros={'FlightTitle':tex(TITLES[i-1]),'FlightShort':tex(SHORTS[i-1]), 'FlightNumber':f'{i:02}',
                'FlightSnapshot':evidence.snapshot, 'FlightAbstract':tex(ABSTRACTS[i-1]),'FlightDate':date.date().isoformat(),
                'FlightTeam':team}
        source='\n'.join('\\newcommand\\'+k+'{'+v+'}' for k,v in macros.items())
        write(TEX/(stem+'.tex'),source+r'''
\input{flight-study.tex}
\begin{document}
\StudyCover
\tableofcontents
\clearpage
\listoffigures
\clearpage
\input{'''+stem+r'''-body.tex}
\FloatBarrier
\input{references.tex}
\end{document}''')
        body = render()
        if i == 5:
            body += '\n'+frozen_appendix()
        write(TEX/(stem+'-body.tex'),body)
        write(TEX/'references.tex',references())
        compile_status[stem]=compile_tex(stem)
        output=TEX/(stem+'.pdf')
        target=REPORTS/(REPORT_NAMES[i-1]+'.pdf')
        built.append({'name':REPORT_NAMES[i-1],'path':relative(target),'sha256':fingerprint(output),
                      'bytes':output.stat().st_size,'compile':compile_status[stem]})
        print(f'{REPORT_NAMES[i-1]}: {output.stat().st_size:,} bytes',flush=True)
    REPORTS.mkdir(exist_ok=True)
    for i, record in enumerate(built, 1):
        (TEX/f'report-{i:02}.pdf').replace(ROOT/record['path'])
    dump(AUDIT/'publication.json',{'built_at':date.isoformat(),'fonts':fonts,'snapshot':evidence.snapshot,
         'engine':subprocess.check_output(['xelatex','--version']).decode(errors='replace').splitlines()[0],
         'baseline_commit':BASELINE_COMMIT,
         'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
         'python_packages':{k:version(k) for k in ('matplotlib','duckdb','pyarrow','scikit-learn','statsmodels','networkx')},
         'analysis_sha256':{relative(p):fingerprint(p) for p in sorted((ROOT/'src'/'research').glob('*.py'))},
         'release_state':'proofs only','pdfs':built})


if __name__ == '__main__':
    main()
