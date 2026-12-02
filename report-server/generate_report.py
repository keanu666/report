#!/usr/bin/env python3
"""
AI 销售分析报告生成器
从 CSV 数据生成 HTML 报告

⚠️ 铁律：方向信息只出现一次！
- 有方向词（降至/增至/增长/下降/提升）→ 后面跟 yoy_num（+X%/-X%）
- 没有方向词 → 用 yoy_signed（增长X%/下降X%）
- 禁止出现："下降-15%"、"增长+8%"、"客数--35%" 等重复表达
"""

import sys, os, csv, re
from collections import defaultdict
from datetime import datetime

CSV_TO_COL = {
    '月份': 'A', '大区': 'B', '片区合伙人': 'C', '省份': 'D',
    '门店编码': 'E', '门店名称': 'F', '会员类型': 'G', '商品类型': 'H',
    '大类': 'I', '品类': 'J', '系列': 'K', '商品编码': 'L',
    '商品名称': 'M', '订单ID': 'N', '顾客ID': 'O', '支数': 'P',
    '公司零售额': 'Q',
    '订单id': 'N', '顾客id': 'O', '购买单数': 'N', '购买客数': 'O',
    '购买支数': 'P', '购买金额': 'Q'
}
DATA_DIR = "/home/chando/.openclaw/workspace/report-server/data"
OUTPUT_DIR = "/home/chando/.openclaw/workspace/report-server/pages"


# ===== 工具函数 =====

def fmt_w(v): return f"{v/10000:,.2f}万"
def fmt_n(n): return f"{n/10000:,.1f}万" if n>=10000 else f"{n:,.0f}"
def price(s): return s['amt']/s['ord'] if s['ord']>0 else 0
def items(s): return s['unt']/s['ord'] if s['ord']>0 else 0

def yoy(c, p):
    if p == 0: return None
    return (c - p) / p * 100


# ===== 铁律函数 =====

def yoy_signed(p):
    if p is None: return '—'
    if p > 0: return f'增长{p:.1f}%'
    if p < 0: return f'下降{abs(p):.1f}%'
    return '持平'


def yoy_num(p):
    if p is None: return '—'
    if p > 0: return f'+{p:.1f}%'
    return f'{p:.1f}%'


def yoy_tag(p):
    if p is None: return '—'
    if p > 0: return f'<span class="up">+{p:.1f}%</span>'
    if p < 0: return f'<span class="down">{p:.1f}%</span>'
    return '<span class="flat">0.0%</span>'


def safe_change_desc(before, after, label='数值'):
    if before == after:
        return f'{label}为 {fmt_n(after)}'
    if after > before:
        return f'{label}从 {fmt_n(before)} 增至 {fmt_n(after)}'
    else:
        return f'{label}从 {fmt_n(before)} 降至 {fmt_n(after)}'


def safe_price_desc(before, after):
    if before == after:
        return f'客单价为 {before:.0f}元'
    if after > before:
        return f'客单价从 {before:.0f}元 提升至 {after:.0f}元'
    else:
        return f'客单价从 {before:.0f}元 降至 {after:.0f}元'


# ===== 报告质量检查器 =====

def validate_report(html):
    errors = []
    bad_patterns = [
        (r'下降\d+[^（）]*下降\d+', '方向词重复：下降+下降'),
        (r'增长\d+[^（）]*增长\d+', '方向词重复：增长+增长'),
        (r'减少[^（）]*下降\d+', '方向词重复：减少+下降'),
        (r'提升[^（）]*增长\d+', '方向词重复：提升+增长'),
        (r'客数--', '双负号'),
        (r'下降.*客单价下降.*客单价下降', '客单价三重下降'),
    ]
    text = re.sub(r'<[^>]+>', ' ', html)
    for pattern, msg in bad_patterns:
        if re.search(pattern, text):
            errors.append(f'❌ {msg}')
    return errors


def parse_csv(path):
    data = []
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        is_new_format = '订单ID' in headers or '订单id' in headers
        for row in reader:
            d = {ec: row.get(cc, '') for cc, ec in CSV_TO_COL.items()}
            if is_new_format:
                d['order_id'] = row.get('订单ID', row.get('订单id', ''))
                d['customer_id'] = row.get('顾客ID', row.get('顾客id', ''))
                try: d['amt'] = float(row.get('公司零售额', '0') or '0')
                except: d['amt'] = 0
                d['ord'] = 1.0
                d['cus'] = 1.0
                try: d['unt'] = float(row.get('支数', '0') or '0')
                except: d['unt'] = 0
            else:
                for fld, col in [('amt','Q'),('ord','N'),('cus','O'),('unt','P')]:
                    try: d[fld] = float(d.get(col, '0') or '0')
                    except: d[fld] = 0
                d['order_id'] = ''
                d['customer_id'] = ''
            data.append(d)
    return data


