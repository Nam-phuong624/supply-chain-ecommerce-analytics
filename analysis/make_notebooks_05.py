"""Biên soạn 3 notebook EDA Phase 5 (chạy: python analysis/make_notebooks_05.py)."""
from pathlib import Path

from nbbuild import build

NB = Path(__file__).parent / "notebooks"

macro = [
    ("code", "from logipulse.analysis.plotting import reset_findings\nreset_findings(NB_NAME)"),
    ("md", "## 1. Lượt tàu qua các eo biển chiến lược (PortWatch - dữ liệu thật)"),
    ("code", """
ck = q('''select chokepoint_code, date, n_total, n_total_7d_avg, pct_vs_2023_baseline
          from marts.fct_chokepoint_daily
          where chokepoint_code in ('BAB_EL_MANDEB','SUEZ','CAPE_GOOD_HOPE','MALACCA','TAIWAN_STRAIT')
          order by date''')
ck['date'] = pd.to_datetime(ck['date'])
fig, ax = plt.subplots(figsize=(11, 4.5))
for c, g in ck.groupby('chokepoint_code'):
    ax.plot(g['date'], g['n_total_7d_avg'], label=c, lw=1.2)
ax.axvline(pd.Timestamp('2023-11-19'), color='k', ls='--', lw=0.8)
ax.set_title('Lượt tàu/ngày (TB 7 ngày) qua các eo biển - PortWatch'); ax.legend(ncol=5, fontsize=8)
savefig('05_chokepoints_transits')
"""),
    ("code", """
def period_mean(code, a, b):
    g = ck[(ck.chokepoint_code == code) & (ck.date >= a) & (ck.date <= b)]
    return g.n_total.mean()
pre = {c: period_mean(c, '2023-01-01', '2023-10-31') for c in ck.chokepoint_code.unique()}
post = {c: period_mean(c, '2024-02-01', '2024-06-30') for c in ck.chokepoint_code.unique()}
tbl = pd.DataFrame({'pre_2023_jan_oct': pre, 'post_2024_feb_jun': post})
tbl['chg'] = tbl.post_2024_feb_jun / tbl.pre_2023_jan_oct - 1
display(tbl.round(2))
b = tbl.loc['BAB_EL_MANDEB']; cp = tbl.loc['CAPE_GOOD_HOPE']; sz = tbl.loc['SUEZ']
finding(NB_NAME, f"Bab el-Mandeb: TB {b.pre_2023_jan_oct:.1f} lượt tàu/ngày (01-10/2023) giảm còn {b.post_2024_feb_jun:.1f} (02-06/2024), tức {b.chg*100:.0f}%.", "fct_chokepoint_daily", "thật")
finding(NB_NAME, f"Mũi Hảo Vọng tăng {cp.chg*100:+.0f}% ({cp.pre_2023_jan_oct:.1f} → {cp.post_2024_feb_jun:.1f} lượt/ngày) trong khi kênh Suez {sz.chg*100:+.0f}% - dấu hiệu tàu đi vòng châu Phi.", "fct_chokepoint_daily", "thật")
"""),
    ("code", """
bab = ck[ck.chokepoint_code == 'BAB_EL_MANDEB'].set_index('date')
fig, ax = plt.subplots(figsize=(11, 4))
ax.plot(bab.index, bab.pct_vs_2023_baseline * 100, color='#dc2626')
ax.axhline(-40, color='k', ls=':', lw=0.8); ax.axhline(0, color='grey', lw=0.6)
ax.set_ylabel('% so với baseline 01-10/2023'); ax.set_title('Bab el-Mandeb: TB 14 ngày so với baseline 2023')
savefig('05_bab_vs_baseline')
first_drop = bab[(bab.index >= '2023-10-01') & (bab.pct_vs_2023_baseline < -0.40)].index.min()
latest = bab.pct_vs_2023_baseline.dropna().iloc[-1]
finding(NB_NAME, f"Kể từ 10/2023, lần đầu Bab el-Mandeb thấp hơn baseline 2023 trên 40% (TB 14 ngày) là {first_drop:%d/%m/%Y}; mức gần nhất ({bab.index.max():%d/%m/%Y}) vẫn {latest*100:.0f}% so với baseline.", "fct_chokepoint_daily", "thật")
"""),
    ("md", "## 2. Lượt tàu ghé 4 cảng Việt Nam"),
    ("code", """
pt = q('''select port_code, date, portcalls, portcalls_7d_avg, portcalls_z from marts.fct_port_daily
          where port_code like 'VN_%' order by date''')
pt['date'] = pd.to_datetime(pt['date'])
fig, ax = plt.subplots(figsize=(11, 4))
for c, g in pt.groupby('port_code'):
    ax.plot(g.date, g.portcalls_7d_avg, label=c, lw=1)
ax.set_title('Lượt tàu ghé cảng VN (TB 7 ngày) - PortWatch'); ax.legend()
savefig('05_vn_ports')
y = pt.assign(year=pt.date.dt.year).groupby(['port_code', 'year']).portcalls.mean().unstack()
display(y.round(1))
cl = y.loc['VN_CATLAI']
finding(NB_NAME, f"Cát Lái: TB {cl[2019]:.1f} lượt tàu/ngày năm 2019 so với {cl[2025]:.1f} năm 2025; z-score 7 ngày cao nhất {pt[pt.port_code=='VN_CATLAI'].portcalls_z.max():.2f} ngày {pt.loc[pt[pt.port_code=='VN_CATLAI'].portcalls_z.idxmax(), 'date']:%d/%m/%Y}.", "fct_port_daily", "thật")
"""),
    ("md", "## 3. Áp lực chuỗi cung ứng toàn cầu (GSCPI, NY Fed)"),
    ("code", """
g = q("select month_start, gscpi from marts.fct_gscpi_monthly where month_start >= date '2019-01-01' order by 1")
g['month_start'] = pd.to_datetime(g.month_start)
fig, ax = plt.subplots(figsize=(11, 3.8))
ax.bar(g.month_start, g.gscpi, width=25, color=np.where(g.gscpi > 0, '#dc2626', '#2563eb'))
ax.set_title('GSCPI theo tháng (độ lệch chuẩn so với trung bình lịch sử)')
savefig('05_gscpi')
pk = g.loc[g.gscpi.idxmax()]; last = g.iloc[-1]
avg24 = g[(g.month_start >= '2024-01-01') & (g.month_start <= '2024-12-01')].gscpi.mean()
finding(NB_NAME, f"GSCPI đạt đỉnh {pk.gscpi:.2f} vào {pk.month_start:%m/%Y}; TB năm 2024 là {avg24:.2f}; giá trị mới nhất {last.gscpi:.2f} ({last.month_start:%m/%Y}).", "fct_gscpi_monthly", "thật")
"""),
    ("md", "## 4. Mưa lớn theo vùng (Open-Meteo)"),
    ("code", """
w = q('''select w.date, w.province_code, p.region, w.precipitation_mm, w.is_heavy_rain
         from marts.fct_weather_daily w join marts.dim_province p using (province_code)''')
w['month'] = pd.to_datetime(w.date).dt.month
m = w.groupby(['region', 'month']).is_heavy_rain.mean().unstack(0) * 100
ax = m.plot(figsize=(10, 4), marker='o'); ax.set_ylabel('% ngày mưa >= 30mm'); ax.set_title('Tỷ lệ ngày mưa lớn theo tháng và vùng')
savefig('05_heavy_rain_by_month')
s = m['south']; c = m['central']
finding(NB_NAME, f"Miền Nam: {s.max():.1f}% ngày mưa lớn (>=30mm) ở tháng cao điểm {int(s.idxmax())} so với {s.min():.1f}% ở tháng {int(s.idxmin())}; miền Trung cao điểm tháng {int(c.idxmax())} ({c.max():.1f}%).", "fct_weather_daily", "thật")
"""),
]

