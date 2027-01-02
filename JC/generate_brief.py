#!/usr/local/bin/python3
"""
简报生成脚本 - 生成每日赛事预测/复盘简报HTML文件

用法:
    python3 generate_brief.py --date 2026-07-15 --type prediction
    python3 generate_brief.py --date 2026-07-14 --type review
    python3 generate_brief.py --date auto  # 自动生成今日简报
"""

import os
import sys
import json
import re
import argparse
import requests
import psycopg2
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple


def md(match):
    """安全提取match的metadata字典"""
    m = match.get('metadata') or {}
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except (json.JSONDecodeError, TypeError):
            m = {}
    return m

# 简报HTML模板
BRIEF_TEMPLATE = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <meta name="description" content="{description}">
    <meta name="keywords" content="AI预测,体彩预测,赛事分析,竞彩足球,竞彩篮球,{date}">
    <link rel="canonical" href="{canonical_url}">
    <meta property="og:title" content="{og_title}">
    <meta property="og:description" content="{og_description}">
    <meta property="og:type" content="article">
    <meta property="og:url" content="{og_url}">
    <meta property="article:published_time" content="{date}">
    <style>
        :root {{
            --bg-night: #0B1220;
            --bg-deep: #0F1A2E;
            --bg-elevated: #16243D;
            --turf: #10B981;
            --turf-soft: rgba(16,185,129,0.15);
            --gold: #F5C242;
            --gold-soft: rgba(245,194,66,0.12);
            --miss: #3F4A60;
            --text-primary: #E8EEF7;
            --text-secondary: #94A3B8;
            --divider: rgba(255,255,255,0.08);
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans SC", sans-serif;
            background: var(--bg-night);
            color: var(--text-primary);
            line-height: 1.6;
        }}
        a {{ color: inherit; }}
        .container {{ max-width: 900px; margin: 0 auto; padding: 0 20px; }}
        
        /* Navbar */
        .navbar {{
            background: rgba(11, 18, 32, 0.92);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid var(--divider);
            padding: 10px 0;
            position: sticky;
            top: 0;
            z-index: 50;
        }}
        .navbar .container {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }}
        .logo {{ font-size: 18px; font-weight: 800; color: var(--gold); text-decoration: none; }}
        .logo span {{ color: var(--text-primary); }}
        .nav-links {{ display: flex; gap: 2px; flex-wrap: wrap; }}
        .nav-links a {{
            padding: 5px 14px;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 500;
            color: var(--text-secondary);
            text-decoration: none;
            transition: all 0.2s;
        }}
        .nav-links a:hover {{ color: var(--text-primary); background: rgba(255,255,255,0.04); }}
        .nav-links a.active {{ color: var(--gold); background: var(--gold-soft); }}
        
        /* Back link */
        .back-link {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 8px 16px;
            margin: 16px 0;
            background: var(--bg-deep);
            border: 1px solid var(--divider);
            border-radius: 8px;
            text-decoration: none;
            color: var(--text-secondary);
            font-size: 13px;
            transition: all 0.2s;
        }}
        .back-link:hover {{
            border-color: var(--gold);
            color: var(--gold);
        }}
        
        /* Article header */
        .article-header {{
            text-align: center;
            padding: 32px 20px;
            background: linear-gradient(135deg, var(--bg-deep) 0%, var(--bg-elevated) 100%);
            border: 1px solid var(--divider);
            border-radius: 16px;
            margin-bottom: 24px;
        }}
        .article-header h1 {{
            font-size: 28px;
            font-weight: 900;
            margin-bottom: 8px;
            color: var(--gold);
        }}
        .article-header .meta {{
            font-size: 14px;
            color: var(--text-secondary);
        }}
        
        /* Commentary */
        .commentary {{
            background: var(--bg-deep);
            border: 1px solid var(--divider);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 24px;
        }}
        .commentary h2 {{
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 12px;
            color: var(--turf);
        }}
        .commentary p {{
            font-size: 14px;
            line-height: 1.8;
            color: var(--text-primary);
            white-space: pre-line;
        }}
        
        /* Matches section */
        .matches-section {{
            margin-bottom: 24px;
        }}
        .matches-section h2 {{
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 16px;
        }}
        
        /* Match card */
        .match-card {{
            background: var(--bg-deep);
            border: 1px solid var(--divider);
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
        }}
        .match-card .match-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
        }}
        .match-card .match-id {{
            font-size: 12px;
            color: var(--text-secondary);
            background: var(--bg-elevated);
            padding: 2px 8px;
            border-radius: 4px;
        }}
        .match-card .match-time {{
            font-size: 12px;
            color: var(--text-secondary);
        }}
        .match-card .teams {{
            font-size: 16px;
            font-weight: 700;
            margin-bottom: 12px;
        }}
        .match-card .odds {{
            display: flex;
            gap: 12px;
            font-size: 13px;
            color: var(--text-secondary);
            margin-bottom: 12px;
        }}
        .match-card .odds span {{
            background: var(--bg-elevated);
            padding: 4px 8px;
            border-radius: 4px;
        }}
        
        /* Predictions grid */
        .predictions-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
            gap: 8px;
        }}
        .prediction-item {{
            background: var(--bg-elevated);
            border: 1px solid var(--divider);
            border-radius: 8px;
            padding: 8px;
            font-size: 12px;
        }}
        .prediction-item .ai-name {{
            color: var(--gold);
            font-weight: 600;
            margin-bottom: 4px;
        }}
        .prediction-item .pred-value {{
            color: var(--text-primary);
        }}
        
        /* Footer */
        footer {{
            text-align: center;
            padding: 20px;
            border-top: 1px solid var(--divider);
            color: var(--text-secondary);
            font-size: 12px;
            margin-top: 24px;
        }}
        
        @media (max-width: 600px) {{
            .article-header h1 {{ font-size: 22px; }}
            .predictions-grid {{ grid-template-columns: repeat(2, 1fr); }}
        }}
    </style>