def aggregate(rows):
    collections = defaultdict(lambda: {'orders': set(), 'customers': set(), 'amt': 0.0, 'unt': 0.0})
    for d in rows:
        a = d.get('amt', 0)
        u = d.get('unt', 0)
        oid = d.get('order_id', '')
        cid = d.get('customer_id', '')
        dims = {
            'regions': d.get('B',''),
            'partners': d.get('C',''),
            'members': d.get('G',''),
            'categories': d.get('I',''),
            'series': d.get('K',''),
            'products': d.get('M',''),
            'provinces': d.get('D',''),
        }
        for dim, key in dims.items():
            k = key or '未分类'
            dim_key = f"{dim}:{k}"
            if oid: collections[dim_key]['orders'].add(oid)
            if cid: collections[dim_key]['customers'].add(cid)
            collections[dim_key]['amt'] += a
            collections[dim_key]['unt'] += u
        region = d.get('B','') or '未分类'
        prov = d.get('D','') or '未分类'
        member = d.get('G','') or '未分类'
        cat = d.get('I','') or '未分类'
        partner = d.get('C','') or '未分类'
        for ckey in [f"rp:{region}:{prov}", f"rm:{region}:{member}",
                      f"rc:{region}:{cat}", f"mc:{member}:{cat}",
                      f"rpt:{region}:{partner}"]:
            if oid: collections[ckey]['orders'].add(oid)
            if cid: collections[ckey]['customers'].add(cid)
            collections[ckey]['amt'] += a
            collections[ckey]['unt'] += u
    r = {'amt':0,'ord':0,'cus':0,'unt':0,
         'regions':{},'partners':{},'members':{},'categories':{},
         'series':{},'products':{},'provinces':{},
         'region_province':{},'region_member':{},'region_category':{},
         'member_category':{},'region_partner':{},
    }
    for dim_key, vals in collections.items():
        if ':' not in dim_key: continue
        parts = dim_key.split(':', 1)
        dim = parts[0]
        name = parts[1] if len(parts) > 1 else ''
        stats = {
            'amt': vals['amt'],
            'ord': len(vals['orders']),
            'cus': len(vals['customers']),
            'unt': vals['unt']
        }
        if dim == 'regions': r['regions'][name] = stats
        elif dim == 'partners': r['partners'][name] = stats
        elif dim == 'members': r['members'][name] = stats
        elif dim == 'categories': r['categories'][name] = stats
        elif dim == 'series': r['series'][name] = stats
        elif dim == 'products': r['products'][name] = stats
        elif dim == 'provinces': r['provinces'][name] = stats
        elif dim == 'rp':
            region, prov = name.split(':', 1)
            if region not in r['region_province']: r['region_province'][region] = {}
            r['region_province'][region][prov] = stats
        elif dim == 'rm':
            region, member = name.split(':', 1)
            if region not in r['region_member']: r['region_member'][region] = {}
            r['region_member'][region][member] = stats
        elif dim == 'rc':
            region, cat = name.split(':', 1)
            if region not in r['region_category']: r['region_category'][region] = {}
            r['region_category'][region][cat] = stats
        elif dim == 'mc':
            member, cat = name.split(':', 1)
            if member not in r['member_category']: r['member_category'][member] = {}
            r['member_category'][member][cat] = stats
        elif dim == 'rpt':
            region, partner = name.split(':', 1)
            if region not in r['region_partner']: r['region_partner'][region] = {}
            r['region_partner'][region][partner] = stats
    r['amt'] = sum(v['amt'] for v in r['regions'].values())
    r['ord'] = sum(v['ord'] for v in r['regions'].values())
    r['cus'] = sum(v['cus'] for v in r['regions'].values())
    r['unt'] = sum(v['unt'] for v in r['regions'].values())
    return r


def compute_stats(data):
    by_m = defaultdict(list)
    for d in data:
        m = d.get('A','')
        if m: by_m[m].append(d)
    months = sorted(by_m.keys())
    cur_m, prev_m = months[-1], (months[-2] if len(months)>=2 else None)
    cur = aggregate(by_m[cur_m])
    prev = aggregate(by_m[prev_m]) if prev_m else None
    return {
        'cur_m':cur_m, 'prev_m':prev_m or '',
        'cur':cur, 'prev':prev,
        'rows':len(by_m[cur_m]),
        'amt':cur['amt'],'ord':cur['ord'],'cus':cur['cus'],'unt':cur['unt'],
        'price':price(cur),'items':items(cur),
        'p_amt':prev['amt'] if prev else 0,
        'p_ord':prev['ord'] if prev else 0,
        'p_cus':prev['cus'] if prev else 0,
        'p_unt':prev['unt'] if prev else 0,
        'p_price':price(prev) if prev else 0,
        'p_items':items(prev) if prev else 0,
        'amt_yoy':yoy(cur['amt'],prev['amt'] if prev else 0),
        'ord_yoy':yoy(cur['ord'],prev['ord'] if prev else 0),
        'cus_yoy':yoy(cur['cus'],prev['cus'] if prev else 0),
        'price_yoy':yoy(price(cur),price(prev) if prev else 0),
        'items_yoy':yoy(items(cur),items(prev) if prev else 0),
        'store_count':len(set(d.get('F','') for d in by_m[cur_m] if d.get('F'))),
        'prod_count':len(cur['products']),
        'prov_count':len(cur['provinces']),
    }


def write_narrative(title, paragraphs):
    if not paragraphs: return ''
    html = f'<div class="narrative"><h3>{title}</h3>'
    for p in paragraphs:
        html += f'<p>{p}</p>'
    html += '</div>'
    return html


# ===== 01 大区 =====

