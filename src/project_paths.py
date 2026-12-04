"""Canonical locations for evidence, publication and transient build products."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT
DATA = ROOT / 'data'
DOCS = ROOT / 'docs'
REPORTS = ROOT / 'reports'
LAB_REPORT_NAMES = ('01-商务数据采集实验报告', '02-商务数据预处理实验报告',
                    '03-商务数据统计分析实验报告', '04-商务数据挖掘分析实验报告')
FINAL_REPORT_NAME = '05-期末研究报告'
REPORT_NAMES = (*LAB_REPORT_NAMES, FINAL_REPORT_NAME)
PUBLICATION = DOCS / 'publication'
SUPPLEMENTS = DOCS / 'supplements'
EVIDENCE = DATA / 'snapshot'
FIGURES = DOCS / 'figures'
SOURCES = DATA / 'figure-data'
REGISTRY = DOCS / 'audit'
BASELINE = DOCS / 'baseline'
BUILD = ROOT / '.build'
QA_CACHE = BUILD / 'qa'
SITE = BUILD / 'site'
RELEASE = BUILD / 'flight-results.zip'


def manifest_path(value):
    return ROOT / value


def stored_path(path):
    path = path.resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
