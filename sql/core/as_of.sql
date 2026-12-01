-- Known-at rule, versions and as_of (SPEC sections 5, 7 and 8).
-- Needs ref.closed_day, ref.item_tag, raw.filing and raw.num (sql/schema).
-- The two views are refreshed after every load, filing_clock first (DM-5):
--   refresh materialized view core.filing_clock;
--   refresh materialized view core.fact_version;
--   analyze core.filing_clock, core.fact_version;

create schema if not exists core;

-- The month end that lies the given number of months after d (negative: before).
create or replace function core.month_end(d date, months int)
returns date
language sql
immutable
parallel safe
as $$
  select (
    date_trunc('month', month_end.d::timestamp)
    + make_interval(months => month_end.months + 1)
    - interval '1 day'
  )::date
$$;

-- First Monday to Friday after d that is not in ref.closed_day. Null gives null.
create or replace function core.next_open_day(d date)
returns date
language sql
stable
parallel safe
as $$
  with recursive walk (day) as (
    select next_open_day.d + 1
    union all
    select w.day + 1
    from walk w
    where extract(isodow from w.day) > 5
      or exists (select 1 from ref.closed_day c where c.day = w.day)
  )
  select max(w.day)
  from walk w
$$;

-- KA-1 to KA-6. greatest() skips nulls, so a null argument is tested first.
create or replace function core.known_date(accepted timestamp, filed date)
returns date
language sql
stable
parallel safe
as $$
  select case
    when known_date.accepted is null or known_date.filed is null then null
    else greatest(
      case
        when known_date.accepted::time < time '17:30'
          and extract(isodow from known_date.accepted) <= 5
          and not exists (
            select 1 from ref.closed_day c where c.day = known_date.accepted::date
          )
        then known_date.accepted::date
        else core.next_open_day(known_date.accepted::date)
      end,
      known_date.filed
    )
  end
$$;

-- One row per filing. known_date is computed here, once per filing, and not per number.
create materialized view if not exists core.filing_clock as
select
  f.filing_id,
  f.adsh,
  f.cik,
  f.form,
  f.period,
  f.fye,
  f.filed,
  f.accepted,
  core.known_date(f.accepted, f.filed) as known_date
from raw.filing f;

create unique index if not exists filing_clock_filing_id
  on core.filing_clock (filing_id);
create unique index if not exists filing_clock_order
  on core.filing_clock (cik, known_date, accepted, adsh);

-- One row per version: the number of the best-ranked tag that the filing has (IT-1).
create materialized view if not exists core.fact_version as
select
  c.cik,
  b.item,
  b.ddate,
  b.qtrs,
  b.value,
  b.filing_id,
  c.known_date,
  c.accepted,
  c.adsh
from (
  select distinct on (n.filing_id, it.item, n.ddate, n.qtrs)
    n.filing_id,
    it.item,
    n.ddate,
    n.qtrs,
    n.value
  from raw.num n
  join ref.item_tag it on it.tag = n.tag
  order by n.filing_id, it.item, n.ddate, n.qtrs, it.rank
) b
join core.filing_clock c on c.filing_id = b.filing_id;

create unique index if not exists fact_version_order
  on core.fact_version (cik, item, ddate, qtrs, known_date, accepted, adsh);

-- What had been reported by the end of t (AO-1 to AO-9). The date and the companies are
-- applied in the first step. Not strict and not volatile, so it is inlined (AO-8).
create or replace function core.as_of(t date, ciks int[])
returns table (
  cik int,
  item text,
  ddate date,
  qtrs smallint,
  value numeric,
  adsh char(20),
  known_date date,
  value_since date,
  first_known date,
  n_versions int
)
language sql
stable
parallel safe
as $$
  select
    k.cik,
    k.item,
    k.ddate,
    k.qtrs,
    max(k.value) filter (where k.newest),
    max(k.adsh) filter (where k.newest),
    max(k.known_date),
    max(k.known_date) filter (where k.changed),
    min(k.known_date),
    count(*)::int
  from (
    select
      v.cik,
      v.item,
      v.ddate,
      v.qtrs,
      v.value,
      v.adsh,
      v.known_date,
      lag(v.value) over versions is distinct from v.value as changed,
      lead(v.adsh) over versions is null as newest
    from core.fact_version v
    where v.known_date <= as_of.t
      and v.cik = any (as_of.ciks)
    window versions as (
      partition by v.cik, v.item, v.ddate, v.qtrs
      order by v.known_date, v.accepted, v.adsh
    )
  ) k
  group by k.cik, k.item, k.ddate, k.qtrs
$$;

-- The as_of answer for one key, by index. No known version gives no row.
create or replace function core.answer_on(
  t date, the_cik int, the_item text, the_ddate date, the_qtrs int
)
returns table (value numeric, value_since date)
language sql
stable
parallel safe
as $$
  select
    max(k.value) filter (where k.newest),
    max(k.known_date) filter (where k.changed)
  from (
    select
      v.value,
      v.known_date,
      lag(v.value) over versions is distinct from v.value as changed,
      lead(v.adsh) over versions is null as newest
    from core.fact_version v
    where v.cik = answer_on.the_cik
      and v.item = answer_on.the_item
      and v.ddate = answer_on.the_ddate
      and v.qtrs = answer_on.the_qtrs
      and v.known_date <= answer_on.t
    window versions as (order by v.known_date, v.accepted, v.adsh)
  ) k
  having count(*) > 0
$$;