def section_region(s):
    cur = s['cur']; prev = s['prev']
    regions = cur['regions']
    p_regions = prev['regions'] if prev else {}
    rp = cur['region_province']; prp = prev['region_province'] if prev else {}
    rc = cur['region_category']; prc = prev['region_category'] if prev else {}
    total = s['amt']

    p1, p2, p3, p4 = [], [], [], []

    # 当月表现
    p1.append(f'{s["cur_m"]}全国销售总额 <strong>{fmt_w(total)}</strong>，共 <strong>{fmt_n(s["ord"])}</strong> 单、<strong>{fmt_n(s["cus"])}</strong> 位顾客购买，客单价 <strong>{s["price"]:.0f}元</strong>，平均每单购买 <strong>{s["items"]:.2f}件</strong>商品。')

    region_rank = sorted(regions.items(), key=lambda x:x[1]['amt'], reverse=True)
    top3 = [(n, ss, ss['amt']/total*100) for n,ss in region_rank[:3]]
    p1.append(f'从大区格局来看，{"、".join([f"<strong>{n}</strong>（{sh:.1f}%）" for n,_,sh in top3])}位列前三，共同构成了销售的基本盘。')

    # 同比
    region_yoy_list = []
    for name, ss in regions.items():
        ps = p_regions.get(name, {'amt':0,'ord':0,'cus':0,'unt':0})
        yp = yoy(ss['amt'], ps['amt'])
        region_yoy_list.append((name, ss, ps, yp))

    growth_regions = [(n,ss,ps,yp) for n,ss,ps,yp in region_yoy_list if yp is not None and yp > 0]
    decline_regions = [(n,ss,ps,yp) for n,ss,ps,yp in region_yoy_list if yp is not None and yp < 0]
    growth_regions.sort(key=lambda x: x[3], reverse=True)
    decline_regions.sort(key=lambda x: x[3])

    # 增长大区
    if growth_regions:
        for name, ss, ps, yp in growth_regions[:2]:
            p2.append(f'<strong>{name}</strong>同比 <strong>{yoy_tag(yp)}</strong>（{fmt_w(ss["amt"])} vs {fmt_w(ps["amt"])}）。')

    # 下滑大区
    if decline_regions:
        for name, ss, ps, yp in decline_regions[:2]:
            p2.append(f'<strong>{name}</strong>同比 <strong>{yoy_tag(yp)}</strong>（{fmt_w(ss["amt"])} vs {fmt_w(ps["amt"])}）。')

    # 归因：下滑大区
    if decline_regions:
        for name, ss, ps, yp in decline_regions[:2]:
            p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）的原因拆解：')

            # 省份维度
            prov_cur = rp.get(name, {})
            prov_prev = prp.get(name, {})
            prov_delta = []
            for pn, pcs in prov_cur.items():
                pps = prov_prev.get(pn, {'amt':0})
                d = pcs['amt'] - pps['amt']
                prov_delta.append((pn, pcs, pps, d, yoy(pcs['amt'], pps['amt'])))
            prov_delta.sort(key=lambda x: x[3])
            worst_provs = [x for x in prov_delta if x[3] < 0][:2]
            if worst_provs:
                worst = worst_provs[0]
                p3[-1] += f'<strong>省份层面</strong>，<strong>{worst[0]}</strong>拖累最大（{fmt_w(abs(worst[3]))}，{yoy_num(worst[4])}）'
                if len(worst_provs) > 1:
                    p3[-1] += f'；<strong>{worst_provs[1][0]}</strong>也减少 {fmt_w(abs(worst_provs[1][3]))}（{yoy_num(worst_provs[1][4])}）'
                p3[-1] += '。'

            # 品类维度
            cat_cur = rc.get(name, {})
            cat_prev = prc.get(name, {})
            cat_delta = []
            for cn, ccs in cat_cur.items():
                cps = cat_prev.get(cn, {'amt':0})
                d = ccs['amt'] - cps['amt']
                cat_delta.append((cn, ccs, cps, d, yoy(ccs['amt'], cps['amt'])))
            cat_delta.sort(key=lambda x: x[3])
            worst_cats = [x for x in cat_delta if x[3] < 0][:2]
            if worst_cats:
                wc = worst_cats[0]
                p3[-1] += f'<strong>品类层面</strong>，<strong>{wc[0]}</strong>减少 {fmt_w(abs(wc[3]))}（{yoy_num(wc[4])}）'
                if len(worst_cats) > 1:
                    p3[-1] += f'；<strong>{worst_cats[1][0]}</strong>减少 {fmt_w(abs(worst_cats[1][3]))}（{yoy_num(worst_cats[1][4])}）'
                p3[-1] += '。'

            # 客数/客单价变化
            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            if cus_y is not None:
                p3[-1] += safe_change_desc(ps['cus'], ss['cus'], '顾客数量')
                p3[-1] += f'（{yoy_num(cus_y)}）。'
            if pr_y is not None:
                p3[-1] += safe_price_desc(price(ps), price(ss))
                p3[-1] += f'（{yoy_num(pr_y)}）。'

    # 增长大区驱动因素
    if growth_regions:
        for name, ss, ps, yp in growth_regions[:1]:
            p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）的驱动因素：')
            prov_cur = rp.get(name, {}); prov_prev = prp.get(name, {})
            prov_growth = []
            for pn, pcs in prov_cur.items():
                pps = prov_prev.get(pn, {'amt':0})
                d = pcs['amt'] - pps['amt']
                if d > 0: prov_growth.append((pn, d))
            prov_growth.sort(key=lambda x: x[1], reverse=True)
            if prov_growth:
                p3[-1] += f'省份方面，<strong>{prov_growth[0][0]}</strong>贡献最大（+{fmt_w(prov_growth[0][1])}）'
                if len(prov_growth) > 1:
                    p3[-1] += f'，<strong>{prov_growth[1][0]}</strong>也贡献 +{fmt_w(prov_growth[1][1])}'
                p3[-1] += '。'

            cat_cur = rc.get(name, {}); cat_prev = prc.get(name, {})
            cat_growth = []
            for cn, ccs in cat_cur.items():
                cps = cat_prev.get(cn, {'amt':0})
                d = ccs['amt'] - cps['amt']
                if d > 0: cat_growth.append((cn, d))
            cat_growth.sort(key=lambda x: x[1], reverse=True)
            if cat_growth:
                p3[-1] += f'品类方面，<strong>{cat_growth[0][0]}</strong>是主力（+{fmt_w(cat_growth[0][1])}）'
                if len(cat_growth) > 1:
                    p3[-1] += f'，<strong>{cat_growth[1][0]}</strong>也贡献 +{fmt_w(cat_growth[1][1])}'
                p3[-1] += '。'

            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            if cus_y is not None and cus_y > 0:
                p3[-1] += f'客数{yoy_signed(cus_y)}，说明该区域顾客活跃度提升。'
            if pr_y is not None and pr_y > 0:
                p3[-1] += safe_price_desc(price(ps), price(ss))
                p3[-1] += f'（{yoy_num(pr_y)}）。'

    # 建议
    if decline_regions:
        for name, ss, ps, yp in decline_regions[:2]:
            cat_cur = rc.get(name, {}); cat_prev = prc.get(name, {})
            worst_cat = None
            for cn, ccs in cat_cur.items():
                cps = cat_prev.get(cn, {'amt':0})
                if ccs['amt'] < cps['amt']:
                    if worst_cat is None or (cps['amt']-ccs['amt']) > worst_cat[1]:
                        worst_cat = (cn, cps['amt']-ccs['amt'], yoy(ccs['amt'], cps['amt']))

            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))

            suggestions = []
            if cus_y is not None and cus_y < -10:
                suggestions.append(f'{name}客数{yoy_signed(cus_y)}，建议优先排查该区域核心门店的经营状况、BA人员变动，同时加大门店招新和会员唤醒活动')
            elif cus_y is not None and cus_y < 0:
                suggestions.append(f'{name}客数{yoy_signed(cus_y)}，建议加强该区域的会员运营，针对沉睡会员开展定向触达')

            if pr_y is not None and pr_y < -10:
                suggestions.append(f'{name}' + safe_price_desc(price(ps), price(ss)) + f'（{yoy_num(pr_y)}），建议推广套盒和组合装，提升连带率')

            if worst_cat:
                suggestions.append(f'{worst_cat[0]}品类减少 {fmt_w(abs(worst_cat[1]))}（{yoy_num(worst_cat[2])}），建议检查该品类核心SKU是否断货或缺乏新品，同时关注竞品动态')

            if suggestions:
                p4.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）：{"；".join(suggestions)}。')

    if growth_regions:
        for name, ss, ps, yp in growth_regions[:1]:
            if yp > 10:
                cat_cur = rc.get(name, {}); cat_prev = prc.get(name, {})
                best_cat = None
                for cn, ccs in cat_cur.items():
                    cps = cat_prev.get(cn, {'amt':0})
                    if ccs['amt'] > cps['amt']:
                        if best_cat is None or (ccs['amt']-cps['amt']) > best_cat[1]:
                            best_cat = (cn, ccs['amt']-cps['amt'], yoy(ccs['amt'], cps['amt']))
                if best_cat:
                    p4.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）：主要靠<strong>{best_cat[0]}</strong>拉动（+{fmt_w(best_cat[1])}），建议总结该区域的推广经验（主推品类、活动策略、人员激励），在其他大区复制。')

    return f'''
<section class="section">
    <div class="section-num">01</div>
    <h2>大区业绩洞察</h2>
    <p class="section-desc">各区域销售表现与增长归因</p>
    {write_narrative('📊 当月表现分析', p1)}
    {write_narrative('📈 同比对比分析', p2)}
    {write_narrative('🔍 归因分析', p3)}
    {write_narrative('💡 销售提升建议', p4)}
</section>'''


