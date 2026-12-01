-- Leak table: how far common shortcuts are from what was known (SPEC section 13).

-- One row per (cik, item, ddate): the first version in a filing for that very period, with the
-- duration of the item's clock. first_* and last_* describe the key over the whole store.
create or replace function core.leak_facts(ciks int[])
returns table (
  cik int,
  item text,
  ddate date,
  qtrs smallint,
  is_annual boolean,
  first_value numeric,
  first_known date,
  last_value numeric,
  last_since date
)
language sql
stable
parallel safe
as $$
  with current_period as (
    select distinct on (o.cik, o.item, o.ddate)
      o.cik,
      o.item,
      o.ddate,
      o.qtrs,
      o.is_annual
    from (
      select
        v.cik,
        v.item,
        v.ddate,
        v.qtrs,
        v.known_date,
        v.accepted,
        v.adsh,
        i.clock,
        f.form like '10-K%' as is_annual,
        max(v.qtrs) over (partition by v.filing_id, v.item) as longest
      from core.fact_version v
      join core.filing_clock f on f.filing_id = v.filing_id
        and f.period = v.ddate
      join ref.item i on i.item = v.item
      where v.cik = any (leak_facts.ciks)
    ) o
    where o.qtrs = case o.clock
      when 'I' then 0
      when 'Q' then case when o.is_annual then 4 else 1 end
      when 'Y' then nullif(o.longest, 0)
    end
    order by o.cik, o.item, o.ddate, o.known_date, o.accepted, o.adsh
  )
  select
    p.cik,
    p.item,
    p.ddate,
    p.qtrs,
    p.is_annual,
    first_version.value,
    a.first_known,
    a.value,
    a.value_since
  from current_period p
  join core.as_of('infinity', leak_facts.ciks) a on a.cik = p.cik
    and a.item = p.item
    and a.ddate = p.ddate
    and a.qtrs = p.qtrs
  cross join lateral (
    select v.value
    from core.fact_version v
    where v.cik = p.cik
      and v.item = p.item
      and v.ddate = p.ddate
      and v.qtrs = p.qtrs
    order by v.known_date, v.accepted, v.adsh
    limit 1
  ) first_version
$$;

