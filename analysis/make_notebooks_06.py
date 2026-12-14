"""Biên soạn 5 notebook Phase 6 - suy luận nhân quả & vòng đời khách hàng (python analysis/make_notebooks_06.py)."""
from pathlib import Path

from nbbuild import build

NB = Path(__file__).parent / "notebooks"
HEAD = ("code", "from logipulse.analysis.plotting import reset_findings, save_param\n"
                "from logipulse.analysis.db import write_table, save_json\nreset_findings(NB_NAME)")

redsea = [HEAD,
    ("md", "## C1. Khi nào tuyến Biển Đỏ gián đoạn? (PortWatch thật: PELT + STL z-score)"),
    ("code", """
from logipulse.analysis import causal as C
ck = q("select chokepoint_code, date, n_total from marts.fct_chokepoint_daily")
ev = C.detect_events(ck)
display(ev.sort_values(['chokepoint_code', 'start_date']))
n = write_table(ev[['chokepoint_code', 'start_date', 'end_date', 'direction', 'magnitude_pct', 'method', 'stl_abs_z_first4w']], 'chokepoint_events')
bab_ev = ev[(ev.chokepoint_code == 'BAB_EL_MANDEB') & (ev.direction == 'drop')].sort_values('magnitude_pct').iloc[0]
cape_ev = ev[(ev.chokepoint_code == 'CAPE_GOOD_HOPE') & (ev.direction == 'surge')].sort_values('start_date').iloc[-1]
finding(NB_NAME, f"PELT phát hiện điểm gãy Bab el-Mandeb tuần {bab_ev.start_date:%d/%m/%Y}: lượt tàu {bab_ev.magnitude_pct:.0f}% so với trung vị 52 tuần trước; Mũi Hảo Vọng tăng {cape_ev.magnitude_pct:+.0f}% từ {cape_ev.start_date:%d/%m/%Y}.", "analytics.chokepoint_events", "thật")
"""),
    ("code", """
ckd = ck.assign(date=pd.to_datetime(ck.date))
fig, ax = plt.subplots(figsize=(11, 4))
for c, col in [('BAB_EL_MANDEB', '#dc2626'), ('CAPE_GOOD_HOPE', '#2563eb'), ('SUEZ', '#ca8a04')]:
    w = ckd[ckd.chokepoint_code == c].set_index('date').n_total.resample('W-MON').mean()
    ax.plot(w.index, w, label=c, color=col)
    for r in ev[ev.chokepoint_code == c].itertuples():
        ax.axvspan(pd.Timestamp(r.start_date), pd.Timestamp(r.end_date), color=col, alpha=0.06)
ax.legend(); ax.set_title('Lượt tàu/tuần và các đoạn bất thường PELT')
savefig('06_chokepoint_events')
"""),
    ("md", "## C2. Gián đoạn làm transit lane EU tăng bao nhiêu? (DiD, event study, placebo)\n"
           "Chế độ gián đoạn được analyst tự định nghĩa từ dữ liệu thật: TB 14 ngày lượt tàu Bab el-Mandeb tại ngày khởi hành thấp hơn baseline 01–10/2023 trên 40%."),
    ("code", """
bab = q("select date, pct_vs_2023_baseline p from marts.fct_chokepoint_daily where chokepoint_code='BAB_EL_MANDEB'")
bab = bab.set_index(pd.to_datetime(bab.date)).p
s = q('''select s.shipment_id, s.lane_id, s.atd, s.booking_date, s.ocean_transit_days, s.container_type,
                s.freight_cost_per_teu_usd, s.gscpi_at_booking, l.base_cost_usd_per_teu, l.is_redsea_exposed,
                pz.portcalls_z z_origin
         from marts.fct_inbound_shipment s join marts.dim_lane l using (lane_id)
         left join marts.fct_port_daily pz on pz.port_code = s.origin_port_code and pz.date = s.atd
         where s.mode <> 'truck' and s.ata_port is not null''')
s['atd'] = pd.to_datetime(s.atd)
s['treated'] = s.is_redsea_exposed.astype(int)
s['post'] = C.disruption_flag(s.atd, bab).values
s['month'] = s.atd.dt.to_period('M').astype(str)
s['cluster'] = s.lane_id + '|' + s.atd.dt.strftime('%G-%V')
s['zpos'] = s.z_origin.fillna(0).clip(lower=0)
dates = s.loc[s.post == 1, 'atd']
post_period = [str(dates.min().date()), str(dates.max().date())]
res = C.did(s, controls='zpos')
display(res)
"""),
    ("code", """
event_date = pd.Timestamp(bab_ev.start_date)
es, pt_p = C.event_study(s, event_date, controls='zpos')
display(es.round(2))
lo_ = es.ci95.apply(lambda v: v[0]); hi_ = es.ci95.apply(lambda v: v[1])
fig, ax = plt.subplots(figsize=(9, 4))
ax.errorbar(es.period, es.estimate, yerr=[es.estimate - lo_, hi_ - es.estimate], fmt='o', capsize=3)
ax.axhline(0, color='grey', lw=0.8); ax.axvline(-0.5, color='k', ls='--', lw=0.8)
ax.set_xlabel('quý so với sự kiện (ref = -1)'); ax.set_ylabel('ngày transit tăng thêm (EU vs đối chứng)')
ax.set_title('Event study: transit lane EU'); savefig('06_event_study_redsea')
# placebo: giả định sự kiện sớm 1 năm, chỉ dùng dữ liệu trước gián đoạn thật
pre = s[s.atd < event_date - pd.Timedelta(days=30)].copy()
pre['post'] = (pre.atd >= event_date - pd.Timedelta(days=365)).astype(int)
plc = C.did(pre, controls='zpos')
display({'placebo': plc, 'parallel_trends_p': pt_p})
"""),
    ("code", """
did_json = {
    'treated_lanes': sorted(s.loc[s.treated == 1, 'lane_id'].unique().tolist()),
    'control_lanes': sorted(s.loc[s.treated == 0, 'lane_id'].unique().tolist()),
    'disruption_rule': 'BAB_EL_MANDEB TB14 ngày < baseline(01-10/2023) - 40% tại ngày atd',
    'pre_period': [str(s.atd.min().date()), str((dates.min() - pd.Timedelta(days=1)).date())],
    'post_period': post_period,
    'estimate_days': res['estimate'], 'ci95': res['ci95'], 'se_cluster_lane_week': res['se'], 'n_shipments': res['n'],
    'controls': ['lane FE', 'month FE', 'max(0, z portcalls cảng xuất)'],
    'parallel_trends_pvalue': pt_p,
    'placebo_event_date': str((event_date - pd.Timedelta(days=365)).date()),
    'placebo_estimate_days': plc['estimate'], 'placebo_ci95': plc['ci95'],
    'event_study': es.to_dict('records'),
}
save_json(did_json, 'phase6/redsea_did.json')
save_param('redsea_diversion_extra_transit_days', res['estimate'], res['ci95'][0], res['ci95'][1],
           'DiD lane EU (L08-L10) vs châu Á/Mỹ, FE lane+tháng, SE cụm lane-tuần', NB_NAME)
finding(NB_NAME, f"DiD: gián đoạn Biển Đỏ làm transit lane EU tăng {res['estimate']:.1f} ngày (CI95 {res['ci95'][0]:.1f}-{res['ci95'][1]:.1f}); placebo sớm 1 năm {plc['estimate']:+.2f} ngày; kiểm định xu hướng song song p={pt_p:.2f}.", "reports/phase6/redsea_did.json", "giả lập + thật")
"""),
    ("md", "## C3. GSCPI tác động cước biển (hồi quy phi tuyến + bootstrap)"),
    ("code", """
b = q('''select s.booking_date, s.freight_cost_per_teu_usd / l.base_cost_usd_per_teu ratio, s.gscpi_at_booking gscpi,
                l.is_redsea_exposed, s.container_type, month(s.booking_date) m
         from marts.fct_inbound_shipment s join marts.dim_lane l using (lane_id) where s.mode <> 'truck' and s.teu > 0''')
b['diverted'] = (b.is_redsea_exposed & (C.disruption_flag(pd.to_datetime(b.booking_date), bab).values == 1)).astype(int)
b['lcl'] = (b.container_type == 'LCL').astype(int)
g = C.gscpi_sensitivity(b, n_boot=200)
display(g)
save_param('gscpi_freight_cost_sensitivity', g['estimate'], g['ci_low'], g['ci_high'],
           'NLS: log(cost/base) = a + log(1+γ·GSCPI_asof) + δ·diverted; bootstrap 200 lần', NB_NAME,
           diversion_cost_multiplier=g['diversion_multiplier'])
fig, ax = plt.subplots(figsize=(8, 4)); ax.scatter(b.gscpi, b.ratio, s=2, alpha=0.2)
xs = np.linspace(b.gscpi.min(), b.gscpi.max(), 50); ax.plot(xs, np.exp(g['intercept']) * (1 + g['estimate'] * xs), color='r')
ax.set_xlabel('GSCPI as-of booking'); ax.set_ylabel('cước/TEU ÷ cước gốc'); ax.set_title('Cước ~ GSCPI (lô không đi vòng + đi vòng)')
savefig('06_gscpi_freight_fit')
finding(NB_NAME, f"Mỗi +1 điểm GSCPI làm cước/TEU tăng {g['estimate']*100:.1f}% so với mức nền (CI95 {g['ci_low']*100:.1f}-{g['ci_high']*100:.1f}%); đi vòng Mũi Hảo Vọng nhân cước ×{g['diversion_multiplier']:.2f}.", "fct_inbound_shipment + fct_gscpi_monthly", "giả lập + thật")
"""),
]