# ===== 02 合伙人 =====

def section_partner(s):
    cur = s['cur']; prev = s['prev']
    partners = cur['partners']
    p_partners = prev['partners'] if prev else {}

    p1, p2, p3, p4 = [], [], [], []

    p1.append(f'本期共有 <strong>{len(partners)}</strong> 位片区合伙人参与销售。')
    top3 = sorted(partners.items(), key=lambda x:x[1]['amt'], reverse=True)[:3]
    p1.append(f'销售额前三的合伙人为：{"、".join([f'<strong>{n}</strong>（{fmt_w(ss["amt"])})' for n,ss in top3])}。')

    partner_yoy = []
    for name, ss in partners.items():
        ps = p_partners.get(name, {'amt':0,'ord':0,'cus':0})
        yp = yoy(ss['amt'], ps['amt'])
        partner_yoy.append((name, ss, ps, yp))

    growth = [(n,ss,ps,yp) for n,ss,ps,yp in partner_yoy if yp is not None and yp > 0]
    decline = [(n,ss,ps,yp) for n,ss,ps,yp in partner_yoy if yp is not None and yp < 0]
    growth.sort(key=lambda x: x[3], reverse=True)
    decline.sort(key=lambda x: x[3])

    if growth:
        g = growth[0]
        p2.append(f'增速最快的合伙人：<strong>{g[0]}</strong>（{yoy_tag(g[3])}，{fmt_w(g[1]["amt"])} vs {fmt_w(g[2]["amt"])}）。')
    if decline:
        d = decline[0]
        p2.append(f'下滑最多的合伙人：<strong>{d[0]}</strong>（{yoy_tag(d[3])}，{fmt_w(d[1]["amt"])} vs {fmt_w(d[2]["amt"])}）。')

    if decline:
        for name, ss, ps, yp in decline[:2]:
            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            reasons = []
            if cus_y is not None:
                reasons.append(f'客数{yoy_tag(cus_y)}（{fmt_n(ps["cus"])}→{fmt_n(ss["cus"])})')
            if pr_y is not None:
                reasons.append(f'客单价{yoy_tag(pr_y)}（{price(ps):.0f}元→{price(ss):.0f}元）')
            p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）：{"；".join(reasons) if reasons else "各维度均有变化"}。')

    if growth:
        for name, ss, ps, yp in growth[:2]:
            if yp > 15:
                cus_y = yoy(ss['cus'], ps['cus'])
                pr_y = yoy(price(ss), price(ps))
                drivers = []
                if cus_y is not None and cus_y > 10:
                    drivers.append(f'客数{yoy_tag(cus_y)}')
                if pr_y is not None and pr_y > 10:
                    drivers.append(f'客单价{yoy_tag(pr_y)}')
                if drivers:
                    p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）：{"；".join(drivers)}。')

    if decline:
        for name, ss, ps, yp in decline[:2]:
            if yp < -20:
                cus_y = yoy(ss['cus'], ps['cus'])
                pr_y = yoy(price(ss), price(ps))
                if cus_y is not None and cus_y < -20:
                    p4.append(f'<strong>{name}</strong>客数{yoy_signed(cus_y)}，建议排查所辖门店的闭店情况、核心BA流失，制定紧急挽留方案。')
                elif pr_y is not None and pr_y < -20:
                    p4.append(f'<strong>{name}</strong>' + safe_price_desc(price(ps), price(ss)) + f'（{yoy_num(pr_y)}），建议分析高价位商品的销售变化，恢复主推品类的推广力度。')
                else:
                    p4.append(f'<strong>{name}</strong>销售额大幅下滑，建议逐一分析所辖门店的经营数据，识别问题门店并针对性改善。')

    if growth:
        for name, ss, ps, yp in growth[:1]:
            if yp > 30:
                p4.append(f'<strong>{name}</strong>（{yoy_signed(yp)}），建议深入调研其成功做法（主推品类、活动策略、人员激励等），形成可复制的方法论推广到其他合伙人。')

    return f'''
<section class="section">
    <div class="section-num">02</div>
    <h2>片区合伙人洞察</h2>
    <p class="section-desc">各合伙人表现与增长归因</p>
    {write_narrative('📊 当月表现分析', p1)}
    {write_narrative('📈 同比对比分析', p2)}
    {write_narrative('🔍 归因分析', p3)}
    {write_narrative('💡 销售提升建议', p4)}
</section>'''


