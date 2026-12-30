from __future__ import annotations

import html
from typing import Any

from .._version import __version__
from ..models import Finding, ScanReport
from ..rules import CATEGORY_LABELS, RULES, SEVERITY_LABELS


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


_CSS = r"""
:root{--ink:#14231f;--muted:#5d6e68;--paper:#f6f3ea;--card:#fffdf7;--line:#d9d4c4;
--teal:#0c6c61;--teal-2:#d8ede7;--amber:#a76506;--red:#a43232;--blue:#315c91;
--shadow:0 10px 30px rgba(28,42,35,.08)}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",
"Noto Sans SC",system-ui,sans-serif;line-height:1.55}
body:before{content:"";position:fixed;inset:0;pointer-events:none;opacity:.35;z-index:-1;
background:radial-gradient(circle at 8% 0%,#c7e4da 0,transparent 34%),
radial-gradient(circle at 100% 12%,#f0d8a9 0,transparent 28%)}
a{color:var(--teal)}code,pre{font-family:"Cascadia Code","JetBrains Mono",Consolas,monospace}
.wrap{max-width:1180px;margin:auto;padding:32px 24px 64px}
header.hero{border-top:6px solid var(--ink);padding-top:24px;margin-bottom:26px}
.eyebrow{font:700 12px/1.4 "Cascadia Code",Consolas,monospace;letter-spacing:.16em;color:var(--teal);
text-transform:uppercase}
h1{font-family:Georgia,"Noto Serif SC","SimSun",serif;font-size:clamp(38px,6vw,76px);
line-height:1.04;letter-spacing:-.045em;margin:14px 0 12px;max-width:960px}
.lead{font-size:17px;color:var(--muted);max-width:760px;margin:0}
.hero-meta{margin-top:20px;color:var(--muted);font-size:13px;display:flex;gap:16px;flex-wrap:wrap}
.stats{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:28px 0 22px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 16px 13px;
box-shadow:var(--shadow)}
.stat b{display:block;font:700 34px/1.1 Georgia,serif;letter-spacing:-.03em}
.stat span{font-size:12px;color:var(--muted)}
.stat.high b{color:var(--red)}.stat.medium b{color:var(--amber)}.stat.low b{color:var(--blue)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);
padding:22px;margin:18px 0}
.panel h2{font:700 21px/1.2 Georgia,"Noto Serif SC","SimSun",serif;margin:0 0 14px}
.rule-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:10px}
.rule{padding:12px;border:1px solid var(--line);border-radius:12px;background:#fbf9f2}
.rule .rid{font:700 12px "Cascadia Code",Consolas,monospace;color:var(--teal)}
.rule strong{display:block;font-size:14px;margin:5px 0 5px}.rule p{margin:0;color:var(--muted);font-size:12px}
.rule .count{float:right;font-weight:700;color:var(--ink)}
.filters{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:16px}
.control{display:flex;flex-direction:column;gap:5px}.control label{font-size:11px;font-weight:700;
color:var(--muted);letter-spacing:.06em;text-transform:uppercase}
select,input{font:inherit;border:1px solid var(--line);border-radius:10px;background:white;
color:var(--ink);padding:10px 12px;min-height:42px}
input{min-width:270px;flex:1}.visible{margin-left:auto;color:var(--muted);font-size:13px;padding-bottom:10px}
.finding{border:1px solid var(--line);border-radius:14px;background:var(--card);margin:12px 0;
overflow:hidden;box-shadow:0 4px 16px rgba(28,42,35,.045)}
.finding[hidden]{display:none}
.finding-top{padding:18px 20px 12px;border-left:6px solid var(--line)}
.finding.sev-high .finding-top{border-left-color:var(--red)}.finding.sev-medium .finding-top{border-left-color:var(--amber)}
.finding.sev-low .finding-top{border-left-color:var(--blue)}
.badges{display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.badge{display:inline-block;border-radius:999px;padding:3px 9px;font-size:11px;font-weight:700;
line-height:1.45;background:#ece9dd;color:var(--ink)}
.badge.id{font-family:"Cascadia Code",Consolas,monospace;background:var(--teal-2);color:var(--teal)}
.badge.high{background:#f8dcd8;color:var(--red)}.badge.medium{background:#f8e6bd;color:var(--amber)}
.badge.low{background:#dbe7f7;color:var(--blue)}.badge.fix{background:#d8ede7;color:var(--teal)}
.finding h3{font:600 18px/1.4 "Segoe UI","Microsoft YaHei",sans-serif;margin:0 0 6px}
.finding h3 a{text-decoration:none;color:var(--ink)}
.msg{margin:0 0 10px;color:var(--muted);font-size:14px}
.loc{font:12px/1.5 "Cascadia Code",Consolas,monospace;color:var(--muted)}
pre.code{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;padding:13px 16px;background:#162a25;
color:#e7f2ed;border-radius:9px;font-size:12.5px;line-height:1.55}
.finding details{border-top:1px dashed var(--line);margin-top:13px;padding-top:11px}
summary{cursor:pointer;color:var(--teal);font-weight:600;font-size:13px}
.chain{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:7px}
.chain li{display:grid;grid-template-columns:76px 1fr;gap:9px;align-items:start;font-size:12px}
.chain .role{font:700 10px "Cascadia Code",Consolas,monospace;text-transform:uppercase;
background:#eee9dc;padding:3px 6px;border-radius:5px;text-align:center}
.chain code{overflow-wrap:anywhere}.chain .step{color:var(--muted);font-size:11px}
.note{font-size:12px;color:var(--muted);margin-top:12px}.empty{padding:30px;text-align:center;color:var(--muted)}
footer{margin-top:30px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:16px}
@media(max-width:900px){.stats{grid-template-columns:repeat(3,1fr)}.rule-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){.wrap{padding:20px 14px 40px}.stats{grid-template-columns:repeat(2,1fr)}
.rule-grid{grid-template-columns:1fr}.control{width:100%}input{min-width:0;width:100%}.visible{margin-left:0}}
@media print{body:before{display:none}.wrap{max-width:none;padding:0}.filters{display:none}
.panel,.finding{box-shadow:none;break-inside:avoid}.finding details{display:block}}
"""