lastmile = [HEAD,
    ("md", "## C4. Mưa làm chậm giao bao nhiêu? (OLS FE zone×service×carrier, HC1)"),
    ("code", """
from logipulse.analysis import causal as C
r = q('''select last_mile_hours, rain_mm_delivery_day rain_mm, zone, service_level, carrier_code
         from marts.fct_parcel where parcel_status='delivered' and attempts = 1 and rain_mm_delivery_day is not null''')
r['bin'] = pd.cut(r.rain_mm, [-0.1, 5, 10, 20, 30, 40, 50, 60, 80, 100, 400])
bm = r.groupby('bin', observed=True).agg(h=('last_mile_hours', 'mean'), rain=('rain_mm', 'mean'), n=('rain_mm', 'size'))
display(bm.round(1))
fig, ax = plt.subplots(figsize=(8, 4)); ax.plot(bm.rain, bm.h, 'o-'); ax.set_xlabel('mưa ngày giao (mm, TB bin)'); ax.set_ylabel('last-mile giờ')
ax.set_title('Kiểm tra tuyến tính theo bin mưa'); savefig('06_rain_bins')
"""),
    ("code", """
rf = C.rain_effect(r, max_rain=80)
display(rf)
save_param('rain_lastmile_delay_hours_per_10mm', rf['estimate'], rf['ci_low'], rf['ci_high'],
           'OLS last_mile_hours ~ rain/10mm + FE zone×service×carrier, kiện giao lần 1, mưa <= 80mm (bin cho thấy bão hòa)', NB_NAME)
finding(NB_NAME, f"Mỗi 10mm mưa tại tỉnh nhận vào ngày giao làm last-mile chậm thêm {rf['estimate']:.2f} giờ (CI95 {rf['ci_low']:.2f}-{rf['ci_high']:.2f}, n={rf['n']:,} kiện).", "fct_parcel + fct_weather_daily", "giả lập + thật")
"""),
    ("md", "## C5. Giao trễ làm giảm rating bao nhiêu?"),
    ("code", """
rv = q('''select rating, is_late_order is_late, is_damaged_order is_damaged from marts.fct_review
          where is_late_order is not null''')
rd = C.rating_drop(rv)
display(rd)
nd = rv[~rv.is_damaged.astype(bool)]
dist = nd.groupby('is_late').rating.value_counts(normalize=True).unstack().round(3)
display(dist)
save_param('late_delivery_rating_drop', rd['estimate'], rd['ci_low'], rd['ci_high'],
           'OLS rating ~ is_late + is_damaged (HC1); đối chiếu phân phối sao', NB_NAME)
m = nd.groupby('is_late').rating.mean()
finding(NB_NAME, f"Đơn giao trễ (không hư hỏng) có rating TB {m[True]:.2f} so với {m[False]:.2f} khi đúng hạn: giảm {rd['estimate']:.2f} sao (CI95 {rd['ci_low']:.2f}-{rd['ci_high']:.2f}); hư hỏng giảm thêm {-rd['damaged_effect']:.2f} sao.", "fct_review + fct_parcel")
"""),
    ("md", "## C7. Mốc cutoff 16:00 - Regression discontinuity"),
    ("code", """
o = q('''select o.minutes_from_cutoff x, date_diff('day', o.order_date, o.promised_delivery_date) promised_days,
                case when p.is_on_time then 1.0 when p.is_on_time is not null then 0.0 end is_on_time, rv.rating
         from marts.fct_order o left join marts.fct_parcel p using (order_id)
         left join marts.fct_review rv using (order_id)''')
x = o.x.to_numpy(float)
h_rot = C.rot_bandwidth(x)
h = 60.0
print('bandwidth ROT (toàn mẫu):', round(h_rot, 1), '-> dùng h =', h, 'phút (gần cutoff, ít thiên lệch hơn)')
dens = C.mccrary_test(x, 0.0, h, 2.0)
display(dens)
outs = {}
for col in ['promised_days', 'is_on_time', 'rating']:
    d = o.dropna(subset=[col])
    outs[col] = C.rdd_local_linear(d.x.to_numpy(float), d[col].astype(float).to_numpy(), 0.0, h)
display(pd.DataFrame(outs).T)
sens = {str(hh): C.rdd_local_linear(x, o.promised_days.to_numpy(float), 0.0, hh)['estimate'] for hh in (30, 45, 60, 90, 120)}
print('độ nhạy bandwidth:', {k: round(v, 3) for k, v in sens.items()})
"""),
    ("code", """
placebos = []
for lab, c in [('14:00', -120.0), ('18:00', 120.0)]:
    side = o[(o.x < 0) if c < 0 else (o.x >= 0)]
    rr = C.rdd_local_linear(side.x.to_numpy(float), side.promised_days.to_numpy(float), c, h)
    placebos.append({'cutoff': lab, 'estimate': rr['estimate'], 'ci95': rr['ci95']})
display(placebos)
bins = o.assign(b=(o.x // 10) * 10).query('-180 <= b < 180').groupby('b').agg(pdays=('promised_days', 'mean'), n=('x', 'size'))
fig, axs = plt.subplots(1, 2, figsize=(12, 4))
axs[0].scatter(bins.index, bins.pdays, s=12); axs[0].axvline(0, color='r'); axs[0].set_title('promised_days theo phút so với 16:00')
axs[1].bar(bins.index, bins.n, width=9); axs[1].axvline(0, color='r'); axs[1].set_title(f'Mật độ đơn (McCrary p={dens["pvalue"]:.2f})')
savefig('06_rdd_cutoff')
rdd = {'running_variable': 'minutes_from_cutoff', 'cutoff': '16:00', 'bandwidth_minutes': h,
       'bandwidth_rot_minutes': h_rot, 'kernel': 'triangular', 'estimator': 'local linear 2 phía, SE HC1',
       'density_test': 'McCrary (2008), bin 2 phút', 'density_test_pvalue': dens['pvalue'],
       'outcomes': outs, 'bandwidth_sensitivity_promised_days': sens, 'placebo_cutoffs': placebos}
save_json(rdd, 'phase6/rdd_cutoff.json')
finding(NB_NAME, f"RDD tại 16:00: ngày cam kết giao nhảy +{outs['promised_days']['estimate']:.2f} ngày (CI95 {outs['promised_days']['ci95'][0]:.2f}-{outs['promised_days']['ci95'][1]:.2f}); OTD thay đổi {outs['is_on_time']['estimate']*100:+.1f} điểm %; mật độ đơn liên tục (McCrary p={dens['pvalue']:.2f}); placebo 14:00/18:00: {placebos[0]['estimate']:+.2f}/{placebos[1]['estimate']:+.2f}.", "reports/phase6/rdd_cutoff.json")
"""),
]