# ===== 03 会员 =====

def section_member(s):
    cur = s['cur']; prev = s['prev']
    members = cur['members']
    p_members = prev['members'] if prev else {}
    mc = cur['member_category']
    pmc = prev['member_category'] if prev else {}
    total = s['amt']

    old = members.get('老客', {'amt':0,'ord':0,'cus':0,'unt':0})
    new = members.get('新客', {'amt':0,'ord':0,'cus':0,'unt':0})
    p_old = p_members.get('老客', {'amt':0,'ord':0,'cus':0,'unt':0})
    p_new = p_members.get('新客', {'amt':0,'ord':0,'cus':0,'unt':0})

    old_share = old['amt']/total*100 if total>0 else 0
    new_share = new['amt']/total*100 if total>0 else 0
    old_price = price(old); new_price = price(new)
    old_prev_price = price(p_old); new_prev_price = price(p_new)
    old_items = items(old); new_items = items(new)

    p1, p2, p3, p4 = [], [], [], []

    ratio_str = f"{old_price/new_price:.1f}" if new_price > 0 else "—"
    p1.append(f'本月销售中，<strong>老客</strong>贡献了 <strong>{old_share:.1f}%</strong>（{fmt_w(old["amt"])}），<strong>新客</strong>贡献了 <strong>{new_share:.1f}%</strong>（{fmt_w(new["amt"])}）。')
    p1.append(f'老客客单价 <strong>{old_price:.0f}元</strong>，新客客单价 <strong>{new_price:.0f}元</strong>，老客客单价是新客的 {ratio_str} 倍。')
    p1.append(f'老客客件数 <strong>{old_items:.2f}件</strong>，新客客件数 <strong>{new_items:.2f}件</strong>。')

    old_yoy = yoy(old['amt'], p_old['amt'])
    new_yoy = yoy(new['amt'], p_new['amt'])
    old_cus_yoy = yoy(old['cus'], p_old['cus'])
    new_cus_yoy = yoy(new['cus'], p_new['cus'])
    old_price_yoy = yoy(old_price, old_prev_price)
    new_price_yoy = yoy(new_price, new_prev_price)

    if old_yoy is not None:
        p2.append(f'老客同比 <strong>{yoy_tag(old_yoy)}</strong>（{fmt_w(old["amt"])} vs {fmt_w(p_old["amt"])}）。')
    if new_yoy is not None:
        p2.append(f'新客同比 <strong>{yoy_tag(new_yoy)}</strong>（{fmt_w(new["amt"])} vs {fmt_w(p_new["amt"])}）。')

    # 新客品类变化
    new_cat_cur = mc.get('新客', {})
    new_cat_prev = pmc.get('新客', {}) if prev else {}
    new_cat_delta = []
    for cn, ncc in new_cat_cur.items():
        ncp = new_cat_prev.get(cn, {'amt':0})
        new_cat_delta.append((cn, ncc, ncp, ncc['amt']-ncp['amt'], yoy(ncc['amt'], ncp['amt'])))
    new_cat_delta.sort(key=lambda x: x[3])

    # 归因
    if new_yoy is not None and new_yoy < -5:
        p3.append(f'新客同比 <strong>{yoy_tag(new_yoy)}</strong>，深层原因：')
        if new_cus_yoy is not None:
            p3[-1] += safe_change_desc(p_new['cus'], new['cus'], '新客招募数量')
            p3[-1] += f'（{yoy_num(new_cus_yoy)}）'
            if new_cus_yoy < 0:
                p3[-1] += '，招新力度不足是核心原因。'
            else:
                p3[-1] += f'，但' + safe_price_desc(new_prev_price, new_price).replace('客单价','') + f'（{yoy_num(new_price_yoy)}），说明新客购买力减弱。'

        worst_new_cats = [x for x in new_cat_delta if x[3] < 0][:2]
        if worst_new_cats:
            cat_names = '、'.join([f'<strong>{x[0]}</strong>（减少{fmt_w(abs(x[3]))}）' for x in worst_new_cats])
            p3[-1] += f'品类方面，新客购买减少最多的品类为：{cat_names}。'

        if new_cat_prev:
            prev_top = sorted(new_cat_prev.items(), key=lambda x:x[1]['amt'], reverse=True)[:3]
            cur_top = sorted(new_cat_cur.items(), key=lambda x:x[1]['amt'], reverse=True)[:3]
            prev_names = '、'.join([f'{n}（{fmt_w(ss["amt"])}）' for n,ss in prev_top])
            cur_names = '、'.join([f'{n}（{fmt_w(ss["amt"])}）' for n,ss in cur_top])
            p3[-1] += f'去年新客主要购买：{prev_names}；今年变为：{cur_names}。'

    if old_yoy is not None:
        p3.append(f'老客同比 <strong>{yoy_tag(old_yoy)}</strong>：')
        reasons = []
        if old_cus_yoy is not None:
            reasons.append(f'客数{yoy_tag(old_cus_yoy)}')
        if old_price_yoy is not None:
            reasons.append(f'客单价{yoy_tag(old_price_yoy)}')
        if reasons:
            p3[-1] += '；'.join(reasons) + '。'
        else:
            p3[-1] += '各维度变化平稳。'

    # 建议
    if new_yoy is not None and new_yoy < 0:
        worst_new_cats = [x for x in new_cat_delta if x[3] < 0][:2]
        cat_suggestions = []
        for cn, _, _, delta_amt, yp_val in worst_new_cats:
            cat_suggestions.append(f'{cn}品类减少 {fmt_w(abs(delta_amt))}（{yoy_num(yp_val)}），建议针对新客推出该品类的体验装或首购优惠')

        new_suggestions = []
        if new_cus_yoy is not None:
            new_suggestions.append(f'新客同比{yoy_signed(new_yoy)}（{safe_change_desc(p_new["cus"], new["cus"], "客数")}）')
        if cat_suggestions:
            new_suggestions.append('；'.join(cat_suggestions))
        new_suggestions.append('建议加大新客首单礼、体验装派发的投入力度')
        p4.append(' '.join(new_suggestions) + '。')

    if old_yoy is not None and old_yoy > 0 and old_cus_yoy is not None and old_cus_yoy > 0:
        p4.append(f'老客复购活跃（{safe_change_desc(p_old["cus"], old["cus"], "客数")}），建议加强老客专属运营（会员等级权益、生日礼、积分兑换），进一步放大老客价值。')
    elif old_yoy is not None and old_price_yoy is not None and old_price_yoy > 5:
        p4.append(f'老客' + safe_price_desc(old_prev_price, old_price) + f'（{yoy_num(old_price_yoy)}），说明高价值商品推广有效，建议持续加大主推品类的推广力度。')

    return f'''
<section class="section">
    <div class="section-num">03</div>
    <h2>会员类型洞察</h2>
    <p class="section-desc">新老客结构与复购质量分析</p>
    {write_narrative('📊 当月表现分析', p1)}
    {write_narrative('📈 同比对比分析', p2)}
    {write_narrative('🔍 归因分析', p3)}
    {write_narrative('💡 销售提升建议', p4)}
</section>'''