_JS = r"""
(function(){
  const sev=document.getElementById('severity');
  const rule=document.getElementById('rule');
  const search=document.getElementById('search');
  const cards=Array.from(document.querySelectorAll('.finding'));
  const shown=document.getElementById('shown');
  function apply(){
    const s=sev.value, r=rule.value, q=search.value.trim().toLowerCase();
    let n=0;
    for(const card of cards){
      const ok=(!s||card.dataset.severity===s)&&(!r||card.dataset.rule===r)&&
        (!q||card.dataset.search.includes(q));
      card.hidden=!ok; if(ok)n++;
    }
    shown.textContent=n+' / '+cards.length+' 条';
    const empty=document.getElementById('empty');
    if(empty) empty.hidden=n!==0;
  }
  sev.addEventListener('change',apply); rule.addEventListener('change',apply);
  search.addEventListener('input',apply); apply();
})();
"""


def _search_text(finding: Finding) -> str:
    return " ".join(
        [
            finding.rule_id,
            finding.root_rule_id,
            finding.category,
            finding.severity,
            finding.message,
            finding.path,
            finding.function,
            finding.target,
            finding.snippet,
            *[item.target + " " + item.function for item in finding.evidence],
        ]
    ).lower()


def _finding_html(finding: Finding) -> str:
    severity_label = SEVERITY_LABELS.get(finding.severity, finding.severity)
    kind = "直接调用" if finding.direct else f"经同步辅助函数 · 根因 {finding.root_rule_id}"
    fix = "可自动修复" if finding.fixable else "需人工修复"
    badges = [
        f'<span class="badge {_e(finding.severity)}">{_e(severity_label)}危</span>',
        f'<span class="badge id">{_e(finding.rule_id)}</span>',
        f'<span class="badge">{_e(CATEGORY_LABELS.get(finding.category, finding.category))}</span>',
        f'<span class="badge">{_e(kind)}</span>',
        f'<span class="badge {"fix" if finding.fixable else ""}">{fix}</span>',
    ]
    if finding.is_test:
        badges.append('<span class="badge">测试代码</span>')
    evidence_items = []
    for item in finding.evidence:
        role = {"sink": "阻塞点", "helper-call": "辅助调用"}.get(item.role, item.role)
        evidence_items.append(
            "<li>"
            f'<span class="role">{_e(role)}</span>'
            f"<span><code>{_e(item.function)} → {_e(item.target)}()</code>"
            f'<span class="step"> · 第 {item.line} 行 · {_e(item.rule_id)}</span>'
            f'<br><code class="step">{_e(item.snippet)}</code></span>'
            "</li>"
        )
    evidence = ""
    if len(finding.evidence) > 1:
        evidence = (
            f"<details><summary>查看证据链（{len(finding.evidence)} 跳）</summary>"
            f'<ol class="chain">{"".join(evidence_items)}</ol>'
            f'<p class="note">根因规则 {_e(finding.root_rule_id)}；'
            f"置信度 {_e(finding.confidence)}；指纹 {_e(finding.fingerprint)}。</p></details>"
        )
    else:
        evidence = (
            f"<details><summary>查看调用位置与指纹</summary>"
            f'<ol class="chain">{"".join(evidence_items)}</ol>'
            f'<p class="note">置信度 {_e(finding.confidence)}；指纹 {_e(finding.fingerprint)}。</p>'
            "</details>"
        )
    location = f"{finding.path}:{finding.line}:{finding.column + 1}"
    return (
        f'<article class="finding sev-{_e(finding.severity)}" '
        f'data-severity="{_e(finding.severity)}" data-rule="{_e(finding.rule_id)}" '
        f'data-search="{_e(_search_text(finding))}">'
        '<div class="finding-top">'
        f'<div class="badges">{"".join(badges)}</div>'
        f'<h3><a href="#f-{_e(finding.fingerprint)}">{_e(finding.message)}</a></h3>'
        f'<p class="msg">触发 API：<code>{_e(finding.target)}()</code> · '
        f"async 函数：<code>{_e(finding.function)}</code></p>"
        f'<div class="loc" id="f-{_e(finding.fingerprint)}">{_e(location)}</div>'
        f'<pre class="code">{_e(finding.snippet)}</pre>'
        f"{evidence}</div></article>"
    )