commercial = [
    ("code", "from logipulse.analysis.plotting import reset_findings\nreset_findings(NB_NAME)"),
    ("md", "## 1. Đơn hàng theo ngày, tăng trưởng (dữ liệu vận hành giả lập)"),
    ("code", """
d = q('''select order_date, count(*) filter (where not is_cancelled) orders, sum(gmv_vnd) filter (where not is_cancelled) gmv
         from marts.fct_order group by 1 order by 1''')
d['order_date'] = pd.to_datetime(d.order_date)
d = d.set_index('order_date')
fig, ax = plt.subplots(figsize=(11, 4))
ax.plot(d.index, d.orders, lw=0.5, alpha=0.5, label='đơn/ngày'); ax.plot(d.index, d.orders.rolling(28).median(), lw=2, label='trung vị 28 ngày')
ax.set_title('Số đơn không hủy theo ngày'); ax.legend()
savefig('05_orders_daily')
by_y = d.groupby(d.index.year).orders.mean()
display(by_y.round(1))
cagr = (by_y.iloc[-1] / by_y.iloc[0]) ** (1 / (len(by_y) - 1)) - 1
finding(NB_NAME, f"Đơn không hủy TB {by_y.iloc[0]:.0f}/ngày năm {by_y.index[0]} lên {by_y.iloc[-1]:.0f}/ngày năm {by_y.index[-1]} (CAGR ≈ {cagr*100:.1f}%/năm).", "fct_order")
"""),
    ("code", """
cal = q("select date, campaign_code, is_tet_period from marts.dim_date")
cal['date'] = pd.to_datetime(cal.date)
dd = d.join(cal.set_index('date'))
rows = []
for y in sorted(set(dd.index.year)):
    for md, code in [((11, 11), 'DD11'), ((12, 12), 'DD12'), ((9, 9), 'DD09')]:
        t = pd.Timestamp(y, *md)
        if t not in dd.index: continue
        win = dd[(dd.index >= t - pd.Timedelta(days=14)) & (dd.index <= t + pd.Timedelta(days=14)) & dd.campaign_code.isna()]
        rows.append({'year': y, 'campaign': code, 'orders': dd.loc[t, 'orders'], 'base': win.orders.median()})
pk = pd.DataFrame(rows); pk['ratio'] = pk.orders / pk.base
display(pk.round(2))
fig, ax = plt.subplots(figsize=(9, 4))
pk.pivot(index='year', columns='campaign', values='ratio').plot(kind='bar', ax=ax)
ax.set_ylabel('đơn ngày chiến dịch / trung vị ±14 ngày thường'); ax.set_title('Đỉnh ngày đôi')
savefig('05_campaign_peaks')
r11 = pk[pk.campaign == 'DD11'].ratio
finding(NB_NAME, f"Ngày 11.11 có số đơn gấp {r11.mean():.2f} lần trung vị ±14 ngày thường (dao động {r11.min():.2f}-{r11.max():.2f} qua {len(r11)} năm) - tỷ lệ thô, chưa khử xu hướng/mùa vụ.", "fct_order + dim_date")
tet = dd[dd.is_tet_period == True].orders.mean(); norm = dd[(dd.is_tet_period != True) & dd.campaign_code.isna()].orders.mean()
finding(NB_NAME, f"Trong cửa sổ nghỉ Tết, số đơn TB {tet:.0f}/ngày, chỉ bằng {tet/norm*100:.0f}% ngày thường không chiến dịch ({norm:.0f}/ngày).", "fct_order + dim_date")
"""),
    ("md", "## 2. Cơ cấu kênh, thiết bị, thanh toán, ngành hàng"),
    ("code", """
o = q("select channel, device, payment_method, gmv_vnd, is_cancelled from marts.fct_order")
fig, axs = plt.subplots(1, 3, figsize=(13, 4))
for ax, c in zip(axs, ['channel', 'device', 'payment_method']):
    (o[c].value_counts(normalize=True) * 100).plot(kind='bar', ax=ax, color='#2563eb'); ax.set_title(c); ax.set_ylabel('% đơn')
savefig('05_order_mix')
cod = (o.payment_method == 'cod').mean(); app = (o.channel == 'app').mean()
canc = o.groupby('payment_method').is_cancelled.mean()
finding(NB_NAME, f"COD chiếm {cod*100:.1f}% số đơn, kênh app {app*100:.1f}%; tỷ lệ hủy cao nhất ở {canc.idxmax()} ({canc.max()*100:.1f}%) và thấp nhất ở {canc.idxmin()} ({canc.min()*100:.1f}%).", "fct_order")
"""),
    ("code", """
c = q('''select p.category, sum(i.line_amount_vnd) gmv, sum(i.qty) units
         from marts.fct_order_item i join marts.dim_product p using (sku) join marts.fct_order o using (order_id)
         where not o.is_cancelled group by 1 order by 2 desc''')
c['share'] = c.gmv / c.gmv.sum()
ax = (c.set_index('category').gmv / 1e9).plot(kind='barh', figsize=(9, 4)); ax.invert_yaxis(); ax.set_xlabel('GMV (tỷ VND)')
ax.set_title('GMV theo ngành hàng (dòng hàng của đơn không hủy)')
savefig('05_category_gmv')
top = c.iloc[0]
finding(NB_NAME, f"Ngành {top.category} dẫn đầu với {top.share*100:.1f}% GMV dòng hàng; 3 ngành đầu chiếm {c.share.head(3).sum()*100:.1f}%.", "fct_order_item + dim_product")
"""),
    ("md", "## 3. Phễu mua hàng và khách mới/cũ"),
    ("code", """
f = q('''select channel, sum(sessions) s, sum(product_views) v, sum(add_to_cart) c, sum(checkout_start) k, sum(orders_placed) o
         from marts.fct_funnel_daily group by 1 order by 1''').set_index('channel')
conv = f.o / f.s
fr = f[['s', 'v', 'c', 'k', 'o']].div(f.s, axis=0) * 100
ax = fr.T.plot(marker='o', figsize=(9, 4)); ax.set_xticks(range(5)); ax.set_xticklabels(['session', 'view', 'cart', 'checkout', 'order'])
ax.set_ylabel('% phiên còn lại'); ax.set_yscale('log'); ax.set_title('Phễu theo kênh')
savefig('05_funnel_by_channel')
tot = f.sum()
finding(NB_NAME, f"Tỷ lệ chuyển đổi phiên→đơn toàn kỳ {tot.o/tot.s*100:.2f}%; cao nhất ở {conv.idxmax()} ({conv.max()*100:.2f}%), thấp nhất ở {conv.idxmin()} ({conv.min()*100:.2f}%); bước view→giỏ hàng chỉ giữ {tot.c/tot.v*100:.1f}% phiên.", "fct_funnel_daily")
"""),
    ("code", """
nv = q('''select date_trunc('month', order_date) m, avg(case when is_first_order then 1.0 else 0 end) new_share, count(*) n
          from marts.fct_order where not is_cancelled group by 1 order by 1''')
nv['m'] = pd.to_datetime(nv.m)
fig, ax = plt.subplots(figsize=(10, 3.8)); ax.plot(nv.m, nv.new_share * 100); ax.set_ylabel('% đơn từ khách mới')
ax.set_title('Tỷ trọng đơn đầu tiên của khách theo tháng'); savefig('05_new_customer_share')
rep = q("select avg(case when lifetime_orders >= 2 then 1.0 else 0 end) r, count(*) n from marts.dim_customer where lifetime_orders >= 1")
finding(NB_NAME, f"{nv.new_share.iloc[-13:-1].mean()*100:.1f}% đơn 12 tháng gần nhất là đơn đầu tiên của khách; {rep.r[0]*100:.1f}% trong {rep.n[0]:,} khách đã mua có từ 2 đơn trở lên.", "fct_order + dim_customer")
"""),
]