demand = [HEAD,
    ("md", "## C6. Ngày đôi 11.11 tăng đơn bao nhiêu lần? (Negative Binomial GLM)"),
    ("code", """
from logipulse.analysis import causal as C
d = q('''select dd.date, count(o.order_id) orders, any_value(dd.campaign_code) campaign_code
         from marts.dim_date dd join marts.fct_order o on o.order_date = dd.date group by 1 order by 1''')
tab, nb = C.campaign_glm(d)
display(tab.round(3))
print('alpha (overdispersion):', round(float(nb.params['alpha']), 4), ' pseudo-R2:', round(float(nb.prsquared), 3))
"""),
    ("code", """
r = tab.set_index('campaign_code').loc['DD11']
save_param('campaign_1111_demand_multiplier', r.multiplier, r.ci_low, r.ci_high,
           'NB GLM log(orders) ~ xu hướng bậc 2 + thứ + Fourier(3) + dummy chiến dịch', NB_NAME)
fig, ax = plt.subplots(figsize=(9, 4))
t = tab.sort_values('multiplier')
ax.errorbar(t.multiplier, t.campaign_code, xerr=[t.multiplier - t.ci_low, t.ci_high - t.multiplier], fmt='o')
ax.axvline(1, color='grey'); ax.set_xlabel('hệ số nhân số đơn (exp β)'); ax.set_title('Hiệu ứng chiến dịch (NB GLM)')
savefig('06_campaign_multipliers')
tt = tab.set_index('campaign_code')
tet = tt.loc['TETOFF'] if 'TETOFF' in tt.index else tt.sort_values('multiplier').iloc[0]
finding(NB_NAME, f"11.11 làm số đơn gấp {r.multiplier:.2f} lần mức nền cùng thời điểm (CI95 {r.ci_low:.2f}-{r.ci_high:.2f}); giai đoạn thấp nhất ({tet.name}) chỉ còn {tet.multiplier*100:.0f}% mức nền.", "fct_order + dim_date")
"""),
    ("code", """
d['date'] = pd.to_datetime(d.date)
d['fitted'] = nb.predict()
fig, ax = plt.subplots(figsize=(11, 4)); ax.plot(d.date, d.orders, lw=0.5, label='thực tế'); ax.plot(d.date, d.fitted, lw=0.8, label='NB GLM')
ax.legend(); ax.set_title('Số đơn/ngày: thực tế vs mô hình'); savefig('06_demand_glm_fit')
mape = (abs(d.orders - d.fitted) / d.orders).mean()
finding(NB_NAME, f"Mô hình NB GLM giải thích nhu cầu ngày với MAPE {mape*100:.1f}% trên {len(d):,} ngày.", "fct_order")
"""),
]

