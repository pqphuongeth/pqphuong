"""Báo cáo riêng về dòng tiền hoa hồng (trang HTML để đăng web hoặc chuyển PDF).

Cách dùng:
  python3 scripts/comm_report.py --data <out_dir>/data/users/me [--date YYYY-MM-DD] --html hoa-hong.html
  node scripts/html_to_pdf.js hoa-hong.html hoa-hong.pdf

Số liệu tính bằng report.comm_status (giống app): tới hạn = tổng HH × % của mốc cao nhất đã tích,
tới hạn chưa nhận = tới hạn − đã nhận; chưa tới hạn = còn lại − tới hạn chưa nhận.
"""
import argparse, datetime, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import report as R
from report import e, num, vnd, dmy, dm, D

SCHED_TXT = {'dot1': 'Đợt 1', 'dot2': 'Đợt 2', 'none': 'Không theo mốc'}


def group_key(x):
    if x['group'] == 'ngoai': return ('ngoai', 'Ngoài công ty')
    kind = 'Bán hàng' if x['group'] == 'banhang' else 'Quản lý'
    return (f"{x['group']}-{x['sched']}", f"HH {kind.lower()} · {SCHED_TXT[x['sched']]}")


def page(tx, day, css):
    upto = day.isoformat()
    cs = R.comm_status(tx, upto)
    for x in cs:
        c = R.COMMS[x['id']]; ticks = c.get('steps') or {}
        x['tick_date'] = max([v for v in ticks.values() if isinstance(v, str)] or [''])
        steps = R.SCHEDULES[x['sched']]
        if x['reached'] < len(steps):
            p_kh, p_hh = steps[x['reached']]
            nxt = max(min(int(x['total'] * p_hh / 100 + 0.5) - x['received'] - x['due_left'], x['remaining'] - x['due_left']), 0)
            x['next'] = (p_kh, p_hh, nxt)
        else:
            x['next'] = None
        x['wait'] = x['remaining'] - x['due_left']
    seen = {}
    for x in cs: seen[x['code']] = seen.get(x['code'], 0) + 1
    idx = {}
    for x in cs:
        if seen[x['code']] > 1:
            idx[x['code']] = idx.get(x['code'], 0) + 1; x['code'] = f"{x['code']} (khoản {idx[x['code']]})"

    def dash(v): return num(v) if v else '<span class="muted">–</span>'

    def kpi(lbl, val, sub='', cls=''):
        return f'<div class="kpi {cls}"><span class="k-label">{lbl}</span><span class="k-value num">{val}</span><span class="k-sub">{sub}</span></div>'

    def pc(v, t): return f'{v / t * 100:.1f}'.replace('.', ',') + '%' if t else '–'

    def stack(x_got, x_due, tot):
        w = lambda v: f'{v / tot * 100 if tot else 0:.1f}%'
        return f'<span class="stack"><i class="s-got" style="width:{w(x_got)}"></i><i class="s-due" style="width:{w(x_due)}"></i></span>'

    def sums(items):
        return dict(n=len(items), T=sum(x['total'] for x in items), R=sum(x['received'] for x in items),
                    D=sum(x['due_left'] for x in items), W=sum(x['wait'] for x in items), L=sum(x['remaining'] for x in items))

    inside = [x for x in cs if x['group'] != 'ngoai']; outside = [x for x in cs if x['group'] == 'ngoai']
    A, I, O = sums(cs), sums(inside), sums(outside)

    # ---- nhóm ----
    groups = {}
    for x in cs: groups.setdefault(group_key(x), []).append(x)
    order = sorted(groups, key=lambda k: (k[0] == 'ngoai', k[0]))
    grp_rows = ''
    for k in order:
        s = sums(groups[k])
        grp_rows += (f'<tr><td><b>{e(k[1])}</b>{stack(s["R"], s["D"], s["T"])}</td><td class="r">{s["n"]}</td><td class="r num">{num(s["T"])}</td>'
                     f'<td class="r num">{dash(s["R"])}</td><td class="r num due">{dash(s["D"])}</td><td class="r num">{dash(s["W"])}</td></tr>')
        last_in_side = k == order[-1] or (k[0] != 'ngoai' and order[order.index(k) + 1][0] == 'ngoai')
        if last_in_side and sum(1 for o in order if (o[0] == 'ngoai') == (k[0] == 'ngoai')) > 1:
            sub = I if k[0] != 'ngoai' else O
            lbl = 'Cộng trong công ty' if k[0] != 'ngoai' else 'Cộng ngoài công ty'
            grp_rows += (f'<tr class="sub"><td>{lbl}</td><td class="r">{sub["n"]}</td><td class="r num">{num(sub["T"])}</td><td class="r num">{num(sub["R"])}</td>'
                         f'<td class="r num due">{num(sub["D"])}</td><td class="r num">{num(sub["W"])}</td></tr>')

    # ---- cần thu ----
    dues = sorted([x for x in cs if x['due_left']], key=lambda x: -x['due_left'])
    due_rows = ''.join(
        f'<tr><td class="r muted">{i}</td><td><b>{e(x["code"])}</b><small class="muted block">{e(group_key(x)[1])}</small></td>'
        f'<td class="small">{x["paid_pct"]}% → {x["pct"]}%' + (f'<small class="muted block">tích {dm(x["tick_date"])}</small>' if x['tick_date'] else '') + '</td>'
        f'<td class="r num">{num(x["due_amt"])}</td><td class="r num">{dash(x["received"])}</td><td class="r num due">{num(x["due_left"])}</td></tr>'
        for i, x in enumerate(dues, 1))
    due_in = sum(x['due_left'] for x in dues if x['group'] != 'ngoai')

    # ---- mốc tiếp theo ----
    nx = sorted([x for x in cs if x['next'] and x['next'][2]], key=lambda x: -x['next'][2])
    nx_total = sum(x['next'][2] for x in nx)
    nx_rows = ''.join(
        f'<tr><td><b>{e(x["code"])}</b><small class="muted block">{e(group_key(x)[1])}</small></td><td class="small">{x["paid_pct"] or 0}%'
        f' → <b>{x["next"][0]}%</b></td><td class="small">{x["pct"]}% → <b>{x["next"][1]}%</b></td><td class="r num">{num(x["next"][2])}</td>'
        f'<td class="r num">{dash(x["wait"] - x["next"][2])}</td></tr>' for x in nx)

    # ---- chi tiết từng căn ----
    det_rows = ''
    for k in order:
        det_rows += f'<tr class="grp"><td colspan="7">{e(k[1])}</td></tr>'
        for x in sorted(groups[k], key=lambda x: (-x['due_left'], -x['remaining'])):
            prog = (f'{x["paid_pct"]}% → {x["pct"]}%' if x['reached'] else 'chưa đạt mốc' if x['sched'] != 'none' else 'không theo mốc')
            if x['tick_date']: prog += f'<small class="muted block">tích {dm(x["tick_date"])}</small>'
            done = ' <small class="pos">✓ đã nhận đủ</small>' if not x['remaining'] else ''
            det_rows += (f'<tr><td><b>{e(x["code"])}</b>{done}</td><td class="r num">{num(x["total"])}</td><td class="r num">{dash(x["received"])}'
                         f'<small class="muted block">{pc(x["received"], x["total"])}</small></td><td class="small">{prog}</td>'
                         f'<td class="r num due">{dash(x["due_left"])}</td><td class="r num">{dash(x["wait"])}</td><td class="r num">{dash(x["remaining"])}</td></tr>')

    # ---- đã nhận ----
    code_of = {x['id']: x['code'] for x in cs}
    got = sorted([t for t in tx if t['type'] == 'income' and t['date'] <= upto and (t.get('comm') or t['cat'] in ('hoahong', 'hhquanly'))],
                 key=lambda t: t['date'], reverse=True)
    got_rows = ''.join(f'<tr><td class="num">{dmy(t["date"])}</td><td><b>{e(code_of.get(t.get("comm"), t.get("unit") or "–"))}</b></td>'
                       f'<td>{e(R.cat_name(t["cat"]))}</td><td class="muted">{e(t.get("note") or "")}</td><td class="r num">{num(t["amount"])}</td></tr>' for t in got)
    got_sum = sum(t['amount'] for t in got)
    month_got = sum(t['amount'] for t in got if t['date'][:7] == upto[:7])

    # ---- điểm chính ----
    latest = max([x['tick_date'] for x in cs if x['tick_date']] or [''])
    full = [x for x in cs if x['reached'] and x['next'] is None and x['remaining']]
    pts = [
        f'Tổng hoa hồng đang theo dõi <b>{vnd(A["T"])}</b> ở {A["n"]} căn/khoản; đã nhận {vnd(A["R"])} ({pc(A["R"], A["T"])}), còn {vnd(A["L"])}.',
        f'<b>Đã tới hạn nhưng chưa nhận: {vnd(A["D"])}</b> ({len(dues)} căn/khoản), trong đó trong công ty {vnd(due_in)}, ngoài công ty {vnd(A["D"] - due_in)}.'
        + (f' Lớn nhất: {", ".join(e(x["code"]) + " " + R.tr(x["due_left"]) for x in dues[:3])}.' if dues else ''),
        f'Chưa tới hạn {vnd(A["W"])}: sẽ về dần khi khách thanh toán tới các mốc tiếp theo; riêng mốc kế tiếp của từng căn mở thêm <b>{vnd(nx_total)}</b>.',
    ]
    if full: pts.append(f'{len(full)} căn khách đã thanh toán tới mốc cuối (100% hoa hồng tới hạn): {", ".join(e(x["code"]) for x in full)} – chỉ còn chờ công ty chi.')
    pts.append(f'Hoa hồng đã ghi nhận về tài khoản trong tháng {upto[5:7]}/{upto[:4]}: {vnd(month_got)}.'
               + (' Nếu đã nhận khoản nào, ghi vào app (thu nhập Hoa hồng, chọn đúng căn) để số tới hạn tự trừ.' if not month_got else ''))
    if latest: pts.append(f'Mốc thanh toán được cập nhật gần nhất ngày {dmy(latest)}.')

    def sec(n, t, body, note='', keep=False):
        return f'<section{" class=keep" if keep else ""}><h2><span class="sn">{n}</span>{t}</h2>{f"<p class=note>{note}</p>" if note else ""}{body}</section>'

    legend = ('<p class="small muted" style="margin:8px 0 0"><i class="dot s-got"></i>Đã nhận &nbsp; <i class="dot s-due"></i>Tới hạn chưa nhận'
              ' &nbsp; <i class="dot s-wait"></i>Chưa tới hạn</p>')
    out = f"""<title>Dòng tiền hoa hồng</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap">
<style>
{css}
.small {{ font-size: .8rem; }}
@media print {{ section h2, section .note {{ break-after: avoid; }} section > .card {{ break-before: avoid; }} section.newpage {{ break-before: page; }} }}
</style>
<div class="wrap">
<header class="top">
  <div><span class="eyebrow">Sổ Thu Chi · Báo cáo hoa hồng</span><h1>Dòng tiền hoa hồng</h1></div>
  <dl class="meta"><div><dt>Chốt số liệu</dt><dd class="num">{dmy(day)}</dd></div><div><dt>Căn / khoản</dt><dd>{A['n']}</dd></div>
  <div><dt>Trong / ngoài công ty</dt><dd>{I['n']} / {O['n']}</dd></div><div><dt>Đơn vị</dt><dd>đồng (₫)</dd></div></dl>
</header>
<section class="summary"><h2>Điểm chính</h2><ol class="points">{''.join(f'<li>{p}</li>' for p in pts)}</ol></section>
<div class="kgroup"><span class="kg-title">Toàn bộ hoa hồng</span><div class="kpis">
  {kpi('Tổng hoa hồng', vnd(A['T']), f'{A["n"]} căn/khoản')}
  {kpi('Đã nhận', vnd(A['R']), pc(A['R'], A['T']) + ' tổng hoa hồng', 'pos')}
  {kpi('Tới hạn chưa nhận', vnd(A['D']), f'{len(dues)} căn/khoản cần thu', 'due')}
  {kpi('Chưa tới hạn', vnd(A['W']), 'chờ khách thanh toán thêm', 'inv')}
</div>{stack(A['R'], A['D'], A['T'])}{legend}</div>
"""
    sections = [
        sec(1, 'Theo nhóm hoa hồng', f'''<div class="card"><table class="t">
<thead><tr><th>Nhóm</th><th class="r">Số căn</th><th class="r">Tổng HH</th><th class="r">Đã nhận</th><th class="r">Tới hạn<br>chưa nhận</th><th class="r">Chưa<br>tới hạn</th></tr></thead>
<tbody>{grp_rows}</tbody>
<tfoot><tr><td>Tổng cộng</td><td class="r">{A['n']}</td><td class="r num">{num(A['T'])}</td><td class="r num">{num(A['R'])}</td><td class="r num due">{num(A['D'])}</td><td class="r num">{num(A['W'])}</td></tr></tfoot></table></div>''',
            'Quy định nhận: Đợt 1 – khách thanh toán 30/50/70% thì nhận 50/90/100% hoa hồng; Đợt 2 – 15/25/45/70% thì nhận 50/70/95/100%.', True),
        sec(2, f'Cần thu ngay: {vnd(A["D"])}', f'''<div class="card"><table class="t comm">
<thead><tr><th class="r">#</th><th>Căn / khoản</th><th>Mốc KH trả<br>→ HH nhận</th><th class="r">HH tới hạn<br>(lũy kế)</th><th class="r">Đã nhận</th><th class="r">Còn phải thu</th></tr></thead>
<tbody>{due_rows or '<tr><td colspan="6" class="muted">Không có khoản tới hạn chưa nhận.</td></tr>'}</tbody>
<tfoot><tr><td colspan="5">Tổng {len(dues)} căn/khoản</td><td class="r num due">{num(A['D'])}</td></tr></tfoot></table></div>''',
            'Phần hoa hồng đã đủ điều kiện theo mốc khách đã thanh toán nhưng tiền chưa về. Xếp từ lớn đến nhỏ để ưu tiên đối chiếu, đề nghị chi.'),
        sec(3, f'Dòng tiền sắp tới: mốc thanh toán kế tiếp mở thêm {vnd(nx_total)}', f'''<div class="card"><table class="t comm">
<thead><tr><th>Căn / khoản</th><th>KH cần trả tới</th><th>HH được nhận</th><th class="r">Tới hạn thêm</th><th class="r">Các mốc sau</th></tr></thead>
<tbody>{nx_rows or '<tr><td colspan="5" class="muted">Không còn mốc nào.</td></tr>'}</tbody>
<tfoot><tr><td colspan="3">Tổng {len(nx)} căn/khoản</td><td class="r num">{num(nx_total)}</td><td class="r num">{num(A['W'] - nx_total)}</td></tr></tfoot></table></div>''',
            'Số tiền sẽ chuyển sang “tới hạn” khi khách của từng căn thanh toán tới mốc kế tiếp. Theo dõi tiến độ thanh toán của các căn đầu bảng sẽ có tác động lớn nhất.'),
        sec(4, 'Chi tiết từng căn', f'''<div class="card"><table class="t comm">
<thead><tr><th>Căn / khoản</th><th class="r">Tổng HH</th><th class="r">Đã nhận</th><th>Mốc KH trả<br>→ HH nhận</th><th class="r">Tới hạn<br>chưa nhận</th><th class="r">Chưa<br>tới hạn</th><th class="r">Còn lại</th></tr></thead>
<tbody>{det_rows}</tbody>
<tfoot><tr><td>Tổng {A['n']} căn/khoản</td><td class="r num">{num(A['T'])}</td><td class="r num">{num(A['R'])}</td><td></td><td class="r num due">{num(A['D'])}</td><td class="r num">{num(A['W'])}</td><td class="r num">{num(A['L'])}</td></tr></tfoot></table></div>'''),
        sec(5, f'Hoa hồng đã ghi nhận về tài khoản ({vnd(got_sum)})', f'''<div class="card"><table class="t compact">
<thead><tr><th>Ngày</th><th>Căn</th><th>Mục thu</th><th>Ghi chú</th><th class="r">Số tiền</th></tr></thead>
<tbody>{got_rows or '<tr><td colspan="5" class="muted">Chưa ghi khoản nào trong app.</td></tr>'}</tbody></table></div>''',
            '“Đã nhận” ở các bảng trên gồm cả phần đã nhận trước khi dùng app (nhập lúc tạo căn) và các khoản thu ghi trong app dưới đây.'),
    ]
    sections[1] = sections[1].replace('<section>', '<section class="newpage">', 1)   # bảng dài: bắt đầu trang mới để tiêu đề không bị tách
    return out + '\n'.join(sections) + f'''
<footer>Lập từ dữ liệu app Sổ Thu Chi, chốt ngày {dmy(day)}. Hoa hồng chưa nhận không tính vào thu nhập hay tài sản cho tới khi tiền về tài khoản.</footer>
</div>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True); ap.add_argument('--date'); ap.add_argument('--html', required=True)
    a = ap.parse_args()
    day = D(a.date) if a.date else (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=7)).date()
    tx, *_ = R.load(a.data)
    css = (pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'report.css').read_text(encoding='utf-8')
    pathlib.Path(a.html).write_text(page(tx, day, css), encoding='utf-8')
    print('HTML:', a.html)


if __name__ == '__main__':
    main()