logistics = [
    ("code", "from logipulse.analysis.plotting import reset_findings\nreset_findings(NB_NAME)"),
    ("md", "## 1. Giao hàng đúng hạn (OTD) theo kho, zone, hãng (dữ liệu vận hành giả lập)"),
    ("code", """
p = q('''select warehouse_id, zone, carrier_code, service_level, is_on_time, last_mile_hours, rain_mm_delivery_day,
                parcel_status, cod_amount_vnd > 0 as is_cod, attempts, dest_province_code
         from marts.fct_parcel where parcel_status in ('delivered','failed','returned_to_sender')''')
dl = p[p.parcel_status == 'delivered']
fig, axs = plt.subplots(1, 3, figsize=(13, 4))
for ax, c in zip(axs, ['warehouse_id', 'zone', 'carrier_code']):
    (dl.groupby(c).is_on_time.mean() * 100).sort_values().plot(kind='barh', ax=ax, color='#16a34a'); ax.set_title(f'OTD % theo {c}')
savefig('05_otd_breakdown')
z = dl.groupby('zone').is_on_time.mean(); cr = dl[dl.carrier_code != 'UNKNOWN'].groupby('carrier_code').is_on_time.mean()
finding(NB_NAME, f"OTD toàn kỳ {dl.is_on_time.mean()*100:.1f}%: cao nhất zone {z.idxmax()} ({z.max()*100:.1f}%), thấp nhất {z.idxmin()} ({z.min()*100:.1f}%); giữa các hãng chênh {(cr.max()-cr.min())*100:.1f} điểm % ({cr.idxmax()} vs {cr.idxmin()}).", "fct_parcel")
"""),
    ("code", """
dl = dl.assign(rain_bin=pd.cut(dl.rain_mm_delivery_day.fillna(0), [-0.1, 0.5, 5, 15, 30, 60, 500],
                               labels=['0', '0.5-5', '5-15', '15-30', '30-60', '>60']))
rb = dl.groupby(['rain_bin', 'zone'], observed=True).last_mile_hours.mean().unstack()
ax = rb.plot(marker='o', figsize=(9, 4)); ax.set_xlabel('mưa ngày giao (mm)'); ax.set_ylabel('giờ last-mile TB')
ax.set_title('Last-mile hours theo lượng mưa (Open-Meteo thật × giao hàng giả lập)')
savefig('05_rain_lastmile')
g = dl.groupby('rain_bin', observed=True).last_mile_hours.mean()
finding(NB_NAME, f"Ngày giao mưa > 60mm, last-mile TB {g.iloc[-1]:.1f} giờ so với {g.iloc[0]:.1f} giờ khi không mưa (+{g.iloc[-1]-g.iloc[0]:.1f} giờ, chưa kiểm soát zone/hãng).", "fct_parcel + fct_weather_daily", "giả lập + thật")
"""),
    ("code", """
fail = p.assign(failed=p.parcel_status != 'delivered').groupby('is_cod').failed.mean()
att = p.assign(multi=p.attempts > 1).groupby('is_cod').multi.mean()
finding(NB_NAME, f"Kiện COD giao thất bại/hoàn {fail[True]*100:.2f}% so với {fail[False]*100:.2f}% kiện trả trước; {att[True]*100:.1f}% kiện COD phải giao từ 2 lần trở lên.", "fct_parcel")
"""),
    ("md", "## 2. Inbound đường biển theo lane"),
    ("code", """
s = q('''select s.lane_id, l.is_redsea_exposed, s.atd, s.ocean_transit_days, s.freight_cost_per_teu_usd, l.base_cost_usd_per_teu,
                s.gscpi_at_booking, s.booking_date
         from marts.fct_inbound_shipment s join marts.dim_lane l using (lane_id)
         where s.mode <> 'truck' and s.ata_port is not null''')
s['atd'] = pd.to_datetime(s.atd)
s['m'] = s.atd.dt.to_period('M').dt.to_timestamp()
mm = s.groupby(['m', 'is_redsea_exposed']).ocean_transit_days.mean().unstack()
mm.columns = ['châu Á/Mỹ', 'châu Âu (qua Biển Đỏ)']
ax = mm.plot(figsize=(11, 4), marker='.'); ax.axvline(pd.Timestamp('2023-11-19'), color='k', ls='--', lw=0.8)
ax.set_ylabel('ngày'); ax.set_title('Thời gian vận chuyển biển TB theo tháng khởi hành')
savefig('05_inbound_transit_by_lane')
eu = s[s.is_redsea_exposed]
a = eu[(eu.atd >= pd.Timestamp('2023-01-01')) & (eu.atd <= pd.Timestamp('2023-06-30'))].ocean_transit_days.mean()
b = eu[(eu.atd >= pd.Timestamp('2024-02-01')) & (eu.atd <= pd.Timestamp('2024-06-30'))].ocean_transit_days.mean()
finding(NB_NAME, f"Lane châu Âu (L08-L10): transit TB {a:.1f} ngày (khởi hành 01-06/2023) tăng lên {b:.1f} ngày (02-06/2024), +{b-a:.1f} ngày - trùng thời điểm Bab el-Mandeb sụt giảm.", "fct_inbound_shipment + fct_chokepoint_daily", "giả lập + thật")
"""),
    ("code", """
s['cost_ratio'] = s.freight_cost_per_teu_usd / s.base_cost_usd_per_teu
fig, ax = plt.subplots(figsize=(8, 4))
ax.scatter(s.gscpi_at_booking, s.cost_ratio, s=3, alpha=0.3, c=np.where(s.is_redsea_exposed, '#dc2626', '#2563eb'))
ax.set_xlabel('GSCPI as-of booking'); ax.set_ylabel('cước/TEU ÷ cước gốc lane'); ax.set_title('Cước biển và áp lực chuỗi cung ứng')
savefig('05_freight_vs_gscpi')
cor = s[['gscpi_at_booking', 'cost_ratio']].corr().iloc[0, 1]
finding(NB_NAME, f"Tương quan giữa GSCPI as-of booking và cước/TEU chuẩn hóa theo lane là {cor:.2f} trên {len(s):,} lô biển.", "fct_inbound_shipment + fct_gscpi_monthly", "giả lập + thật")
"""),
    ("md", "## 3. Tồn kho và chi phí phục vụ"),
    ("code", """
inv = q('''select date_trunc('month', snapshot_date) m, warehouse_id, avg(case when is_stockout then 1.0 else 0 end) so
           from marts.fct_inventory_daily group by 1, 2 order by 1''')
inv['m'] = pd.to_datetime(inv.m)
ax = inv.pivot(index='m', columns='warehouse_id', values='so').mul(100).plot(figsize=(11, 4))
ax.set_ylabel('% kho-SKU-ngày hết hàng'); ax.set_title('Tỷ lệ hết hàng theo kho'); savefig('05_stockout_by_wh')
w = inv.groupby('warehouse_id').so.mean()
finding(NB_NAME, f"Tỷ lệ hết hàng TB: " + ", ".join(f"{k} {v*100:.1f}%" for k, v in w.items()) + ".", "fct_inventory_daily")
"""),
    ("code", """
cts = q('''select avg(pick_pack_vnd) pick_pack, avg(last_mile_cost_vnd) last_mile, avg(payment_fee_vnd) payment,
                  avg(cod_fee_vnd) cod, avg(return_cost_vnd) return_handling, avg(cost_to_serve_vnd) cts,
                  sum(contribution_margin_vnd) / sum(net_revenue_vnd) cm_pct, avg(gmv_vnd) aov
           from marts.fct_order where not is_cancelled''')
comp = cts[['pick_pack', 'last_mile', 'payment', 'cod', 'return_handling']].T[0]
ax = comp.plot(kind='bar', figsize=(8, 4), color='#7c3aed'); ax.set_ylabel('VND / đơn'); ax.set_title('Cơ cấu chi phí phục vụ / đơn')
savefig('05_cost_to_serve')
finding(NB_NAME, f"Chi phí phục vụ TB {cts.cts[0]:,.0f} VND/đơn (last-mile {comp.last_mile/cts.cts[0]*100:.0f}%), bằng {cts.cts[0]/cts.aov[0]*100:.1f}% AOV; biên lợi nhuận góp {cts.cm_pct[0]*100:.1f}% doanh thu thuần.", "fct_order")
"""),
]

build(NB / "05_macro_overview.ipynb", "# 05 · Tổng quan vĩ mô (dữ liệu THẬT: PortWatch, GSCPI, Open-Meteo)", macro)
build(NB / "05_commercial_overview.ipynb", "# 05 · Tổng quan thương mại (dữ liệu vận hành GIẢ LẬP - công ty hư cấu)", commercial)
build(NB / "05_logistics_overview.ipynb", "# 05 · Tổng quan logistics (giả lập, kết hợp mưa thật)", logistics)
print("ok")