def to_html(
    report: ScanReport,
    *,
    title: str = "AsyncBlock 审计报告",
    subtitle: str = "静态识别 async 路径上的同步阻塞调用",
) -> str:
    """Return a self-contained HTML report (no external CSS, JS or fonts)."""

    summary = report.summary()
    by_rule = summary["by_rule"]
    used_rules = [rule for rule in RULES.values() if rule.id in by_rule]
    rule_cards = []
    for rule in used_rules:
        rule_cards.append(
            '<div class="rule">'
            f'<span class="count">{by_rule[rule.id]}</span>'
            f'<span class="rid">{_e(rule.id)}</span>'
            f"<strong>{_e(rule.title)}</strong>"
            f"<p>{_e(rule.description)}</p>"
            "</div>"
        )
    if not rule_cards:
        rule_cards.append('<p class="note">本次没有命中规则。</p>')
    options = "".join(
        f'<option value="{_e(rule.id)}">{_e(rule.id)} · {_e(rule.title)}（{by_rule[rule.id]}）</option>'
        for rule in used_rules
    )
    cards = "".join(_finding_html(finding) for finding in report.findings)
    parse_note = ""
    if report.parse_errors:
        items = "".join(
            f"<li><code>{_e(error.path)}</code>：{_e(error.message.splitlines()[0] if error.message else 'invalid syntax')}</li>"
            for error in report.parse_errors
        )
        parse_note = (
            '<section class="panel"><h2>未能解析的文件</h2>'
            f"<ul>{items}</ul>"
            '<p class="note">这些文件未参与审计；不要把“未发现”误解为“没有阻塞”。</p></section>'
        )
    severity = summary["by_severity"]
    empty = '<div class="empty" id="empty" hidden>没有符合当前筛选条件的发现。</div>'
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)}</title><style>{_CSS}</style></head>
<body><main class="wrap">
<header class="hero">
  <div class="eyebrow">AsyncBlock / event-loop blocking audit / v{_e(__version__)}</div>
  <h1>{_e(title)}</h1>
  <p class="lead">{_e(subtitle)}。范围感知的 LibCST 分析器追踪导入别名、async 作用域与同文件同步辅助函数，
  只把有证据的调用路径交给审阅者。</p>
  <div class="hero-meta"><span>范围：{summary["files_scanned"]} 个 Python 文件</span>
  <span>跳过：{summary["files_skipped"]} 个（测试/排除/默认忽略）</span>
  <span>解析失败：{summary["parse_errors"]} 个</span>
  <span>固定规则集：ASB001–ASB005</span></div>
</header>
<section class="stats" aria-label="审计摘要">
  <div class="stat high"><b>{severity["high"]}</b><span>高严重度</span></div>
  <div class="stat medium"><b>{severity["medium"]}</b><span>中严重度</span></div>
  <div class="stat low"><b>{severity["low"]}</b><span>低严重度</span></div>
  <div class="stat"><b>{summary["fixable"]}</b><span>可生成自动修复</span></div>
  <div class="stat"><b>{summary["findings"]}</b><span>发现总数</span></div>
  <div class="stat"><b>{summary["files_scanned"]}</b><span>已扫描文件</span></div>
</section>
<section class="panel"><h2>规则分布</h2><div class="rule-grid">{"".join(rule_cards)}</div>
<p class="note">ASB004 打开文件只作为低严重度线索，不自动改写：小文件同步读取可能是合理的，
而把 open() 直接作为 asyncio.to_thread() 的参数仍然是同步调用。人工判断后再重构完整 I/O 操作。</p></section>
{parse_note}
<section class="panel" aria-label="发现列表">
  <h2>发现与证据链</h2>
  <div class="filters">
    <div class="control"><label for="severity">严重度</label><select id="severity"><option value="">全部</option>
    <option value="high">高</option><option value="medium">中</option><option value="low">低</option></select></div>
    <div class="control"><label for="rule">规则</label><select id="rule"><option value="">全部规则</option>{options}</select></div>
    <div class="control" style="flex:1"><label for="search">搜索</label><input id="search" type="search"
      placeholder="文件、函数、API、规则编号…"></div>
    <div class="visible" id="shown">{len(report.findings)} / {len(report.findings)} 条</div>
  </div>
  {cards}
  {empty}
  {('<p class="note">本次审计没有发现：这只说明扫描范围内未命中固定规则集，不代表运行时绝无阻塞。</p>' if not report.findings else "")}
</section>
<footer>AsyncBlock {_e(__version__)} · 此文件不加载网络资源，可直接归档或打印。自动修复需要人工审阅：
  asyncio.to_thread() 会改变线程与异常传播语义；CPU 密集任务不等同于 I/O 阻塞，需另行选择进程池或重构。</footer>
</main><script>{_JS}</script></body></html>
"""