# ===== 04 商品 =====

def section_product(s):
    cur = s['cur']; prev = s['prev']
    categories = cur['categories']
    series = cur['series']
    products = cur['products']
    p_categories = prev['categories'] if prev else {}
    p_series = prev['series'] if prev else {}
    p_products = prev['products'] if prev else {}
    total = s['amt']

    p1, p2, p3, p4 = [], [], [], []

    cat_rank = sorted(categories.items(), key=lambda x:x[1]['amt'], reverse=True)
    top_cats = [(n, ss, ss['amt']/total*100) for n,ss in cat_rank[:3]]
    p1.append(f'从品类结构来看，{"、".join([f"<strong>{n}</strong>（{sh:.1f}%）" for n,_,sh in top_cats])}构成主力品类。')

    series_rank = sorted(series.items(), key=lambda x:x[1]['amt'], reverse=True)[:3]
    if series_rank:
        p1.append(f'系列层面，{"、".join([f'<strong>{n}</strong>（{fmt_w(ss["amt"])})' for n,ss in series_rank])}位列前三。')

    prod_rank = sorted(products.items(), key=lambda x:x[1]['amt'], reverse=True)[:3]
    if prod_rank:
        p1.append(f'单品爆款方面，{"、".join([f'<strong>{n.replace("自然堂","")}</strong>（{fmt_w(ss["amt"])})' for n,ss in prod_rank])}销售额最高。')

    # 同比
    cat_yoy_list = []
    for name, ss in categories.items():
        ps = p_categories.get(name, {'amt':0,'ord':0,'cus':0,'unt':0})
        yp = yoy(ss['amt'], ps['amt'])
        if yp is not None and min(ss['amt'], ps['amt']) > total * 0.01:
            cat_yoy_list.append((name, ss, ps, yp))

    cat_growth = [(n,ss,ps,yp) for n,ss,ps,yp in cat_yoy_list if yp > 0]
    cat_decline = [(n,ss,ps,yp) for n,ss,ps,yp in cat_yoy_list if yp < 0]
    cat_growth.sort(key=lambda x: x[3], reverse=True)
    cat_decline.sort(key=lambda x: x[3])

    if cat_growth:
        g = cat_growth[0]
        p2.append(f'<strong>{g[0]}</strong>表现最好，同比 <strong>{yoy_tag(g[3])}</strong>（{fmt_w(g[1]["amt"])} vs {fmt_w(g[2]["amt"])}）。')
    if cat_decline:
        d = cat_decline[0]
        p2.append(f'<strong>{d[0]}</strong>下滑最严重，同比 <strong>{yoy_tag(d[3])}</strong>（{fmt_w(d[1]["amt"])} vs {fmt_w(d[2]["amt"])}）。')

    series_yoy_list = []
    for name, ss in series.items():
        ps = p_series.get(name, {'amt':0})
        yp = yoy(ss['amt'], ps['amt'])
        if yp is not None and min(ss['amt'], ps['amt']) > total * 0.005:
            series_yoy_list.append((name, ss, ps, yp))
    series_growth = [(n,ss,ps,yp) for n,ss,ps,yp in series_yoy_list if yp > 5]
    series_decline = [(n,ss,ps,yp) for n,ss,ps,yp in series_yoy_list if yp < -5]
    series_growth.sort(key=lambda x: x[3], reverse=True)
    series_decline.sort(key=lambda x: x[3])

    if series_growth:
        p2.append(f'系列层面，<strong>{series_growth[0][0]}</strong>表现突出（{yoy_tag(series_growth[0][3])}）。')
    if series_decline:
        p2.append(f'<strong>{series_decline[0][0]}</strong>下滑明显（{yoy_tag(series_decline[0][3])}）。')

    # 归因
    if cat_decline:
        for name, ss, ps, yp in cat_decline[:2]:
            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            it_y = yoy(items(ss), items(ps))
            p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）的驱动因素：')
            reasons = []
            if cus_y is not None:
                reasons.append(safe_change_desc(ps['cus'], ss['cus'], '顾客') + f'（{yoy_num(cus_y)}）')
            if pr_y is not None:
                reasons.append(safe_price_desc(price(ps), price(ss)) + f'（{yoy_num(pr_y)}）')
            if it_y is not None:
                reasons.append(f'客件数{yoy_tag(it_y)}')
            p3[-1] += '；'.join(reasons) if reasons else '各维度均有变化。'
            p3[-1] += '。'
    else:
        p3.append('主要品类同比变化平稳，未出现大幅下滑。')

    if cat_growth:
        for name, ss, ps, yp in cat_growth[:1]:
            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            drivers = []
            if cus_y is not None and cus_y > 0:
                drivers.append(f'顾客{yoy_tag(cus_y)}')
            if pr_y is not None and pr_y > 0:
                drivers.append(safe_price_desc(price(ps), price(ss)) + f'（{yoy_num(pr_y)}）')
            if drivers:
                p3.append(f'<strong>{name}</strong>（{yoy_signed(yp)}）的驱动因素：{"；".join(drivers)}。')

    # 单品层面
    prod_yoy_list = []
    for name, ss in products.items():
        ps = p_products.get(name, {'amt':0,'ord':0})
        yp = yoy(ss['amt'], ps['amt'])
        if yp is not None and ss['amt'] > total * 0.005:
            prod_yoy_list.append((name, ss, ps, yp))

    big_growths = [(n,ss,ps,yp) for n,ss,ps,yp in prod_yoy_list if yp > 50]
    big_drops = [(n,ss,ps,yp) for n,ss,ps,yp in prod_yoy_list if yp < -30]
    big_growths.sort(key=lambda x: x[3], reverse=True)
    big_drops.sort(key=lambda x: x[3])

    if big_growths:
        g = big_growths[0]
        p3.append(f'单品层面，<strong>{g[0].replace("自然堂","")}</strong>增长最猛（{yoy_tag(g[3])}），金额从 {fmt_w(g[2]["amt"])} 增至 {fmt_w(g[1]["amt"])}。')
    if big_drops:
        d = big_drops[0]
        p3.append(f'<strong>{d[0].replace("自然堂","")}</strong>下滑幅度大（{yoy_tag(d[3])}），金额从 {fmt_w(d[2]["amt"])} 降至 {fmt_w(d[1]["amt"])}。')

    # 建议
    if cat_decline:
        for name, ss, ps, yp in cat_decline[:1]:
            cus_y = yoy(ss['cus'], ps['cus'])
            pr_y = yoy(price(ss), price(ps))
            if cus_y is not None and cus_y < -10:
                direction = '流失' if cus_y < 0 else '增长'
                p4.append(f'<strong>{name}</strong>顾客{direction}{abs(cus_y):.1f}%，建议排查核心SKU是否断货或缺乏新品，同时针对该品类顾客开展定向促销。')
            elif pr_y is not None and pr_y < -10:
                p4.append(f'<strong>{name}</strong>' + safe_price_desc(price(ps), price(ss)) + f'（{yoy_num(pr_y)}），建议优化该品类的商品组合，引入更高价位段的产品。')
            else:
                p4.append(f'<strong>{name}</strong>（{yoy_signed(yp)}），建议检查该品类的陈列位置、BA推荐话术和库存情况。')

    if big_drops:
        for name, ss, ps, yp in big_drops[:1]:
            short = name.replace('自然堂','')
            p4.append(f'<strong>{short}</strong>（{yoy_signed(yp)}）（金额从 {fmt_w(ps["amt"])} 降至 {fmt_w(ss["amt"])}），建议检查：①是否断货或库存不足；②是否有竞品替代；③是否需要调整定价或清仓处理。')

    if big_growths:
        for name, ss, ps, yp in big_growths[:1]:
            short = name.replace('自然堂','')
            p4.append(f'<strong>{short}</strong>（{yoy_signed(yp)}），建议确保库存充足、优化陈列位置，同时围绕该单品打造连带销售组合。')

    return f'''
<section class="section">
    <div class="section-num">04</div>
    <h2>商品洞察</h2>
    <p class="section-desc">品类表现、系列趋势与爆款分析</p>
    {write_narrative('📊 当月表现分析', p1)}
    {write_narrative('📈 同比对比分析', p2)}
    {write_narrative('🔍 归因分析', p3)}
    {write_narrative('💡 销售提升建议', p4)}
</section>'''