</head>
<body>
    <!-- Navbar -->
    <nav class="navbar">
        <div class="container">
            <a href="/" class="logo">AI实验室<span>·</span>体彩好伙伴</a>
            <div class="nav-links">
                <a href="/">首页</a>
                <a href="/brief.html" class="active">简报</a>
                <a href="/calculator.html">计算器</a>
                <a href="/ai-analysis.html">AI分析</a>
            </div>
        </div>
    </nav>
    
    <main class="container">
        <!-- Back link -->
        <a href="/brief.html" class="back-link">← 返回简报列表</a>
        
        <!-- Article header -->
        <div class="article-header">
            <h1>{title}</h1>
            <div class="meta">{date_str} {weekday} · {match_count}场赛事</div>
        </div>
        
        <!-- Commentary Section -->
        {commentary_section}
        
        <!-- Matches Section -->
        <section class="matches-section">
            <h2>📋 赛事详情</h2>
            {matches_html}
        </section>
    </main>
    
    <footer>
        <p>AI实验室 · 体彩好伙伴 | 数据仅供参考，购彩请理性</p>
    </footer>
</body>
</html>'''

WEEKDAY_MAP = {0: '周一', 1: '周二', 2: '周三', 3: '周四', 4: '周五', 5: '周六', 6: '周日'}

AI_CONFIGS = {
    'AI-DeepSeek': {'display': 'DeepSeek'},
    'AI-MiniMax': {'display': 'MiniMax'},
    'AI-豆包': {'display': '豆包'},
    'AI-智谱清言': {'display': '智谱清言'},
    'AI-文心': {'display': '文心'},
    'AI-混元': {'display': '混元'},
    'AI-扣子': {'display': '扣子'},
}


def get_db_connection():
    """获取数据库连接"""
    url = os.environ.get('DATABASE_URL', '')
    if not url:
        raise ValueError("DATABASE_URL not set")
    return psycopg2.connect(url)


def fetch_matches_by_date(conn, date_str: str, sport_type: str = 'football') -> List[Dict]:
    """获取指定日期的比赛"""
    with conn.cursor() as cur:
        cur.execute('''
            SELECT id, home_team, away_team, sport_type, metadata
            FROM matches
            WHERE (metadata->>'match_date') = %s AND sport_type = %s
            ORDER BY metadata->>'match_time'
        ''', (date_str, sport_type))
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def fetch_predictions_for_matches(conn, match_ids: List[str]) -> List[Dict]:
    """获取指定比赛的预测"""
    if not match_ids:
        return []
    with conn.cursor() as cur:
        cur.execute('''
            SELECT match_id, ai_name, spf, handicap_spf, score, goals, half_full,
                   win_loss, handicap_win_loss, total_points, score_diff_range, half_win_loss, analysis
            FROM predictions
            WHERE match_id = ANY(%s)
            ORDER BY match_id, ai_name
        ''', (match_ids,))
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


# ============ 同对阵去重（展示层，不改数据库） ============
# 背景：CT(传统彩)与竞彩对同一赛事各存一条记录（编号不同，CT 侧 match_time 常为 00:00 占位），
# 导致简报场次虚高，且"竞彩无预测而 CT 有预测"的场次被误报为"暂无AI预测"。
# 此处仅对简报展示做去重：同一日期内、归一化后同主客对阵只保留一条。
TEAM_ALIAS = {
    # 键为数据源常见简写，值为归一后的代表名（仅用于去重键，不改变展示文本）
    '曼城': '曼彻斯特城',
    '曼联': '曼彻斯特联',
    '热刺': '托特纳姆热刺',
    '米堡': '米德尔斯堡',
    '谢菲联': '谢菲尔德联',
    '女王巡游': '女王公园巡游者',
    '女王公园': '女王公园巡游者',
    '伊普斯': '伊普斯维奇',
    '布伦特': '布伦特福德',
    '纽卡斯尔': '纽卡斯尔联',
    '狼队': '伍尔弗汉普顿',
    '西布朗': '西布罗姆维奇',
    '诺丁汉森林': '诺丁汉',
    '维拉': '阿斯顿维拉',
    '墨胜利': '墨尔本胜利',
    '墨尔本胜利': '墨尔本胜利',
    '阿德莱德': '阿德莱德联',
    '中央海岸': '中央海岸水手',
    '西悉尼': '西悉尼流浪者',
}

_JINGCAI_ID_RE = re.compile(r'^\d{8}_')


def _norm_team(name: str) -> str:
    """队名归一（仅用于去重比较）：别名映射 + 词干包含兜底"""
    n = (name or '').strip()
    if not n:
        return ''
    n = TEAM_ALIAS.get(n, n)
    return n


def _same_team(a: str, b: str) -> bool:
    """判断两个队名是否指向同一球队（别名/词干包含）"""
    a, b = (a or '').strip(), (b or '').strip()
    if not a or not b:
        return False
    if a == b:
        return True
    na, nb = _norm_team(a), _norm_team(b)
    if na == nb:
        return True
    short, long_ = (na, nb) if len(na) <= len(nb) else (nb, na)
    # 词干包含：短名(>=2字)是长名的前缀/后缀，如 纽卡斯尔/纽卡斯尔联、伊普斯/伊普斯维奇、
    # 热刺/托特纳姆热刺(经别名)、诺丁汉/诺丁汉森林
    if len(short) >= 2 and (long_.startswith(short) or long_.endswith(short)):
        return True
    return False


def _keep_score(match: Dict, pred_match_ids: set):
    """保留优先级打分（元组字典序比较）：有AI预测 > 竞彩编号 > 真实开赛时间
    - 双方都有预测 -> 竞彩胜（避免同一 AI 对同一场给出两个不同结论）
    - 竞彩无预测而 CT 有预测 -> CT 胜（保留有预测的一条）
    - 都无预测 -> 竞彩胜（竞彩记录带真实开赛时间）"""
    has_pred = match.get('id') in pred_match_ids
    is_jingcai = bool(_JINGCAI_ID_RE.match(str(match.get('id') or '')))
    match_time = str(md(match).get('match_time') or '')
    real_time = bool(match_time) and not match_time.endswith(' 00:00')
    return (has_pred, is_jingcai, real_time)


def dedup_matches(matches: List[Dict], pred_match_ids: set) -> Tuple[List[Dict], List[Tuple[str, str]]]:
    """同对阵展示层去重：返回 (保留的matches, 合并明细[(kept_id, dropped_id)])
    同组内取 _keep_score 最高的一条作为保留记录；同一场比赛的其他编号记录仅从展示中合并，不改数据库。"""
    groups: List[Dict] = []  # 每组: {'rep': 保留记录, 'members': [全部成员]}
    for m in matches:
        h, a = m.get('home_team') or '', m.get('away_team') or ''
        target = None
        for g in groups:
            rep = g['rep']
            if _same_team(h, rep.get('home_team') or '') and _same_team(a, rep.get('away_team') or ''):
                target = g
                break
        if target is None:
            groups.append({'rep': m, 'members': [m]})
            continue
        target['members'].append(m)
        if _keep_score(m, pred_match_ids) > _keep_score(target['rep'], pred_match_ids):
            target['rep'] = m
    kept = [g['rep'] for g in groups]
    # 按真实开赛时间排序（占位 00:00 的 CT 记录自然排前，真实时间场次按时间顺序展示）
    kept.sort(key=lambda x: str(md(x).get('match_time') or ''))
    dropped = [(g['rep']['id'], m['id']) for g in groups for m in g['members'] if m['id'] != g['rep']['id']]
    return kept, dropped


def generate_commentary(matches: List[Dict], predictions: List[Dict], brief_type: str, sport_type: str = 'football') -> str:
    """生成简报评论（跳过AI API，直接使用备用评论）"""
    # 构建比赛和预测摘要
    match_summary = []
    for m in matches:
        preds = [p for p in predictions if p['match_id'] == m['id']]
        metadata = md(m)
        odds = metadata.get('odds', {}) or {}
        spf = odds.get('spf', {}) or {}
        teams = f"{m.get('home_team', '')} vs {m.get('away_team', '')}"
        match_summary.append({
            'id': m['id'],
            'teams': teams,
            'time': str(metadata.get('match_time', '')),
            'odds': f"胜{spf.get('win') or '暂无'}/平{spf.get('draw') or '暂无'}/负{spf.get('lose') or '暂无'}",
            'predictions': [{'ai': p['ai_name'], 'spf': p.get('spf', ''), 'handicap': p.get('handicap_spf', '')} for p in preds]
        })
    
    # 直接使用备用评论，跳过AI API调用
    return generate_fallback_commentary(match_summary, brief_type, sport_type)


def generate_fallback_commentary(match_summary: List[Dict], brief_type: str, sport_type: str = 'football') -> str:
    """生成备用评论（当AI API不可用时）——口径与真实数据严格一致"""
    match_count = len(match_summary)
    covered = [m for m in match_summary if m['predictions']]
    uncovered = [m for m in match_summary if not m['predictions']]
    ai_names = sorted(set(p['ai'] for m in covered for p in m['predictions']))
    ai_count = len(ai_names)
    ai_label = "、".join(ai_names) if ai_names else "无"
    uncovered_note = ""
    if uncovered:
        # 列举全部无预测场次，与 len(uncovered) 数字严格一致（此前 [:5] 截断导致"另有N场"只列 5 场）
        names = "、".join(m['teams'] for m in uncovered)
        uncovered_note = f"另有{len(uncovered)}场暂无AI预测（{names}），本简报对其保留空白，不作猜测。\n\n"

    sport_word = '篮球' if sport_type == 'basketball' else '足球'

    if brief_type == "prediction":
        return f"""今日共有{match_count}场赛事进入预测视野，其中{len(covered)}场由{ai_count}个AI（{ai_label}）给出了各自的判断。

{uncovered_note}从预测分布来看，AI们在部分场次上形成了共识，但在关键场次上仍存在分歧。这种分歧往往源于对伤停信息、近期状态和赔率走势的不同解读。

值得关注的几点：
1. 赔率与市场态度的关联
2. AI预测的一致性程度
3. 关键场次的分歧分析

今日金句：数据是理性的，但{sport_word}从来不只是理性的游戏。"""
    else:
        return f"""今日{match_count}场赛事已尘埃落定，其中{len(covered)}场有{ai_count}个AI（{ai_label}）的预测记录可供复盘。

{uncovered_note}从整体来看，AI们在高共识场次上表现稳定，但在分歧场次上的预测准确率则参差不齐。这也印证了一个规律：当AI意见高度一致时，往往意味着比赛走势相对明朗；而当分歧加大时，冷门的可能性也在增加。

今日金句：预测的价值不在于每次都准，而在于长期的大数定律。"""


def render_match_card(match: Dict, predictions: List[Dict], sport_type: str = 'football') -> str:
    """渲染单场比赛卡片"""
    match_preds = [p for p in predictions if p['match_id'] == match['id']]
    metadata = md(match)
    odds = metadata.get('odds', {}) or {}
    spf = odds.get('spf', {}) or {}
    teams = f"{match.get('home_team', '')} vs {match.get('away_team', '')}"
    
    # 赔率显示
    odds_html = ""
    if spf.get('win'):
        odds_html = f'''
        <div class="odds">
            <span>胜 {spf.get('win', '-')}</span>
            <span>平 {spf.get('draw', '-')}</span>
            <span>负 {spf.get('lose', '-')}</span>
        </div>'''
    
    # 预测网格
    preds_html = ""
    if match_preds:
        pred_items = []
        for p in match_preds:
            ai_display = AI_CONFIGS.get(p['ai_name'], {}).get('display', p['ai_name'].replace('AI-', ''))
            if sport_type == 'basketball':
                # 篮球维度：胜负为主值，让分/大小分/分差作补充说明（仅展示既有预测，不作推断）
                value = p.get('win_loss') or '-'
                sub_bits = []
                if p.get('handicap_win_loss'):
                    sub_bits.append(f"让分 {p['handicap_win_loss']}")
                if p.get('total_points'):
                    sub_bits.append(f"大小分 {p['total_points']}")
                if p.get('score_diff_range'):
                    sub_bits.append(f"分差 {p['score_diff_range']}")
                sub_html = ('<div style="font-size:12px;color:var(--text-secondary);margin-top:4px;'
                            'line-height:1.45;">' + " · ".join(sub_bits) + '</div>') if sub_bits else ''
                pred_items.append(f'''
            <div class="prediction-item">
                <div class="ai-name">{ai_display}</div>
                <div class="pred-value">{value}</div>
                {sub_html}
            </div>''')
            else:
                pred_items.append(f'''
            <div class="prediction-item">
                <div class="ai-name">{ai_display}</div>
                <div class="pred-value">{p.get('spf', '-')}</div>
            </div>''')
        preds_html = f'<div class="predictions-grid">{"".join(pred_items)}</div>'
    else:
        preds_html = '<div style="font-size:12px;color:var(--text-secondary);background:var(--bg-elevated);border:1px dashed var(--divider);border-radius:8px;padding:8px;">暂无AI预测</div>'

    # 时间展示：00:00 为占位值（CT 等尚未公布开赛时间的场次），显示"时间待定"，不猜测不补值
    match_time_raw = str(metadata.get('match_time', ''))
    if match_time_raw == '00:00' or match_time_raw.endswith(' 00:00'):
        time_display = '时间待定'
    else:
        time_display = match_time_raw[:16]

    return f'''
    <div class="match-card">
        <div class="match-header">
            <span class="match-id">{match['id']}</span>
            <span class="match-time">{time_display}</span>
        </div>
        <div class="teams">{teams}</div>
        {odds_html}
        {preds_html}
    </div>'''


def generate_brief_html(date_str: str, brief_type: str, matches: List[Dict], predictions: List[Dict], sport_type: str = 'football') -> str:
    """生成简报HTML"""
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    weekday = WEEKDAY_MAP[dt.weekday()]
    if sport_type == 'basketball':
        type_suffix = "篮球赛事预测" if brief_type == "prediction" else "篮球赛后复盘"
    else:
        type_suffix = "赛事预测" if brief_type == "prediction" else "赛后复盘"
    title = f"{dt.year}年{dt.month}月{dt.day}日 {weekday} {type_suffix}"
    
    # 生成评论
    commentary = generate_commentary(matches, predictions, brief_type)
    commentary_section = f'''
    <section class="commentary">
        <h2>{"📊 预测总论" if brief_type == "prediction" else "🏆 复盘总结"}</h2>
        <p>{commentary}</p>
    </section>'''
    
    # 生成比赛卡片
    matches_html = "\n".join(render_match_card(m, predictions, sport_type) for m in matches)
    
    # 填充模板
    html = BRIEF_TEMPLATE.format(
        title=title,
        description=commentary[:150] + "..." if len(commentary) > 150 else commentary,
        date=date_str,
        date_str=f"{dt.year}年{dt.month}月{dt.day}日",
        weekday=weekday,
        match_count=len(matches),
        canonical_url=f"https://zhulang.coze.site/brief-{date_str}.html",
        og_title=title,
        og_description=commentary[:150] + "..." if len(commentary) > 150 else commentary,
        og_url=f"https://zhulang.coze.site/brief-{date_str}.html",
        commentary_section=commentary_section,
        matches_html=matches_html
    )
    
    return html


def save_brief_to_db(conn, date_str: str, brief_type: str, matches: List[Dict], commentary: str, content_html: str = '', sport_type: str = 'football'):
    """保存简报到数据库"""
    brief_id = f"brief-{date_str}"
    match_ids = [m['id'] for m in matches]
    if sport_type == 'basketball':
        title_text = '篮球赛事预测' if brief_type == 'prediction' else '篮球赛后复盘'
    else:
        title_text = '赛事预测' if brief_type == 'prediction' else '赛后复盘'
    
    with conn.cursor() as cur:
        cur.execute('''
            INSERT INTO briefs (id, date, type, title, summary, match_ids, match_count, ai_analysis, sport_type, content_html)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                summary = EXCLUDED.summary,
                match_ids = EXCLUDED.match_ids,
                match_count = EXCLUDED.match_count,
                ai_analysis = EXCLUDED.ai_analysis,
                content_html = EXCLUDED.content_html
        ''', (
            brief_id,
            date_str,
            brief_type,
            f"{date_str} {title_text}",
            commentary,
            json.dumps(match_ids),
            len(matches),
            json.dumps({'generated_at': datetime.now().isoformat()}),
            sport_type,
            content_html
        ))
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description='生成赛事简报')
    parser.add_argument('--date', default='auto', help='日期 (YYYY-MM-DD) 或 auto')
    parser.add_argument('--type', choices=['prediction', 'review'], default='prediction', help='简报类型')
    parser.add_argument('--output', default='html', choices=['html', 'db', 'both'], help='输出方式')
    parser.add_argument('--sport', choices=['football', 'basketball'], default='football', help='运动类型（默认 football，与历史口径一致）')
    args = parser.parse_args()
    
    # 确定日期
    if args.date == 'auto':
        # 北京时间（UTC+8）计算"今天"，避免容器 UTC 时区导致跨日错位
        date_str = (datetime.utcnow() + timedelta(hours=8)).strftime('%Y-%m-%d')
    else:
        date_str = args.date
    
    print(f"生成简报: {date_str} ({args.type})")
    
    # 连接数据库
    conn = get_db_connection()
    
    try:
        # 获取比赛数据
        matches = fetch_matches_by_date(conn, date_str, args.sport)
        if not matches:
            # 回退：找最近一个有比赛的日期（<= 目标日期），避免静默空转
            with conn.cursor() as cur:
                cur.execute('''
                    SELECT metadata->>'match_date' AS d
                    FROM matches
                    WHERE sport_type = %s AND metadata->>'match_date' IS NOT NULL
                      AND metadata->>'match_date' <= %s
                    GROUP BY 1 ORDER BY 1 DESC LIMIT 1
                ''', (args.sport, date_str))
                row = cur.fetchone()
            if row and row[0] and row[0] != date_str:
                print(f"提示: {date_str} 无{args.sport}比赛数据，回退到最近有比赛的日期 {row[0]}")
                date_str = row[0]
                matches = fetch_matches_by_date(conn, date_str, args.sport)
        if not matches:
            print(f"错误: {date_str} 及最近日期均无比赛数据，未生成简报")
            sys.exit(1)
        
        match_ids = [m['id'] for m in matches]
        print(f"取数 {len(matches)} 场比赛（含各数据源编号）")

        # 获取全量预测（含所有编号记录），供去重优先级判定
        predictions_all = fetch_predictions_for_matches(conn, match_ids)
        pred_match_ids = {p['match_id'] for p in predictions_all}

        # 同对阵去重（展示层）：CT 与竞彩双源同赛只保留一条，优先保留有预测/竞彩编号/真实开赛时间的记录
        matches, merged_pairs = dedup_matches(matches, pred_match_ids)
        merged_ids = {did for _, did in merged_pairs}
        if merged_pairs:
            print(f"同对阵去重: {len(match_ids)} -> {len(matches)} 场，合并 {len(merged_pairs)} 条:")
            for kept_id, dropped_id in merged_pairs:
                print(f"  - {dropped_id} 并入 {kept_id}")
        else:
            print(f"同对阵去重: 无重复（{len(matches)} 场）")

        match_ids = [m['id'] for m in matches]
        predictions = [p for p in predictions_all if p['match_id'] not in merged_ids]
        print(f"去重后 {len(matches)} 场比赛，{len(predictions)} 条预测")

        # 生成HTML
        html = generate_brief_html(date_str, args.type, matches, predictions, args.sport)
        
        # 输出（HTML写入项目根目录与DB双保险；写根目录失败时降级 /tmp）
        if args.output in ['html', 'both']:
            filename = f"brief-{date_str}.html"
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            filepath = os.path.join(project_root, filename)
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(html)
                print(f"HTML已保存: {filepath}")
            except Exception as e:
                print(f"⚠️ 项目根目录写入失败({e})，降级写入 /tmp")
                filepath = os.path.join('/tmp', filename)
                try:
                    with open(filepath, 'w', encoding='utf-8') as f:
                        f.write(html)
                    print(f"HTML已保存: {filepath}")
                except Exception as e2:
                    print(f"⚠️ HTML文件保存失败(不阻断，已存数据库): {e2}")
        
        if args.output in ['db', 'both']:
            commentary = generate_commentary(matches, predictions, args.type, args.sport)
            save_brief_to_db(conn, date_str, args.type, matches, commentary, content_html=html, sport_type=args.sport)
            print(f"简报已保存到数据库(含content_html {len(html)}字符)")
        
        print("简报生成完成!")
        
    finally:
        conn.close()


if __name__ == '__main__':
    main()