churn = [HEAD,
    ("md", "## C8. Cohort retention"),
    ("code", """
c = q("select * from marts.agg_cohort_retention")
print(c.cohort_group.unique())
allc = c[c.cohort_group == 'all']
piv = allc.pivot(index='cohort_month', columns='months_since_first', values='retention_rate')
fig, ax = plt.subplots(figsize=(11, 5)); im = ax.imshow(piv.iloc[:, :25].values, aspect='auto', cmap='Blues', vmax=0.3)
ax.set_xlabel('tháng kể từ đơn đầu'); ax.set_ylabel('cohort'); ax.set_yticks(range(0, len(piv), 6)); ax.set_yticklabels([str(x)[:7] for x in piv.index[::6]])
plt.colorbar(im); ax.set_title('Ma trận retention theo cohort tháng'); savefig('06_cohort_heatmap')
def wavg(grp, k):
    x = c[(c.cohort_group == grp) & (c.months_since_first == k)]
    return float(x.active_customers.sum() / x.cohort_size.sum()) if len(x) else None
coh = {'retention_m1': wavg('all', 1), 'retention_m3': wavg('all', 3), 'retention_m6': wavg('all', 6),
       'retention_m12': wavg('all', 12),
       'late_m3': wavg('first_late', 3), 'ontime_m3': wavg('first_on_time', 3)}
if coh['late_m3'] is not None and coh['ontime_m3'] is not None:
    coh['late_vs_ontime_m3_gap_pp'] = (coh['late_m3'] - coh['ontime_m3']) * 100
coh['n_cohorts'] = int(allc.cohort_month.nunique())
coh['notes'] = 'Bình quân gia quyền theo quy mô cohort; nhóm theo đơn đầu trễ/đúng hạn. Cohort 2022 gồm cả khách cũ (mua trước 2022) nên retention cao hơn.'
save_json(coh, 'phase6/cohort.json'); display(coh)
finding(NB_NAME, f"Retention TB tháng 1/3/6: {coh['retention_m1']*100:.1f}%/{coh['retention_m3']*100:.1f}%/{coh['retention_m6']*100:.1f}% trên {coh['n_cohorts']} cohort tháng.", "marts.agg_cohort_retention")
"""),
    ("md", "## C9. Churn: định nghĩa, Kaplan-Meier, Cox, risk ratio 180 ngày, phân loại"),
    ("code", """
o = q('''select o.order_id, o.customer_id, o.order_date, o.order_ts_local, o.gmv_vnd, o.payment_method, o.is_returned,
                o.channel, o.is_cancelled, o.is_first_order, o.ship_to_province_code,
                p.delivered_date, p.is_on_time, p.is_damaged, p.parcel_status, rv.rating,
                c.is_member, c.district_type, c.customer_since, pr.region
         from marts.fct_order o join marts.dim_customer c using (customer_id)
         join marts.dim_province pr on pr.province_code = o.ship_to_province_code
         left join marts.fct_parcel p using (order_id) left join marts.fct_review rv using (order_id)''')
for col in ['order_date', 'delivered_date', 'customer_since']:
    o[col] = pd.to_datetime(o[col])
cut = o.order_date.max()
ok = o[~o.is_cancelled].sort_values('order_ts_local')
gaps = ok.groupby('customer_id').order_date.diff().dt.days.dropna()
p80, p90 = float(gaps.quantile(0.8)), float(gaps.quantile(0.9))
churn_days = int(round(np.clip((p80 + p90) / 2, 60, 365) / 30) * 30)
print('inter-purchase P50/P80/P90:', gaps.quantile(0.5), p80, p90, '-> churn N =', churn_days)
fig, ax = plt.subplots(figsize=(8, 4)); ax.hist(gaps.clip(upper=720), bins=72); ax.axvline(churn_days, color='r')
ax.set_title('Phân phối khoảng cách giữa 2 đơn (ngày)'); savefig('06_interpurchase')
"""),
    ("code", """
from lifelines import KaplanMeierFitter, CoxPHFitter
from lifelines.statistics import proportional_hazard_test
first = o[o.is_first_order & (o.customer_since >= '2022-01-01') & (o.parcel_status == 'delivered')].copy()
nxt = ok[['customer_id', 'order_ts_local', 'order_date']].rename(columns={'order_ts_local': 'ts2', 'order_date': 'd2'})
m = first.merge(nxt, on='customer_id', how='left')
later = m.ts2 > m.order_ts_local
m.loc[~later, ['ts2', 'd2']] = pd.NaT  # chính đơn đầu / đơn trước đó không tính là đơn thứ 2
m = m.sort_values('ts2').groupby('order_id').head(1)
m['event'] = m.d2.notna().astype(int)
m['duration'] = np.where(m.event == 1, (m.d2 - m.order_date).dt.days, (cut - m.order_date).dt.days).clip(min=1)
m['late'] = (~m.is_on_time.astype(bool)).astype(int)
m['damaged'] = m.is_damaged.astype(bool).astype(int); m['member'] = m.is_member.astype(bool).astype(int); m['cod'] = (m.payment_method == 'cod').astype(int)
m = m.join(pd.get_dummies(m.region, prefix='reg', drop_first=True, dtype=int))
kmf = KaplanMeierFitter().fit(m.duration, m.event)
km_med = kmf.median_survival_time_
fig, ax = plt.subplots(figsize=(8, 4))
for v, lab in [(0, 'đơn đầu đúng hạn'), (1, 'đơn đầu trễ')]:
    KaplanMeierFitter().fit(m[m.late == v].duration, m[m.late == v].event, label=lab).plot_survival_function(ax=ax)
ax.set_xlim(0, 720); ax.set_title('Kaplan-Meier: thời gian tới đơn thứ 2'); savefig('06_km_second_order')
covs = ['late', 'damaged', 'member', 'cod'] + [c_ for c_ in m.columns if c_.startswith('reg_')]
cph = CoxPHFitter().fit(m[['duration', 'event'] + covs], 'duration', 'event')
ph = proportional_hazard_test(cph, m[['duration', 'event'] + covs], time_transform='rank')
hr = float(np.exp(cph.params_['late'])); hr_ci = np.exp(cph.confidence_intervals_.loc['late']).tolist()
cph.print_summary(decimals=3, columns=['exp(coef)', 'exp(coef) lower 95%', 'exp(coef) upper 95%', 'p'])
"""),
    ("code", """
import statsmodels.api as sm
import statsmodels.formula.api as smf
rr_df = m[(m.member == 0) & (m.damaged == 0) & (m.order_date <= cut - pd.Timedelta(days=180))].copy()
rr_df['rep180'] = ((rr_df.event == 1) & (rr_df.duration <= 180)).astype(int)
rr_df['cohort'] = rr_df.order_date.dt.to_period('Q').astype(str)
pois = smf.glm('rep180 ~ late + C(cohort) + C(region) + C(channel) + cod', data=rr_df, family=sm.families.Poisson()).fit(cov_type='HC1')
rr = float(np.exp(pois.params['late'])); rr_ci = np.exp(pois.conf_int().loc['late']).tolist()
raw = rr_df.groupby('late').rep180.mean()
save_param('late_first_order_repurchase_ratio_180d', rr, rr_ci[0], rr_ci[1],
           'Modified Poisson (SE robust): mua lại trong 180 ngày ~ đơn đầu trễ + cohort quý + vùng + kênh + COD; khách mới, không member, đơn đầu không hư hỏng', NB_NAME,
           raw_rate_late=float(raw[1]), raw_rate_on_time=float(raw[0]), n=int(len(rr_df)))
finding(NB_NAME, f"Khách mới có đơn đầu giao trễ chỉ mua lại trong 180 ngày với xác suất bằng {rr:.3f} lần nhóm đúng hạn (CI95 {rr_ci[0]:.3f}-{rr_ci[1]:.3f}; thô {raw[1]*100:.1f}% vs {raw[0]*100:.1f}%, n={len(rr_df):,}).", "fct_order + fct_parcel + dim_customer")
finding(NB_NAME, f"Cox PH: hazard mua đơn thứ 2 khi đơn đầu trễ HR={hr:.3f} (CI95 {hr_ci[0]:.3f}-{hr_ci[1]:.3f}); concordance {cph.concordance_index_:.3f}.", "fct_order + fct_parcel")
"""),
    ("code", """
import lightgbm as lgb
from logipulse.analysis import customer as K
from logipulse.config import DATA_DIR
src = ok.assign(is_on_time=ok.is_on_time.astype('boolean'), is_damaged=ok.is_damaged.astype('boolean'),
                is_returned=ok.is_returned.astype(bool), is_member=ok.is_member.astype(bool))
ACTIVE_DAYS = 90  # quần thể: khách đang hoạt động (mua trong 90 ngày trước mốc)
def snap(t0):
    X = K.churn_features(src, t0, active_days=ACTIVE_DAYS)
    y = K.churn_labels(src, X.index, t0, churn_days)
    return X, y
test_t0 = cut - pd.Timedelta(days=churn_days)
train_t0 = [t for t in (cut - pd.Timedelta(days=dd) for dd in (720, 660, 600, 540, 480, 420, 360, 300))
            if t + pd.Timedelta(days=churn_days - 1) < test_t0]  # nhãn của tập train kết thúc trước mốc test
Xs, ys = zip(*[snap(t) for t in train_t0]); Xtr, ytr = pd.concat(Xs), pd.concat(ys)
Xte, yte = snap(test_t0)
clf = lgb.LGBMClassifier(n_estimators=600, learning_rate=0.02, num_leaves=7, min_child_samples=500, subsample=0.8,
                         subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
clf.fit(Xtr, ytr)
p_te = clf.predict_proba(Xte)[:, 1]
auc_m = K.auc(yte, p_te); auc_b = K.auc(yte, Xte.recency_days)
imp = pd.Series(clf.booster_.feature_importance('gain'), index=K.CHURN_FEATURES).sort_values(ascending=False)
display(imp.round(0)); print('AUC model', round(auc_m, 4), 'baseline (recency)', round(auc_b, 4))
Xnow = K.churn_features(src, cut, active_days=100000)
churn_now = pd.Series(clf.predict_proba(Xnow)[:, 1], index=Xnow.index, name='churn_prob_180d')
(DATA_DIR / 'analysis').mkdir(parents=True, exist_ok=True); churn_now.to_frame().to_parquet(DATA_DIR / 'analysis' / 'churn_scores.parquet')
churn = {'churn_definition_days': churn_days,
         'definition_rationale': f'Khách không mua trong N ngày; N lấy quanh P80-P90 của khoảng cách giữa 2 đơn liên tiếp (P80={p80:.0f}, P90={p90:.0f} ngày), làm tròn 30 ngày.',
         'interpurchase_quantiles_days': {'p50': float(gaps.quantile(0.5)), 'p80': p80, 'p90': p90},
         'km_median_days_to_second_order': None if np.isinf(km_med) else float(km_med),
         'km_share_second_order_within_180d': float(1 - kmf.survival_function_at_times(180).iloc[0]),
         'cox': {'covariates': covs, 'hr_first_order_late': hr, 'hr_ci95': hr_ci, 'concordance': float(cph.concordance_index_),
                 'ph_assumption_pvalue': float(ph.summary.loc['late', 'p']), 'n': int(len(m)), 'events': int(m.event.sum())},
         'repurchase_180d_risk_ratio_late_first_order': {'estimate': rr, 'ci95': rr_ci, 'n': int(len(rr_df))},
         'classifier': {'model': 'LightGBM', 'split': 'temporal', 'train_snapshots': [str(t.date()) for t in train_t0],
                        'train_end': str((max(train_t0) + pd.Timedelta(days=churn_days - 1)).date()),
                        'test_start': str(test_t0.date()), 'label': f'không mua trong {churn_days} ngày sau mốc',
                        'population': f'khách có đơn trong {ACTIVE_DAYS} ngày trước mốc (đang hoạt động)',
                        'scoring_note': 'customer_scores chấm điểm mọi khách; với khách đã ngừng mua > 90 ngày, điểm là ngoại suy',
                        'features': K.CHURN_FEATURES, 'auc_model': auc_m, 'auc_baseline': auc_b,
                        'baseline': 'chỉ dùng recency_days', 'n_train': int(len(Xtr)), 'n_test': int(len(Xte)),
                        'top_features': imp.head(5).index.tolist()}}
save_json(churn, 'phase6/churn.json')
finding(NB_NAME, f"Định nghĩa churn = {churn_days} ngày không mua (P80/P90 khoảng cách mua: {p80:.0f}/{p90:.0f} ngày); mô hình LightGBM chia theo thời gian đạt AUC {auc_m:.3f} so với {auc_b:.3f} của baseline chỉ dùng recency.", "reports/phase6/churn.json")
"""),
]

