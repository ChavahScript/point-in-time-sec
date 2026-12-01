-- Inputs of the panel (SPEC section 19). Features and labels are computed in src/asfiled/panel.py.

-- What was known at t about the quarters of the four items that the features use.
-- first_known and known_date belong to the number of 10.1 (the longer one of a subtraction).
create or replace function report.panel_quarters(t date, ciks int[])
returns table (
  cik int,
  item text,
  ddate date,
  fy int,
  fq int,
  value numeric,
  reason text,
  first_known date,
  known_date date
)
language sql
stable
parallel safe
as $$
  select
    q.cik,
    q.item,
    q.ddate,
    q.fy,
    q.fq,
    q.value,
    q.reason,
    a.first_known,
    a.known_date
  from core.quarters(panel_quarters.t, panel_quarters.ciks) q
  join ref.item i on i.item = q.item
  left join core.as_of(panel_quarters.t, panel_quarters.ciks) a on a.cik = q.cik
    and a.item = q.item
    and a.ddate = q.ddate
    and a.qtrs = case
      when i.kind = 'S' then 0
      when q.method = 'reported' then 1
      when q.method in ('ytd_diff', 'fy_minus_ytd3') then q.fq
    end
  where q.item in ('revenue', 'operating_income', 'receivables', 'inventory')
$$;

-- Per company and quarter end: the first day on which the discrete revenue had a value, up to
-- the day given, and that value. It can change only on a day on which a filing becomes known.
create or replace function report.first_known_revenue(ciks int[], through date)
returns table (cik int, ddate date, label_known date, value numeric)
language sql
stable
parallel safe
as $$
  select distinct on (d.cik, q.ddate)
    d.cik,
    q.ddate,
    d.known_date,
    q.value
  from (
    select distinct
      c.cik,
      c.known_date
    from core.filing_clock c
    where c.cik = any (first_known_revenue.ciks)
      and c.known_date <= first_known_revenue.through
  ) d
  cross join lateral core.quarters(d.known_date, array[d.cik]) q
  where q.item = 'revenue'
    and q.value is not null
  order by d.cik, q.ddate, d.known_date
$$;
