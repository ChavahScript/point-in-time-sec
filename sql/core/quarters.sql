-- Fiscal calendar, refusals and discrete quarters (SPEC sections 9 and 10).

-- One row per company with a filing known at t: the month of its fiscal year end (FC-1),
-- or no_fye or fye_changed. A fye that does not start with a month counts as none.
create or replace function core.fiscal_calendar(t date, ciks int[])
returns table (cik int, fye_month int, code text)
language sql
stable
parallel safe
as $$
  select
    c.cik,
    c.fye_month,
    case
      when c.fye_month is null then 'no_fye'
      when c.n_months > 1 or c.transition then 'fye_changed'
    end
  from (
    select
      f.cik,
      (
        array_agg(f.fye_month order by f.known_date desc, f.accepted desc, f.adsh desc)
        filter (where f.fye_month is not null)
      )[1] as fye_month,
      count(distinct f.fye_month) filter (where f.recent) as n_months,
      coalesce(
        bool_or(f.form in ('10-KT', '10-KT/A', '10-QT', '10-QT/A')) filter (where f.recent),
        false
      ) as transition
    from (
      select
        k.cik,
        k.form,
        k.known_date,
        k.accepted,
        k.adsh,
        case when k.fye ~ '^(0[1-9]|1[0-2])' then left(k.fye, 2)::int end as fye_month,
        k.period > core.month_end(max(k.period) over (partition by k.cik), -24) as recent
      from core.filing_clock k
      where k.known_date <= fiscal_calendar.t
        and k.cik = any (fiscal_calendar.ciks)
    ) f
    group by f.cik
  ) c
$$;

-- The test of QT-8 for a longer number (the_ddate, the_qtrs) and a day: the number changed on
-- that day, and the shorter number known on it is the one that went with the earlier answer.
create or replace function core.restated_alone(
  the_day date, the_cik int, the_item text, the_ddate date, the_qtrs int
)
returns boolean
language sql
stable
parallel safe
as $$
  select exists (
    select 1
    from core.answer_on(the_day, the_cik, the_item, the_ddate, the_qtrs) long_now
    join core.answer_on(the_day - 1, the_cik, the_item, the_ddate, the_qtrs) long_before
      on long_before.value <> long_now.value
    cross join core.answer_on(
      the_day, the_cik, the_item, core.month_end(the_ddate, -3), the_qtrs - 1
    ) short_now
    cross join lateral core.answer_on(
      long_before.value_since, the_cik, the_item, core.month_end(the_ddate, -3), the_qtrs - 1
    ) short_before
    where short_before.value = short_now.value
  )
$$;

-- The shorter number of a subtraction is looked up as known on the longer one's value_since
-- (QT-3). A null short_qtrs finds nothing.
create or replace function core.quarters(t date, ciks int[])
returns table (
  cik int,
  item text,
  fy int,
  fq int,
  ddate date,
  value numeric,
  method text,
  value_since date,
  mixed_basis boolean,
  reason text
)
language sql
stable
parallel safe
as $$
  with placed as (
    select
      n.cik,
      n.item,
      i.kind,
      n.ddate,
      n.qtrs,
      n.value,
      n.value_since,
      n.first_known,
      c.fye_month,
      (extract(month from n.ddate)::int - c.fye_month + 12) % 12 as months_after_fye,
      c.code
    from core.as_of(quarters.t, quarters.ciks) n
    join ref.item i on i.item = n.item
    join core.fiscal_calendar(quarters.t, quarters.ciks) c on c.cik = n.cik
  ),
  labelled as (
    select
      p.cik,
      p.item,
      p.kind,
      p.ddate,
      p.qtrs,
      p.value,
      p.value_since,
      p.first_known,
      extract(year from p.ddate)::int
        + (extract(month from p.ddate)::int > p.fye_month)::int as fy,
      case p.months_after_fye when 0 then 4 when 3 then 1 when 6 then 2 when 9 then 3 end as fq,
      coalesce(
        p.code,
        case when p.months_after_fye not in (0, 3, 6, 9) then 'off_calendar' end
      ) as code
    from placed p
  ),
  usable as (
    select
      l.cik,
      l.item,
      l.ddate,
      l.qtrs,
      l.value,
      l.value_since,
      l.first_known,
      l.fy,
      l.fq,
      l.code,
      case
        when l.code is not null then 'refused'
        when l.kind = 'S' and l.qtrs = 0 then 'reported'
        when l.kind = 'F' and l.fq < 4 and l.qtrs = 1 then 'reported'
        when l.kind = 'F' and l.fq in (2, 3) and l.qtrs = l.fq then 'ytd_diff'
        when l.kind = 'F' and l.fq = 4 and l.qtrs = 4 then 'fy_minus_ytd3'
      end as method
    from labelled l
  ),
  chosen as (
    select distinct on (u.cik, u.item, u.ddate)
      u.cik,
      u.item,
      u.ddate,
      u.qtrs,
      u.value,
      u.value_since,
      u.first_known,
      u.fy,
      u.fq,
      u.code,
      u.method,
      core.month_end(u.ddate, -3) as short_ddate,
      case when u.method in ('ytd_diff', 'fy_minus_ytd3') then u.qtrs - 1 end as short_qtrs
    from usable u
    where u.method is not null
    order by u.cik, u.item, u.ddate, u.method = 'reported' desc
  ),
  judged as (
    select
      h.cik,
      h.item,
      h.fy,
      h.fq,
      h.ddate,
      h.value,
      h.value_since,
      h.method,
      short_used.value as short_used,
      short_now.value as short_now,
      case
        when h.code is not null then h.code
        when h.method = 'reported' then null
        when short_used.value is null then 'missing_ytd'
        when h.first_known < h.value_since
          and core.restated_alone(h.value_since, h.cik, h.item, h.ddate, h.qtrs)
          then 'basis_unknown'
        when h.first_known = h.value_since
          and h.method = 'fy_minus_ytd3'
          and core.restated_alone(
            h.value_since, h.cik, h.item, core.month_end(h.ddate, -12), h.qtrs
          )
          then 'basis_unknown'
      end as reason
    from chosen h
    left join lateral core.answer_on(
      h.value_since, h.cik, h.item, h.short_ddate, h.short_qtrs
    ) short_used on true
    left join lateral core.answer_on(
      quarters.t, h.cik, h.item, h.short_ddate, h.short_qtrs
    ) short_now on true
  )
  select
    j.cik,
    j.item,
    case when j.method <> 'refused' then j.fy end,
    case when j.method <> 'refused' then j.fq end,
    j.ddate,
    case
      when j.reason is not null then null
      when j.method = 'reported' then j.value
      else j.value - j.short_used
    end,
    nullif(j.method, 'refused'),
    case when j.method <> 'refused' then j.value_since end,
    j.reason is null and j.method <> 'reported' and j.short_now <> j.short_used,
    j.reason
  from judged j
$$;