-- One row per clock. A fact is the answer of a visibility rule from the day it becomes visible
-- until the first day on which a fact with a later period end is visible.
create or replace function core.leak_table(ciks int[], d0 date, d1 date)
returns table (
  clock text,
  cells bigint,
  differ bigint,
  early_period bigint,
  late_period bigint,
  other_value bigint,
  facts bigint,
  early_facts bigint,
  median_days_early numeric,
  p90_days_early numeric
)
language sql
stable
parallel safe
as $$
  with facts as materialized (
    select
      f.cik,
      f.item,
      f.ddate,
      f.qtrs,
      f.first_value,
      f.first_known,
      f.last_value,
      f.last_since,
      f.ddate + case when f.is_annual then 90 else 45 end as deadline
    from core.leak_facts(leak_table.ciks) f
  ),
  spans as (
    select
      f.cik,
      min(f.known_date) as first_day,
      max(f.known_date) + 92 as last_day
    from core.filing_clock f
    where f.cik = any (leak_table.ciks)
    group by f.cik
  ),
  shown as (
    select
      f.cik,
      f.item,
      f.ddate,
      f.qtrs,
      f.first_value,
      f.last_value,
      r.rule,
      r.visible,
      min(r.visible) over (
        partition by f.cik, f.item, r.rule
        order by f.ddate
        rows between 1 following and unbounded following
      ) as replaced
    from facts f
    cross join lateral (
      values ('known', f.first_known), ('period', f.ddate), ('deadline', f.deadline)
    ) r (rule, visible)
  ),
  answers as (
    select
      s.cik,
      s.item,
      month_ends.t,
      s.rule,
      s.ddate,
      coalesce(version_now.value, s.first_value) as value,
      s.last_value
    from shown s
    join spans c on c.cik = s.cik
    cross join lateral (
      select core.month_end(g.month_start::date, 0) as t
      from generate_series(
        date_trunc('month', greatest(s.visible, c.first_day, leak_table.d0)::timestamp),
        least(s.replaced - 1, c.last_day, leak_table.d1)::timestamp,
        interval '1 month'
      ) g (month_start)
    ) month_ends
    left join lateral (
      select v.value
      from core.fact_version v
      where v.cik = s.cik
        and v.item = s.item
        and v.ddate = s.ddate
        and v.qtrs = s.qtrs
        and v.known_date <= month_ends.t
      order by v.known_date desc, v.accepted desc, v.adsh desc
      limit 1
    ) version_now on true
    where month_ends.t <= least(s.replaced - 1, c.last_day, leak_table.d1)
      and leak_table.d0 <= leak_table.d1
  ),
  grid as (
    select
      a.cik,
      a.item,
      a.t,
      max(a.ddate) filter (where a.rule = 'known') as known_ddate,
      max(a.value) filter (where a.rule = 'known') as known_value,
      max(a.last_value) filter (where a.rule = 'known') as known_last,
      max(a.ddate) filter (where a.rule = 'period') as period_ddate,
      max(a.value) filter (where a.rule = 'period') as period_value,
      max(a.last_value) filter (where a.rule = 'period') as period_last,
      max(a.ddate) filter (where a.rule = 'deadline') as deadline_ddate,
      max(a.value) filter (where a.rule = 'deadline') as deadline_value
    from answers a
    group by a.cik, a.item, a.t
  ),
  compared as (
    select
      c.clock,
      count(*) filter (where c.ddate > g.known_ddate or g.known_ddate is null) as early_period,
      count(*) filter (where c.ddate < g.known_ddate or c.ddate is null) as late_period,
      count(*) filter (
        where c.ddate = g.known_ddate and c.value <> g.known_value
      ) as other_value,
      count(*) filter (
        where (c.ddate, c.value) is distinct from (g.known_ddate, g.known_value)
      ) as differ,
      count(*) as cells
    from grid g
    cross join lateral (
      values
        ('period_end', g.period_ddate, g.period_value),
        ('plus_45_90', g.deadline_ddate, g.deadline_value),
        ('latest_value', g.known_ddate, g.known_last),
        ('both', g.period_ddate, g.period_last)
    ) c (clock, ddate, value)
    where g.known_ddate is not null
      or c.ddate is not null
    group by c.clock
  ),
  days as (
    select
      c.clock,
      count(*) as facts,
      count(*) filter (where c.early) as early_facts,
      percentile_cont(0.5) within group (order by c.days) filter (where c.early) as median_days,
      percentile_cont(0.9) within group (order by c.days) filter (where c.early) as p90_days
    from facts f
    cross join lateral (
      values
        ('period_end', f.first_known - f.ddate, f.first_known > f.ddate),
        ('plus_45_90', f.first_known - f.deadline, f.first_known > f.deadline),
        ('latest_value', f.last_since - f.first_known, f.last_value <> f.first_value),
        ('both', f.first_known - f.ddate, f.first_known > f.ddate)
    ) c (clock, days, early)
    group by c.clock
  )
  select
    k.clock,
    coalesce(m.cells, 0),
    coalesce(m.differ, 0),
    coalesce(m.early_period, 0),
    coalesce(m.late_period, 0),
    coalesce(m.other_value, 0),
    coalesce(d.facts, 0),
    coalesce(d.early_facts, 0),
    d.median_days::numeric,
    d.p90_days::numeric
  from (
    values (1, 'period_end'), (2, 'plus_45_90'), (3, 'latest_value'), (4, 'both')
  ) k (position, clock)
  left join compared m on m.clock = k.clock
  left join days d on d.clock = k.clock
  order by k.position
$$;
