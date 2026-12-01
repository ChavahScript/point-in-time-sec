-- Trailing twelve months of a flow item (SPEC section 11).

create or replace function core.ttm(t date, ciks int[], the_item text)
returns table (
  cik int,
  ddate date,
  value numeric,
  method text,
  rollforward numeric,
  basis_break boolean,
  reason text
)
language sql
stable
parallel safe
as $$
  with listed as (
    select
      q.cik,
      q.fq,
      q.ddate,
      q.value
    from core.quarters(ttm.t, ttm.ciks) q
    join ref.item i on i.item = q.item
    where q.item = ttm.the_item
      and i.kind = 'F'
      and (q.reason is null or q.reason in ('missing_ytd', 'basis_unknown'))
  ),
  latest as (
    select distinct on (l.cik)
      l.cik,
      l.fq,
      l.ddate
    from listed l
    order by l.cik, l.ddate desc
  ),
  four as (
    select
      e.cik,
      case when count(l.value) = 4 then sum(l.value) end as total
    from latest e
    join listed l on l.cik = e.cik
      and l.ddate in (
        e.ddate,
        core.month_end(e.ddate, -3),
        core.month_end(e.ddate, -6),
        core.month_end(e.ddate, -9)
      )
    where e.fq < 4
    group by e.cik
  ),
  parts as (
    select
      e.cik,
      e.fq,
      e.ddate,
      f.total,
      (
        select a.value
        from core.answer_on(
          ttm.t, e.cik, ttm.the_item, core.month_end(e.ddate, -3 * (e.fq % 4)), 4
        ) a
      ) as year_value,
      (
        select a.value
        from core.answer_on(ttm.t, e.cik, ttm.the_item, e.ddate, e.fq) a
      ) as ytd,
      (
        select a.value
        from core.answer_on(ttm.t, e.cik, ttm.the_item, core.month_end(e.ddate, -12), e.fq) a
      ) as prior_ytd
    from latest e
    left join four f on f.cik = e.cik
  )
  select
    p.cik,
    p.ddate,
    case when p.fq = 4 then p.year_value else p.total end,
    case when p.fq = 4 then 'fy' when p.total is not null then 'sum4' end,
    case when p.fq < 4 and p.total is not null then p.year_value + p.ytd - p.prior_ytd end,
    case
      when p.fq = 4 then false
      when p.total is not null
        then coalesce(p.year_value + p.ytd - p.prior_ytd <> p.total, false)
    end,
    case when p.fq < 4 and p.total is null then 'missing_quarter' end
  from parts p
$$;
