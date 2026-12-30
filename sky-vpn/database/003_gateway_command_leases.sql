-- SKY VPN Stage 13: leased, atomic gateway command claims.
-- Apply after 001_sky_vpn_accounts_and_usage.sql and 002_usage_accounting.sql.

alter table public.sky_vpn_gateway_commands
  add column if not exists claimed_at timestamptz,
  add column if not exists attempt_count integer not null default 0
    check (attempt_count >= 0);

create index if not exists sky_vpn_gateway_commands_claim_idx
  on public.sky_vpn_gateway_commands(gateway_id, status, created_at);

create or replace function public.sky_vpn_claim_gateway_commands(
  p_gateway_id uuid,
  p_limit integer default 20
)
returns setof public.sky_vpn_gateway_commands
language plpgsql
security invoker
set search_path = pg_catalog, public
as $$
begin
  if p_gateway_id is null then
    raise exception 'Gateway ID is required';
  end if;

  return query
  with candidates as (
    select c.id
    from public.sky_vpn_gateway_commands c
    where c.gateway_id = p_gateway_id
      and c.command_type = 'revoke_peer'
      and (
        c.status = 'pending'
        or (c.status = 'processing'
            and c.claimed_at < now() - interval '5 minutes')
      )
    order by c.created_at asc
    for update skip locked
    limit least(greatest(coalesce(p_limit, 20), 1), 50)
  )
  update public.sky_vpn_gateway_commands c
    set status = 'processing',
        claimed_at = now(),
        attempt_count = c.attempt_count + 1
    from candidates
    where c.id = candidates.id
    returning c.*;
end;
$$;

revoke all on function public.sky_vpn_claim_gateway_commands(uuid, integer)
  from public, anon, authenticated;
grant execute on function public.sky_vpn_claim_gateway_commands(uuid, integer)
  to service_role;

comment on function public.sky_vpn_claim_gateway_commands(uuid, integer)
  is 'Atomically leases pending or stale processing revoke commands to one authenticated gateway; stale leases expire after five minutes.';