# ===== HTML 生成 =====

def generate_html(s):
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    cur_m = s['cur_m']; prev_m = s['prev_m']
    total = s['amt']

    header = f'''
<div class="header">
    <div class="header-bg"></div>
    <div class="header-content">
        <h1>📊 商超 AI 销售分析报告</h1>
        <p class="header-date">{cur_m} · 同比{prev_m}</p>
        <p class="header-scope">数据范围：渠道包含商超和MALL小店，大区不含官方商城和自营零售，不含散客订单</p>
        <div class="header-meta">
            <span>{s['rows']:,} 条记录</span>
            <span>{s['prov_count']} 个省份</span>
            <span>{s['store_count']:,} 家门店</span>
            <span>{s['prod_count']} 个商品</span>
        </div>
        <p class="header-update">更新于 {now}</p>
    </div>
</div>'''

    kpis = [
        ('💰','销售额',fmt_w(total),s['amt_yoy'],f"同期{fmt_w(s['p_amt'])}"),
        ('📦','订单数',fmt_n(s['ord']),s['ord_yoy'],f"同期{fmt_n(s['p_ord'])}"),
        ('👥','购买客数',fmt_n(s['cus']),s['cus_yoy'],f"同期{fmt_n(s['p_cus'])}"),
        ('🏷️','客单价',f"{s['price']:.0f}元",s['price_yoy'],f"同期{s['p_price']:.0f}元"),
        ('🛒','客件数',f"{s['items']:.2f}件",s['items_yoy'],f"同期{s['p_items']:.2f}件"),
    ]
    kpi_html = '<div class="kpi-row">'
    for icon,label,value,yp,sub in kpis:
        kpi_html += f'''
        <div class="kpi-card">
            <div class="kpi-icon">{icon}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-label">{label}</div>
            <div class="kpi-yoy">{yoy_tag(yp)} <span class="kpi-sub">{sub}</span></div>
        </div>'''
    kpi_html += '</div>'

    html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI 销售分析报告 - {cur_m}</title>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
