-- Cohorts (SPEC section 18). Everything is evaluated with facts known at the cohort date s.
--   select * from report.cohort('2026-09-30');
--   select * from report.cohort_counts('2026-09-30');
--   select report.cohort_build('2026-09-30');   -- stores both in the two tables below
-- The tables are derived: after db migrate has built this schema again, build the cohorts again.

create schema if not exists report;

create table if not exists report.cohort_member (
  cohort_date date    not null,
  cik         int     not null,
  name        text    not null,
  sic         int     not null,
  sector      text    not null,
  size_group  text    not null,
  revenue     numeric not null,
  digest      text    not null,
  constraint cohort_member_pkey primary key (cohort_date, cik)
);

create table if not exists report.cohort_count (
  cohort_date date   not null,
  outcome     text   not null,
  companies   bigint not null,
  constraint cohort_count_pkey primary key (cohort_date, outcome)
);

create or replace function report.cohort_digest(cik int)
returns text
language sql
immutable
parallel safe
as $$
  select encode(
    sha256(convert_to(lpad(cohort_digest.cik::text, 10, '0') || ':as-filed-cohort-v1', 'UTF8')),
    'hex'
  )
$$;

-- First match wins.
create or replace function report.sector(sic int)
returns text
language sql
immutable
parallel safe
as $$
  select case
    when sector.sic is null then null
    when sector.sic between 2833 and 2836 then 'health'
    when sector.sic between 3841 and 3851 then 'health'
    when sector.sic between 8000 and 8099 then 'health'
    when sector.sic = 8731 then 'health'
    when sector.sic between 3570 and 3579 then 'technology'
    when sector.sic between 3660 and 3699 then 'technology'
    when sector.sic between 7370 and 7379 then 'technology'
    when sector.sic between 1000 and 1799 then 'mining_construction'
    when sector.sic between 2000 and 3199 then 'manufacturing_nondurable'
    when sector.sic between 3200 and 3999 then 'manufacturing_durable'
    when sector.sic between 4000 and 4999 then 'transport_utilities'
    when sector.sic between 5000 and 5999 then 'trade'
    else 'services_other'
  end
$$;

-- One row per company with a filing known at s. failed is the first rule that it fails, or
-- null. CO-1 and CO-6 look at form 10-K only, not at amendments or transition reports.
-- CO-2 is guaranteed by the load filter. Quarters are derived only where CO-1 holds.
create or replace function report.cohort_candidates(s date)
returns table (
  cik int,
  name text,
  sic int,
  sector text,
  revenue numeric,
  digest text,
  failed text
)
language sql
stable
parallel safe
as $$
  with latest_filing as (
    select distinct on (c.cik)
      c.cik,
      f.name,
      f.sic
    from core.filing_clock c
    join raw.filing f on f.filing_id = c.filing_id
    where c.known_date <= cohort_candidates.s
    order by c.cik, c.known_date desc, c.accepted desc, c.adsh desc
  ),
  latest_10k as (
    select distinct on (c.cik)
      c.cik,
      c.known_date,
      f.nciks
    from core.filing_clock c
    join raw.filing f on f.filing_id = c.filing_id
    where c.known_date <= cohort_candidates.s
      and c.form = '10-K'
    order by c.cik, c.known_date desc, c.accepted desc, c.adsh desc
  ),
  quarters as materialized (
    select
      k.cik,
      q.ddate,
      q.value,
      q.reason,
      max(q.ddate) over (partition by k.cik) as last_listed,
      max(q.ddate) filter (where q.value is not null) over (partition by k.cik) as last_value
    from latest_10k k
    cross join lateral core.quarters(cohort_candidates.s, array[k.cik]) q
    where k.known_date > core.month_end(cohort_candidates.s, -15)
      and q.item = 'revenue'
  ),
  measured as (
    select
      q.cik,
      count(*) filter (
        where q.reason is not null and q.ddate > core.month_end(q.last_listed, -36)
      ) as refused,
      count(*) filter (
        where q.value is not null and q.ddate > core.month_end(q.last_value, -36)
      ) as known,
      min(q.value) filter (where q.ddate > core.month_end(q.last_value, -36)) as lowest,
      sum(q.value) filter (where q.ddate > core.month_end(q.last_value, -12)) as revenue,
      max(q.last_value) as last_value
    from quarters q
    group by q.cik
  )
  select
    f.cik,
    f.name,
    f.sic::int,
    report.sector(f.sic::int),
    m.revenue,
    report.cohort_digest(f.cik),
    case
      when k.known_date is null then 'CO-1'
      when k.known_date <= core.month_end(cohort_candidates.s, -15) then 'CO-1'
      when m.refused > 0 then 'CO-3'
      when m.known is distinct from 12 then 'CO-4'
      when cohort_candidates.s - m.last_value > 150 then 'CO-4'
      when m.revenue < 100000000 or m.lowest <= 0 then 'CO-5'
      when k.nciks <> 1 then 'CO-6'
    end
  from latest_filing f
  left join latest_10k k on k.cik = f.cik
  left join measured m on m.cik = f.cik
$$;

-- The first max_companies eligible companies in digest order, with terciles by revenue.
create or replace function report.cohort(s date, max_companies int default 300)
returns table (
  cik int,
  name text,
  sic int,
  sector text,
  size_group text,
  revenue numeric,
  digest text
)
language sql
stable
parallel safe
as $$
  select
    p.cik,
    p.name,
    p.sic,
    p.sector,
    (array['small', 'mid', 'large'])[ntile(3) over (order by p.revenue, p.cik)],
    p.revenue,
    p.digest
  from (
    select
      c.cik,
      c.name,
      c.sic,
      c.sector,
      c.revenue,
      c.digest
    from report.cohort_candidates(cohort.s) c
    where c.failed is null
    order by c.digest
    limit cohort.max_companies
  ) p
  order by p.digest
$$;

-- Number eligible, and number that fail each rule first.
create or replace function report.cohort_counts(s date)
returns table (outcome text, companies bigint)
language sql
stable
parallel safe
as $$
  select
    o.outcome,
    count(c.cik)
  from (
    values ('eligible'), ('CO-1'), ('CO-3'), ('CO-4'), ('CO-5'), ('CO-6')
  ) o (outcome)
  left join report.cohort_candidates(cohort_counts.s) c
    on coalesce(c.failed, 'eligible') = o.outcome
  group by o.outcome
$$;

-- Stores the cohort of one date and its counts. Returns the number of companies in it.
create or replace function report.cohort_build(s date, max_companies int default 300)
returns bigint
language plpgsql
volatile
as $$
declare
  n bigint;
begin
  delete from report.cohort_member m where m.cohort_date = s;
  delete from report.cohort_count c where c.cohort_date = s;
  insert into report.cohort_member
    (cohort_date, cik, name, sic, sector, size_group, revenue, digest)
  select s, c.cik, c.name, c.sic, c.sector, c.size_group, c.revenue, c.digest
  from report.cohort(s, max_companies) c;
  get diagnostics n = row_count;
  insert into report.cohort_count (cohort_date, outcome, companies)
  select s, c.outcome, c.companies
  from report.cohort_counts(s) c;
  return n;
end
$$;
