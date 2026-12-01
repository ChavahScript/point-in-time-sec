-- Reference and raw tables (SPEC 5). Files of this folder are applied once and never edited
-- after that: a change of a table is a new file with a higher number.

create table ref.closed_day (
  day    date not null,
  reason text not null,
  source text not null,
  constraint closed_day_pkey primary key (day),
  constraint closed_day_weekday check (extract(isodow from day) between 1 and 5)
);

create table ref.item (
  item  text    not null,
  kind  char(1) not null,
  clock char(1) not null,
  constraint item_pkey primary key (item),
  constraint item_kind_check check (kind in ('F', 'S')),
  constraint item_clock_check check (clock in ('Q', 'Y', 'I'))
);

create table ref.item_tag (
  item text     not null,
  rank smallint not null,
  tag  text     not null,
  constraint item_tag_pkey primary key (item, rank),
  constraint item_tag_tag_key unique (tag),
  constraint item_tag_item_fkey foreign key (item) references ref.item (item)
);

create table raw.batch (
  batch_id   int generated always as identity,
  source     text        not null,
  name       text        not null,
  url        text        not null,
  sha256     char(64)    not null,
  bytes      bigint      not null,
  fetched_at timestamptz not null,
  loaded_at  timestamptz not null default now(),
  counts     jsonb       not null,
  constraint batch_pkey primary key (batch_id),
  constraint batch_source_check check (source in ('fsds', 'companyfacts', 'fixture')),
  constraint batch_source_name_sha256_key unique (source, name, sha256)
);

-- accepted is the New York wall clock, without a time zone (SPEC 4.3, 16).
create table raw.filing (
  filing_id          int generated always as identity,
  adsh               char(20)  not null,
  cik                int       not null,
  name               text      not null,
  sic                smallint,
  countryba          char(2),
  afs                text,
  fye                char(4),
  form               text      not null,
  period             date      not null,
  filed              date      not null,
  accepted           timestamp not null,
  accepted_precision char(1)   not null,
  nciks              smallint  not null,
  batch_id           int       not null,
  constraint filing_pkey primary key (filing_id),
  constraint filing_adsh_key unique (adsh),
  constraint filing_accepted_precision_check check (accepted_precision in ('m', 's')),
  constraint filing_batch_id_fkey foreign key (batch_id) references raw.batch (batch_id)
);

create index filing_cik_idx on raw.filing (cik);

create index filing_batch_id_idx on raw.filing (batch_id);

create table raw.num (
  filing_id int            not null,
  tag       text           not null,
  ddate     date           not null,
  qtrs      smallint       not null,
  value     numeric(28, 4) not null,
  constraint num_pkey primary key (filing_id, tag, ddate, qtrs),
  constraint num_qtrs_check check (qtrs between 0 and 4),
  constraint num_filing_id_fkey foreign key (filing_id) references raw.filing (filing_id)
);