:root {{
    --blue:#3b82f6; --blue-l:#eff6ff; --blue-d:#1d4ed8;
    --green:#10b981; --green-l:#ecfdf5; --green-d:#065f46;
    --amber:#f59e0b; --amber-l:#fffbeb; --amber-d:#92400e;
    --red:#ef4444; --red-l:#fef2f2; --red-d:#991b1b;
    --purple:#8b5cf6; --purple-l:#f5f3ff; --purple-d:#5b21b6;
    --g50:#f9fafb; --g100:#f3f4f6; --g200:#e5e7eb; --g300:#d1d5db;
    --g500:#6b7280; --g700:#374151; --g900:#111827;
    --r:12px; --shadow:0 1px 3px rgba(0,0,0,.06), 0 4px 12px rgba(0,0,0,.04);
    --shadow-lg:0 4px 24px rgba(0,0,0,.08);
}}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif; background:var(--g50); color:var(--g900); line-height:1.7; }}

.header {{ position:relative; overflow:hidden; padding:56px 24px 44px; text-align:center; color:white; }}
.header-bg {{ position:absolute; inset:0; background:linear-gradient(135deg,#1a73e8 0%,#6366f1 50%,#8b5cf6 100%); }}
.header-bg::after {{ content:''; position:absolute; inset:0; background:radial-gradient(circle at 30% 70%, rgba(255,255,255,.08) 0%, transparent 60%); }}
.header-content {{ position:relative; z-index:1; }}
.header h1 {{ font-size:30px; font-weight:700; margin-bottom:6px; }}
.header-date {{ font-size:15px; opacity:.85; }}
.header-scope {{ font-size:13px; opacity:.75; margin-top:8px; }}
.header-meta {{ display:flex; gap:16px; justify-content:center; flex-wrap:wrap; margin-top:8px; font-size:13px; opacity:.75; }}
.header-update {{ font-size:12px; opacity:.6; margin-top:8px; }}

.container {{ max-width:960px; margin:0 auto; padding:0 20px; }}

.kpi-row {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:14px; margin-top:-28px; position:relative; z-index:1; margin-bottom:32px; }}
.kpi-card {{ background:white; border-radius:var(--r); padding:20px 16px; box-shadow:var(--shadow-lg); text-align:center; }}
.kpi-icon {{ font-size:26px; margin-bottom:4px; }}
.kpi-value {{ font-size:22px; font-weight:700; color:var(--blue); }}
.kpi-label {{ font-size:13px; color:var(--g500); }}
.kpi-yoy {{ font-size:12px; color:var(--g500); margin-top:4px; }}
.kpi-sub {{ color:var(--g300); }}

.section {{ background:white; border-radius:var(--r); padding:32px 28px; margin-bottom:24px; box-shadow:var(--shadow); }}
.section-num {{ display:inline-flex; align-items:center; justify-content:center; width:36px; height:36px; background:linear-gradient(135deg,#1a73e8,#6366f1); color:white; border-radius:10px; font-size:15px; font-weight:700; margin-bottom:16px; }}
.section h2 {{ font-size:20px; font-weight:700; margin-bottom:4px; }}
.section-desc {{ font-size:13px; color:var(--g500); margin-bottom:20px; }}

/* 叙事区块 — 卡片化 */
.narrative {{
    margin-bottom:20px;
    padding:16px 20px;
    background:var(--g50);
    border-radius:var(--r);
    border-left:3px solid var(--g200);
    transition: border-color .2s;
}}
.narrative:hover {{ border-left-color:var(--blue); }}
.narrative h3 {{
    font-size:14px; font-weight:700;
    margin-bottom:10px;
    color:var(--g500);
    letter-spacing:.5px;
}}
.narrative p {{
    font-size:14.5px; color:var(--g700);
    margin-bottom:8px; line-height:1.85;
}}
.narrative p:last-child {{ margin-bottom:0; }}
.narrative strong {{ color:var(--g900); font-weight:700; }}

/* 建议区块特殊样式 */
.narrative:last-of-type {{
    background:var(--amber-l);
    border-left-color:var(--amber);
}}
.narrative:last-of-type h3 {{ color:var(--amber-d); }}

/* 同比区块特殊样式 */
.narrative:nth-of-type(2) {{
    background:var(--blue-l);
    border-left-color:var(--blue);
}}
.narrative:nth-of-type(2) h3 {{ color:var(--blue-d); }}

/* 归因区块特殊样式 */
.narrative:nth-of-type(3) {{
    background:var(--purple-l);
    border-left-color:var(--purple);
}}
.narrative:nth-of-type(3) h3 {{ color:var(--purple-d); }}

.up {{ color:var(--green); font-weight:600; }}
.down {{ color:var(--red); font-weight:600; }}
.flat {{ color:var(--g500); }}

.footer {{ text-align:center; padding:28px 24px; color:var(--g500); font-size:12px; }}

@media(max-width:768px) {{
    .kpi-row {{ grid-template-columns:repeat(2,1fr); }}
    .section {{ padding:20px 16px; }}
    .narrative {{ padding:12px 14px; }}
}}
</style>
</head>
<body>
{header}
<div class="container">
{kpi_html}
{section_region(s)}
{section_partner(s)}
{section_member(s)}
{section_product(s)}
</div>
<div class="footer">
    <p>📝 基于 {cur_m} 自然堂零售销售明细数据 | 同比对比{prev_m}</p>
    <p>最后更新: {now}</p>
</div>
</body>
</html>'''
    return html


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DATA_DIR, 'latest.csv')
    if not os.path.exists(path):
        print("错误: 未找到数据文件"); sys.exit(1)
    print(f"正在解析: {path}")
    data = parse_csv(path)
    print(f"解析完成: {len(data)} 条记录")
    print("正在计算统计数据...")
    stats = compute_stats(data)
    print("正在生成 HTML...")
    html = generate_html(stats)
    
    # ⚠️ 生成后自动检查文字逻辑（仅警告，不阻止生成）
    errors = validate_report(html)
    if errors:
        print("⚠️ 报告文字逻辑检查警告:")
        for e in errors:
            print(f"  {e}")
        print("报告仍会生成，请后续优化叙事模板。")
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out = os.path.join(OUTPUT_DIR, 'ai_sales_analysis.html')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"报告已生成: {out}")
    print(f"数据月份: {stats['cur_m']} | 同期: {stats['prev_m']}")
    print(f"当期销售额: {stats['amt']:,.2f} | 同比: {yoy_signed(stats['amt_yoy'])}")

if __name__ == '__main__':
    main()
