-- 2026_11_edition_pub_date.sql
--
-- Adds the EDITION publication date to preorder.preorder_run, and exposes it
-- on vw_run_state as columns 23-24. APPLIED as migrations
-- `preorder_run_edition_pub_date` and `run_state_edition_pub_date`.
--
-- WHY
-- ---
-- Cross-service contract C3: edelweiss-service's verifier compares our
-- effective_pub_date against Edelweiss, and since the 2026-11-24 ruling that
-- field carries the reissue AVAILABILITY date, so a reissue diverges by years
-- for ever. The agreed fix is for the verifier to compare a reissue against its
-- own edition date instead of skipping it. That needs the edition date stored,
-- which is this.
--
-- THE THREE DATES, SETTLED
-- ------------------------
-- Septime had three candidate dates in circulation. They are three different
-- kinds of thing, not a three-way conflict:
--
--   2021-08-25  preorder_run.run_started_on — the first recorded order. NOT a
--               publication date, and never was; the note said so.
--   2021-10-20  OUR pub_date metafield before the retired override moved
--               effective_pub_date to 2025-09-30.
--   2021-11-10  EDELWEISS's publication date for ISBN 9781838662202.
--
-- Edelweiss wins. It is the authority on publication dates — that is the
-- premise of the verifier that raised the question.
--
-- A FINDING WORTH KEEPING: both titles carried a stale pub date for years and
-- nothing caught it. Ours said 2018-10-12 against Edelweiss's 2018-10-25
-- (13 days) and 2021-10-20 against 2021-11-10 (21 days). Septime's drift hid
-- behind the override: it moved effective_pub_date to 2025-09-30, after which
-- the title sat as historical_preorder, and the verifier only checks
-- active_preorder. Retiring the override (Move 1) removed that mask.
--
-- EDITION, NOT RUN
-- ----------------
-- edition_pub_date is a property of the EDITION. A same-ISBN reprint is the
-- same edition, so every run of a product carries the same value; both runs of
-- both titles are populated identically here. It lives on preorder_run rather
-- than on the product so that a future reissue under a NEW ISBN — which would
-- be a different edition, and arguably a different product — has somewhere to
-- put its own date.
--
-- Seeding from Edelweiss makes the verifier's first comparison pass trivially.
-- That is intended: thereafter it detects Edelweiss CHANGING its record, and it
-- removes the blind spot that excluding reissues outright would leave.
--
-- Reverse with:
--   alter table preorder.preorder_run
--       drop column if exists edition_pub_date,
--       drop column if exists edition_pub_date_source;
--   then re-apply 2026_11_preorder_run.sql to restore the 22-column view.

alter table preorder.preorder_run
    add column if not exists edition_pub_date        date,
    add column if not exists edition_pub_date_source text;

comment on column preorder.preorder_run.edition_pub_date is
    'The EDITION''s publication date — what Edelweiss should report for this ISBN. A property of the edition, not of the run: a same-ISBN reprint carries the same value on every run. Distinct from run_started_on (when the run opened) and from product_status.effective_pub_date (which for a reissue is the availability date).';
comment on column preorder.preorder_run.edition_pub_date_source is
    'Provenance of edition_pub_date. Edelweiss is authoritative for publication dates; that is the premise of the edelweiss-service verifier.';

update preorder.preorder_run
set edition_pub_date = '2018-10-25',
    edition_pub_date_source = 'edelweiss 2026-11-30 (ISBN 9780714876023); our own record said 2018-10-12, 13 days earlier and never flagged'
where product_id = 5238867361925;

update preorder.preorder_run
set edition_pub_date = '2021-11-10',
    edition_pub_date_source = 'edelweiss 2026-11-30 (ISBN 9781838662202); our own record said 2021-10-20, 21 days earlier and never flagged'
where product_id = 6598890029189;

