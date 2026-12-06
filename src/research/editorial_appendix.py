"""Appendix tables with units kept close and repeated headers on continuation pages."""

from .publication import tex


GROUPS = {
    '1987 至 2011 年度状态对账': '航段状态与延误分布',
    '节日配对与多重比较': '配对差与共同支持',
    '周转间隔与运营时段的分层估计': '周转与排序',
    '等预算回放的逐月投入与代理对账': '回放投入与外部参照',
}


def long_table(title, headers, rows, note, left=1, cols=None, *, widths=None, left_columns=None, spacing=1.22):
    if widths is None:
        widths = {5:(53,25,25,37,32),6:(22,30,30,28,33,29),7:(18,29,25,25,25,25,25)}[len(headers)]
    assert sum(widths)==172 and len(widths)==len(headers), (title,widths)
    leading = set(range(left)) if left_columns is None else left_columns
    spec='@{}'+''.join('>{\\'+('raggedright' if i in leading else 'raggedleft')+
        r'\arraybackslash}p{\dimexpr '+str(w)+'mm-'+str(1 if i in (0,len(widths)-1) else 2)+r'\tabcolsep\relax}'
        for i,w in enumerate(widths))+'@{}'
    head=' & '.join(r'\textbf{'+tex(v)+'}' for v in headers)+r'\\\midrule'
    def cell(value):
        return tex(value).replace(r'\_',r'\_\allowbreak ')
    body=[' & '.join(map(cell,row))+r'\\' for row in rows]
    return '\n'.join([r'\Needspace{38mm}\begingroup\fontsize{11bp}{15bp}\selectfont\setlength{\tabcolsep}{3.5pt}',
       r'\renewcommand{\arraystretch}{'+f'{spacing:.2f}'+r'}',
       r'\setlength{\parskip}{0pt}\setlength{\LTpre}{6pt}\setlength{\LTpost}{5pt}\setlength{\LTcapwidth}{\linewidth}',
       r'\begin{longtable}{'+spec+'}',r'\caption{'+tex(title)+r'}\\',r'\toprule',head,r'\endfirsthead',
       r'\multicolumn{'+str(len(headers))+r'}{@{}l@{}}{\textbf{表 \thetable\quad '+tex(title)+r'（续）}}\\[2pt]',
       r'\toprule',head,r'\endhead',r'\midrule\endfoot',r'\bottomrule\endlastfoot',*body,
       r'\end{longtable}',r'\endgroup',r'\noindent '+tex(note)+r'\par\medskip'])


def compact_tables(atlas, reports, appendix_tables, annex=()):
    body=appendix_tables(atlas, '', renderer=long_table, section_groups=GROUPS)
    if annex:
        body+='\n'+r'\Needspace{54mm}\section{近期运行与分层对照}'+ '\n'+'\n'.join(annex)
    entries=sorted(atlas,key=lambda k:('PABSMED'.index(k[0]),k))
    rows=[(fid,atlas[fid].title,
           '/'.join(f'{n:02}' for n,v in reports.items() if fid in v),
           '、'.join(x.removeprefix('@').removesuffix('.parquet') for x in atlas[fid].sources)) for fid in entries]
    return body+'\n'+r'\section{五册图源索引}'+'\n'+long_table(
        '图号、刊登册次与统计源表',['图号','图名','册次','源表主名'],rows,
        '同一幅图只统计在实际刊登的册次。源表主名与图号亦见线上图录。',
        widths=(15,72,24,61),left_columns={0,1,3},spacing=1.10)