clv = [HEAD,
    ("md", "## C10. CLV: BG/NBD + Gamma-Gamma (tự cài bằng scipy)"),
    ("code", """
from logipulse.analysis import customer as K
o = q("select customer_id, order_date, contribution_margin_vnd value, gmv_vnd from marts.fct_order where not is_cancelled")
o['order_date'] = pd.to_datetime(o.order_date)
cut = o.order_date.max(); hold_days = 180; cal_end = cut - pd.Timedelta(days=hold_days)
s = K.rfm_summary(o, cal_end)
p = K.bgnbd_fit(s.x.values, s.tx.values, s['T'].values)
hold = o[o.order_date > cal_end].groupby('customer_id').size().reindex(s.index).fillna(0)
pred = K.bgnbd_expected(p, hold_days / 7, s.x.values, s.tx.values, s['T'].values)
base = (s.x.values + 1) / np.maximum(s['T'].values, 1) * (hold_days / 7)
mae_m, mae_b = float(np.mean(np.abs(pred - hold.values))), float(np.mean(np.abs(base - hold.values)))
corr = float(np.corrcoef(pred, hold.values)[0, 1])
print(p, mae_m, mae_b, corr)
cmp = pd.DataFrame({'pred': pred, 'actual': hold.values, 'x': s.x.values}).assign(xb=lambda d: d.x.clip(upper=7)).groupby('xb')[['pred', 'actual']].mean()
ax = cmp.plot(kind='bar', figsize=(8, 4)); ax.set_xlabel('số lần mua lặp trong kỳ hiệu chỉnh (7 = 7+)'); ax.set_title('Holdout 180 ngày: BG/NBD dự báo vs thực tế')
savefig('06_bgnbd_holdout')
"""),
    ("code", """
full = K.rfm_summary(o, cut)
pf = K.bgnbd_fit(full.x.values, full.tx.values, full['T'].values)
full['p_alive'] = K.bgnbd_p_alive(pf, full.x, full.tx, full['T'])
full['expected_orders_12m'] = K.bgnbd_expected(pf, 52, full.x, full.tx, full['T'])
rep = full[(full.x > 0) & (full.m > 0)]
gp = K.gg_fit(rep.x.values.astype(float), rep.m.values)
pop_mean = float(o.value.mean())
full['exp_margin'] = K.gg_expected_value(gp, full.x, full.m.where(full.m > 0), pop_mean)
full['clv_12m_vnd'] = full.expected_orders_12m * full.exp_margin
clv = {'model': 'BG/NBD + Gamma-Gamma (MLE scipy, tự cài)', 'unit': 'tuần', 'calibration_end': str(cal_end.date()),
       'holdout_days': hold_days, 'params_bgnbd': {k: float(v) for k, v in p.items()}, 'params_gamma_gamma': {k: float(v) for k, v in gp.items()},
       'mae_model': mae_m, 'mae_baseline': mae_b, 'baseline': 'tốc độ mua lịch sử (x+1)/T × holdout', 'corr_pred_actual': corr,
       'n_customers': int(len(s)), 'clv_12m_total_vnd': float(full.clv_12m_vnd.sum()), 'clv_12m_mean_vnd': float(full.clv_12m_vnd.mean())}
save_json(clv, 'phase6/clv.json')
finding(NB_NAME, f"BG/NBD trên holdout 180 ngày: MAE {mae_m:.3f} đơn/khách so với {mae_b:.3f} của baseline tốc độ lịch sử, tương quan dự báo-thực tế {corr:.2f}; CLV 12 tháng TB {full.clv_12m_vnd.mean():,.0f} VND lợi nhuận góp/khách.", "reports/phase6/clv.json")
"""),
    ("md", "## C11. Phễu: rơi rụng ở đâu, hết hàng & phí ship ảnh hưởng ra sao?"),
    ("code", """
f = q("select channel, device, sum(sessions) s, sum(product_views) v, sum(add_to_cart) c, sum(checkout_start) k, sum(orders_placed) o from marts.fct_funnel_daily group by cube(channel, device)")
def rates(r):
    return {'sessions': int(r.s), 'view_rate': float(r.v / r.s), 'cart_rate': float(r.c / r.v), 'checkout_rate': float(r.k / r.c),
            'purchase_rate': float(r.o / r.k), 'session_conversion': float(r.o / r.s)}
tot = f[f.channel.isna() & f.device.isna()].iloc[0]
by_ch = {r.channel: rates(r) for r in f[f.channel.notna() & f.device.isna()].itertuples()}
by_dev = {r.device: rates(r) for r in f[f.channel.isna() & f.device.notna()].itertuples()}
ss = q("select channel, device, category, saw_stockout, reached_step, shipping_fee_shown_vnd, promised_days_shown from marts.fct_session_sample")
v = ss[ss.saw_stockout.notna()].copy()
v['saw_stockout'] = v.saw_stockout.astype(bool)
v['cart'] = v.reached_step.isin(['add_to_cart', 'checkout_start', 'purchase']).astype(int)
num = den = var = 0.0
for _, g in v.groupby(['channel', 'device', 'category']):
    a = g[g.saw_stockout].cart.sum(); n1 = g.saw_stockout.sum(); b = g[~g.saw_stockout].cart.sum(); n0 = (~g.saw_stockout).sum(); N = len(g)
    if n1 == 0 or n0 == 0:
        continue
    num += a * n0 / N; den += b * n1 / N
    var += (n1 * n0 * (a + b) - a * b * N) / N ** 2
rr = num / den; se = np.sqrt(var / (num * den))
lo, hi = rr * np.exp(-1.96 * se), rr * np.exp(1.96 * se)
drop, drop_lo, drop_hi = 1 - rr, 1 - hi, 1 - lo
save_param('stockout_view_cart_drop', drop, drop_lo, drop_hi,
           'Mantel-Haenszel risk ratio P(add_to_cart | xem SKU hết hàng) / P(... | còn hàng), tầng kênh×thiết bị×ngành, sessions_sample', NB_NAME)
"""),
    ("code", """
import statsmodels.formula.api as smf
k = ss[ss.reached_step.isin(['checkout_start', 'purchase'])].copy()
k['buy'] = (k.reached_step == 'purchase').astype(int); k['fee30k'] = k.shipping_fee_shown_vnd / 30000
k = k.dropna(subset=['fee30k', 'promised_days_shown'])
lg = smf.logit('buy ~ fee30k + promised_days_shown + C(channel)', data=k).fit(disp=0)
fee = {'model': 'logit P(purchase | checkout) ~ phí ship/30k + ngày cam kết + kênh', 'coef_fee_per_30k_vnd': float(lg.params['fee30k']),
       'odds_ratio_fee_per_30k': float(np.exp(lg.params['fee30k'])), 'coef_promised_day': float(lg.params['promised_days_shown']),
       'ci95_fee': np.array(lg.conf_int().loc['fee30k']).tolist(), 'n': int(lg.nobs)}
pp = q('''select count(*) placed, count(p.parcel_id) released,
                 count(p.handover_ts_local) handed_over, count(p.delivered_ts_local) delivered,
                 count(r.review_id) reviewed
          from marts.fct_order o left join marts.fct_parcel p using (order_id) left join marts.fct_review r using (order_id)''').iloc[0]
steps = ['placed', 'released', 'handed_over', 'delivered', 'reviewed']
post = {'steps': steps, 'counts': [int(pp[c_]) for c_ in steps]}
post['rates_vs_placed'] = [c_ / post['counts'][0] for c_ in post['counts']]
fun = {'overall': rates(tot), 'by_channel': by_ch, 'by_device': by_dev,
       'stockout_effect': {'method': 'Mantel-Haenszel RR, tầng kênh×thiết bị×ngành', 'cart_rate_stockout': float(v[v.saw_stockout].cart.mean()),
                           'cart_rate_in_stock': float(v[~v.saw_stockout].cart.mean()), 'risk_ratio': float(rr), 'relative_drop': float(drop),
                           'ci95_drop': [float(drop_lo), float(drop_hi)], 'n_views': int(len(v))},
       'fee_effect': fee, 'post_purchase_funnel': post}
save_json(fun, 'phase6/funnel.json')
x_ = pd.Series({s_: fun['overall'][s_] for s_ in ['view_rate', 'cart_rate', 'checkout_rate', 'purchase_rate']})
ax = (x_ * 100).plot(kind='bar', figsize=(7, 4), color='#0891b2'); ax.set_ylabel('% chuyển bước'); ax.set_title('Tỷ lệ chuyển từng bước phễu'); savefig('06_funnel_steps')
finding(NB_NAME, f"Xem SKU đang hết hàng làm xác suất thêm giỏ giảm {drop*100:.1f}% (CI95 {drop_lo*100:.1f}-{drop_hi*100:.1f}%; {fun['stockout_effect']['cart_rate_stockout']*100:.1f}% vs {fun['stockout_effect']['cart_rate_in_stock']*100:.1f}%); bước view→giỏ chỉ giữ {fun['overall']['cart_rate']*100:.1f}% lượt xem.", "reports/phase6/funnel.json")
finding(NB_NAME, f"Mỗi +30.000 VND phí ship hiển thị làm odds hoàn tất thanh toán nhân {fee['odds_ratio_fee_per_30k']:.2f}; thêm 1 ngày cam kết giao: hệ số logit {fee['coef_promised_day']:+.3f}.", "fct_session_sample")
"""),
    ("md", "## C12. Phân khúc khách hàng (RFM + đặc trưng trải nghiệm logistics, K-means)"),
    ("code", """
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
cf = q('''select o.customer_id, max(o.order_date) last, count(*) frequency, sum(o.gmv_vnd) monetary,
                 avg(case when p.is_on_time is null then null when p.is_on_time then 0.0 else 1.0 end) late_share,
                 avg(case when o.payment_method='cod' then 1.0 else 0 end) cod_share,
                 avg(case when p.zone='remote' then 1.0 else 0 end) remote_share
          from marts.fct_order o left join marts.fct_parcel p using (order_id) where not o.is_cancelled group by 1''')
cf['recency_days'] = (cut - pd.to_datetime(cf['last'])).dt.days
cf['late_share'] = cf.late_share.fillna(cf.late_share.mean())
feats = ['recency_days', 'frequency', 'monetary', 'late_share', 'cod_share', 'remote_share']
Z = cf[feats].astype(float).copy()
for c_ in ['recency_days', 'frequency', 'monetary']:
    Z[c_] = np.log1p(Z[c_])
Zs = StandardScaler().fit_transform(Z)
rng = np.random.default_rng(0); samp = rng.choice(len(Zs), min(20000, len(Zs)), replace=False)
scores = {}
for kk in range(3, 9):
    km = KMeans(kk, n_init=5, random_state=0).fit(Zs[samp]); scores[kk] = float(silhouette_score(Zs[samp], km.labels_, sample_size=8000, random_state=0))
k_best = max(scores, key=scores.get); print({k_: round(v_, 3) for k_, v_ in scores.items()}, '-> k =', k_best)
km = KMeans(k_best, n_init=10, random_state=0).fit(Zs); cf['cluster_id'] = km.labels_
prof = cf.groupby('cluster_id')[feats].mean(); prof['size'] = cf.cluster_id.value_counts()
display(prof.round(2))
"""),
    ("code", """
def name_cluster(r):
    if r.late_share > prof.late_share.mean() + 0.5 * prof.late_share.std() and r.late_share > 0.3:
        return 'Bị giao trễ - cần cứu vãn'
    if r.remote_share > 0.5:
        return 'Vùng xa'
    if r.frequency >= prof.frequency.max() * 0.8:
        return 'Trung thành giá trị cao'
    if r.recency_days > 540:
        return 'Ngủ đông'
    if r.cod_share > 0.7:
        return 'Ưa COD'
    return 'Mới/thỉnh thoảng'
names = {}
for cid, r in prof.sort_values('frequency', ascending=False).iterrows():
    nm = base_nm = name_cluster(r); i = 2
    while nm in names.values():
        nm = f'{base_nm} {i}'; i += 1
    names[cid] = nm
cf['cluster_name'] = cf.cluster_id.map(names)
actions = {'Bị giao trễ - cần cứu vãn': 'Voucher xin lỗi + ưu tiên express cho đơn kế tiếp', 'Vùng xa': 'Gom chuyến, hãng giao vùng xa, cam kết ngày thực tế',
           'Trung thành giá trị cao': 'Membership, early access ngày đôi', 'Ngủ đông': 'Win-back email/app push có điều kiện',
           'Ưa COD': 'Khuyến khích trả trước (giảm phí ship) để giảm giao thất bại', 'Mới/thỉnh thoảng': 'Nurture đơn thứ 2 trong 60 ngày'}
segs = [{'cluster_id': int(cid), 'name': names[cid], 'size': int(r['size']), 'share': float(r['size'] / len(cf)),
         'profile': {f_: float(r[f_]) for f_ in feats}, 'action': actions.get(names[cid].rstrip(' 0123456789'), 'Theo dõi')}
        for cid, r in prof.iterrows()]
seg = {'method': 'K-means trên đặc trưng chuẩn hóa (log RFM + tỷ lệ trễ/COD/vùng xa)', 'features': feats, 'k': int(k_best),
       'silhouette': float(scores[k_best]), 'silhouette_by_k': {str(k_): float(v_) for k_, v_ in scores.items()}, 'segments': segs}
save_json(seg, 'phase6/segmentation.json'); display(pd.DataFrame(segs)[['name', 'size', 'share']])
ax = prof[['late_share', 'cod_share', 'remote_share']].rename(index=names).plot(kind='bar', figsize=(10, 4)); ax.set_title('Hồ sơ phân khúc')
savefig('06_segments_profile')
big = max(segs, key=lambda d_: d_['size'])
finding(NB_NAME, f"K-means chọn k={k_best} (silhouette {scores[k_best]:.2f}); phân khúc lớn nhất '{big['name']}' chiếm {big['share']*100:.1f}% khách.", "reports/phase6/segmentation.json")
"""),
    ("code", """
from logipulse.config import DATA_DIR
cs = cf.set_index('customer_id')[['recency_days', 'frequency', 'monetary', 'cluster_id', 'cluster_name']].rename(columns={'monetary': 'monetary_vnd'})
cs['rfm_segment'] = K.rfm_segment(cs.recency_days, cs.frequency, cs.monetary_vnd)
cs = cs.join(full[['p_alive', 'expected_orders_12m', 'clv_12m_vnd']])
ch = pd.read_parquet(DATA_DIR / 'analysis' / 'churn_scores.parquet')
cs = cs.join(ch).reset_index()
cs['recency_days'] = cs.recency_days.astype(int); cs['frequency'] = cs.frequency.astype(int); cs['cluster_id'] = cs.cluster_id.astype(int)
n = write_table(cs[['customer_id', 'recency_days', 'frequency', 'monetary_vnd', 'rfm_segment', 'cluster_id', 'cluster_name',
                    'p_alive', 'expected_orders_12m', 'clv_12m_vnd', 'churn_prob_180d']], 'customer_scores')
print(n, 'khách -> analytics.customer_scores'); display(cs.rfm_segment.value_counts())
atrisk = cs[cs.rfm_segment.isin(["At Risk", "Can't Lose"])]
finding(NB_NAME, f"{len(atrisk):,} khách thuộc nhóm RFM At Risk/Can't Lose nắm {atrisk.clv_12m_vnd.sum()/cs.clv_12m_vnd.sum()*100:.1f}% CLV 12 tháng dự kiến - ưu tiên win-back.", "analytics.customer_scores")
"""),
]

build(NB / "06_redsea_disruption.ipynb", "# 06 · Gián đoạn Biển Đỏ: phát hiện sự kiện, DiD, cước (thật + giả lập)", redsea)
build(NB / "06_lastmile_experience_rdd.ipynb", "# 06 · Mưa, trễ hạn, rating và RDD tại cutoff 16:00", lastmile)
build(NB / "06_demand_campaigns.ipynb", "# 06 · Nhu cầu & chiến dịch: NB GLM", demand)
build(NB / "06_cohort_churn.ipynb", "# 06 · Cohort, churn (KM, Cox, risk ratio, phân loại)", churn)
build(NB / "06_customer_clv_funnel_segments.ipynb", "# 06 · CLV (BG/NBD), phễu, phân khúc khách hàng", clv)
print("ok")