update preorder.preorder_run
set note = 'First recorded order (backfill); run_started_on is NOT a pub date. '
           'Edition published 2021-11-10 per Edelweiss. Our pub_date metafield '
           'said 2021-10-20 and was never corrected: the retired override moved '
           'effective_pub_date to 2025-09-30, after which the title sat as '
           'historical_preorder, and the verifier only checks active_preorder — '
           'so a 21-day drift stayed hidden. Lifecycle closed 2026-03-31.'
where product_id = 6598890029189 and run_no = 1;

update preorder.preorder_run
set note = 'Original publication, edition published 2018-10-25 per Edelweiss '
           '(our own record said 2018-10-12). Predates this system: no ledger or '
           'snapshot history exists, so prior-run figures are unavailable rather '
           'than zero.'
where product_id = 5238867361925 and run_no = 1;

-- --------------------------------------------------------------------------
-- vw_run_state: columns 1-22 unchanged in position; 23-24 appended.
-- --------------------------------------------------------------------------

create or replace view preorder.vw_run_state as
with declared as (
    -- The current declared run is the highest run_no per product.
    select distinct on (product_id)
        product_id,
        run_no          as current_run_no,
        run_started_on  as current_run_started_on,
        edition_pub_date as current_run_edition_pub_date
    from preorder.preorder_run
    order by product_id, run_no desc
),
prior_declared as (
    -- The run immediately before the current one.
    select distinct on (r.product_id)
        r.product_id,
        r.run_no          as prior_run_no,
        r.run_started_on  as prior_run_started_on,
        r.label           as prior_run_label,
        r.note            as prior_run_note,
        r.predates_system as prior_run_predates_system,
        r.edition_pub_date as prior_run_edition_pub_date
    from preorder.preorder_run r
    join declared d
      on d.product_id = r.product_id
     and r.run_no < d.current_run_no
    order by r.product_id, r.run_no desc
),
boundary as (
    select
        ps.product_id,
        ps.metadata_snapshot ->> 'title'   as title,
        ps.metadata_snapshot ->> 'isbn'    as isbn,
        ps.status                          as classification,
        ps.effective_pub_date,
        ls.lifecycle_closed_at,
        ls.presale_commitment_total,
        (ps.metadata_snapshot ->> 'inventory')::integer as inventory_unclamped,
        d.current_run_no,
        d.current_run_edition_pub_date,
        pd.prior_run_edition_pub_date,
        pd.prior_run_no,
        pd.prior_run_label,
        pd.prior_run_note,
        pd.prior_run_predates_system,
        -- A declared run beats the derived signal. The derived one stays as a
        -- fallback so an undeclared reissue with a recorded closed run is still
        -- caught, which is how Septime was found in the first place.
        (
            pd.product_id is not null
            or (
                ls.lifecycle_closed_at is not null
                and ps.effective_pub_date is not null
                and ps.effective_pub_date > ls.lifecycle_closed_at::date
            )
        ) as has_prior_closed_run,
        case
            when d.product_id is not null then 'declared'
            when ls.lifecycle_closed_at is not null
                 and ps.effective_pub_date is not null
                 and ps.effective_pub_date > ls.lifecycle_closed_at::date then 'derived'
            else 'none'
        end as run_source,
        -- The scoping instant for current-run figures.
        --   declared -> ET midnight of run_started_on
        --   derived  -> the prior lifecycle's closure
        --   none     -> null, meaning all history
        -- `::timestamp AT TIME ZONE` interprets a naive timestamp IN New York
        -- and yields timestamptz, which is the correct direction. Note
        -- vw_live_presale_metrics casts to timestamptz FIRST and then applies
        -- AT TIME ZONE, which strips the zone instead; do not copy that.
        case
            when d.current_run_started_on is not null
                then (d.current_run_started_on::timestamp at time zone 'America/New_York')
            when ls.lifecycle_closed_at is not null
                 and ps.effective_pub_date is not null
                 and ps.effective_pub_date > ls.lifecycle_closed_at::date
                then ls.lifecycle_closed_at
        end as current_run_from
    from preorder.product_status ps
    left join preorder.lifecycle_snapshot ls on ls.product_id = ps.product_id
    left join declared d                     on d.product_id  = ps.product_id
    left join prior_declared pd              on pd.product_id = ps.product_id
    where ps.status <> 'not_a_preorder_product'
),
per_line as (
    -- Netted per LINE, never per order: per-order netting hides a live line
    -- beside a shipped one, which is the Landmine 14 shape.
    select
        b.product_id,
        cl.order_id,
        cl.line_item_id,
        sum(cl.delta_qty) as net
    from boundary b
    join preorder.commitment_ledger cl
        on cl.product_id = b.product_id
    where cl.topic in ('orders/create', 'orders/fulfilled', 'refunds/create')
      and (b.current_run_from is null or cl.occurred_at >= b.current_run_from)
    group by b.product_id, cl.order_id, cl.line_item_id
),
current_run as (
    select
        product_id,
        count(*) filter (where net > 0)                      as open_lines,
        coalesce(sum(net) filter (where net > 0), 0)::bigint as open_units,
        count(distinct order_id) filter (where net > 0)      as open_orders,
        count(*) filter (where net < 0)                      as orphan_lines
    from per_line
    group by product_id
),
reporting as (
    select
        rs.product_id,
        bool_or(rs.nyt_uploaded_at is not null) as ever_reported,
        max(rs.released_at)                     as last_released_at,
        max(rs.nyt_uploaded_at)                 as last_uploaded_at
    from preorder.release_state rs
    group by rs.product_id
)
select
    b.product_id,
    b.title,
    b.isbn,
    b.classification,
    b.effective_pub_date,

    b.has_prior_closed_run,
    b.lifecycle_closed_at,
    b.current_run_from as current_run_started_at,

    -- Null unless there is a prior run, so these cannot be rendered as current.
    -- Also null when the prior run predates the system: unavailable, not zero.
    case
        when not b.has_prior_closed_run then null
        when coalesce(b.prior_run_predates_system, false) then null
        else b.presale_commitment_total
    end as prior_run_presale_total,
    -- Null, not false, when the prior run predates the system: we cannot say it
    -- was unreported, only that we have no record either way.
    case
        when not b.has_prior_closed_run then null
        when coalesce(b.prior_run_predates_system, false) then null
        else coalesce(r.ever_reported, false)
    end as prior_run_reported,

    coalesce(c.open_lines, 0)   as current_run_open_lines,
    coalesce(c.open_units, 0)   as current_run_open_units,
    coalesce(c.open_orders, 0)  as current_run_open_orders,

    case
        when b.has_prior_closed_run then
            coalesce(r.last_uploaded_at > b.current_run_from, false)
        else coalesce(r.ever_reported, false)
    end as current_run_reported,

    coalesce(c.orphan_lines, 0) as orphan_lines,

    b.inventory_unclamped,

    -- Added 2026-11-24 with preorder_run. Existing columns above are unchanged.
    b.run_source,
    b.current_run_no,
    b.prior_run_no,
    b.prior_run_label,
    b.prior_run_note,
    coalesce(b.prior_run_predates_system, false) as prior_run_predates_system,

    -- Added 2026-11-30: the EDITION's publication date, what Edelweiss should
    -- report for this ISBN. Columns 1-22 are unchanged in position.
    b.current_run_edition_pub_date,
    b.prior_run_edition_pub_date
from boundary b
left join current_run c on c.product_id = b.product_id
left join reporting   r on r.product_id = b.product_id;

comment on view preorder.vw_run_state is
    'Run-aware read surface. Declaration-first: preorder.preorder_run wins, with the closed-lifecycle signal as a fallback. run_source says which. current_run_edition_pub_date is the EDITION pub date Edelweiss should report, distinct from effective_pub_date which for a reissue is the availability date. See DOCS_STATUS Landmine 20 and contract C3.';
