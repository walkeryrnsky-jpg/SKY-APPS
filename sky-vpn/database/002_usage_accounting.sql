-- SKY VPN Stage 9: trusted, replay-resistant gateway usage accounting.
-- Apply only after reviewing the schema and confirming the intended Supabase project.
-- This migration does not create a public ingestion endpoint or deploy a gateway agent.

create extension if not exists pgcrypto;

-- A device must be linked to the entitlement that authorizes its tunnel.
alter table public.sky_vpn_devices
  add column if not exists entitlement_id uuid
  references public.sky_vpn_entitlements(id) on delete restrict;

create index if not exists sky_vpn_devices_entitlement_status_idx
  on public.sky_vpn_devices(entitlement_id, status);

-- One latest cumulative counter snapshot per device. Gateway sequence numbers
-- must increase monotonically and must not reset during a device's lifetime.
create table if not exists public.sky_vpn_usage_cursors (
  device_id uuid primary key references public.sky_vpn_devices(id) on delete cascade,
  last_sequence bigint not null check (last_sequence >= 0),
  rx_total_bytes bigint not null check (rx_total_bytes >= 0),
  tx_total_bytes bigint not null check (tx_total_bytes >= 0),
  last_event_id uuid not null,
  observed_at timestamptz not null,
  updated_at timestamptz not null default now()
);

alter table public.sky_vpn_usage_events
  drop constraint if exists sky_vpn_usage_events_device_id_observed_at_key;

alter table public.sky_vpn_usage_events
  add column if not exists gateway_event_id uuid,
  add column if not exists counter_sequence bigint,
  add column if not exists gateway_rx_total_bytes bigint,
  add column if not exists gateway_tx_total_bytes bigint;

create unique index if not exists sky_vpn_usage_gateway_event_id_uidx
  on public.sky_vpn_usage_events(gateway_event_id)
  where gateway_event_id is not null;

create unique index if not exists sky_vpn_usage_device_sequence_uidx
  on public.sky_vpn_usage_events(device_id, counter_sequence)
  where device_id is not null and counter_sequence is not null;

-- Durable revoke outbox. A separate gateway worker must consume these commands;
-- writing a row does NOT itself disconnect a live WireGuard peer.
create table if not exists public.sky_vpn_gateway_commands (
  id uuid primary key default gen_random_uuid(),
  gateway_id uuid references public.sky_vpn_gateways(id),
  device_id uuid not null references public.sky_vpn_devices(id) on delete cascade,
  command_type text not null check (command_type in ('revoke_peer')),
  reason text not null check (reason in ('quota_exhausted','entitlement_expired','admin_revoked')),
  status text not null default 'pending'
    check (status in ('pending','processing','completed','failed')),
  created_at timestamptz not null default now(),
  completed_at timestamptz
);

create unique index if not exists sky_vpn_gateway_commands_one_pending_revoke
  on public.sky_vpn_gateway_commands(device_id, command_type)
  where status in ('pending','processing');

alter table public.sky_vpn_usage_cursors enable row level security;
alter table public.sky_vpn_gateway_commands enable row level security;

revoke all on public.sky_vpn_usage_cursors, public.sky_vpn_gateway_commands
  from anon, authenticated;
revoke all on public.sky_vpn_usage_cursors, public.sky_vpn_gateway_commands
  from public;

grant select, insert, update, delete on public.sky_vpn_usage_cursors to service_role;
grant select, insert, update, delete on public.sky_vpn_gateway_commands to service_role;
grant select, insert on public.sky_vpn_usage_events to service_role;
grant select, update on public.sky_vpn_devices, public.sky_vpn_entitlements to service_role;

-- Invoked only by a trusted gateway-ingestion service using the service_role.
-- The caller must authenticate the gateway before calling this database routine.
-- All deltas, idempotency checks, quota updates and revoke enqueueing are atomic.
drop function if exists public.sky_vpn_record_gateway_usage(uuid, uuid, bigint, bigint, bigint, timestamptz);

create function public.sky_vpn_record_gateway_usage(
  p_event_id uuid,
  p_gateway_id uuid,
  p_device_id uuid,
  p_sequence bigint,
  p_rx_total_bytes bigint,
  p_tx_total_bytes bigint,
  p_observed_at timestamptz
)
returns table (
  accepted boolean,
  duplicate boolean,
  rx_delta_bytes bigint,
  tx_delta_bytes bigint,
  entitlement_used_bytes bigint,
  entitlement_status text,
  revoke_queued boolean
)
language plpgsql
security invoker
set search_path = pg_catalog, public
as $$
declare
  v_device public.sky_vpn_devices%rowtype;
  v_entitlement public.sky_vpn_entitlements%rowtype;
  v_cursor public.sky_vpn_usage_cursors%rowtype;
  v_rx_delta bigint;
  v_tx_delta bigint;
  v_new_used bigint;
  v_new_status text;
  v_revoke boolean := false;
begin
  if p_event_id is null or p_gateway_id is null or p_device_id is null or p_sequence is null
     or p_sequence < 1 or p_rx_total_bytes is null or p_rx_total_bytes < 0
     or p_tx_total_bytes is null or p_tx_total_bytes < 0
     or p_observed_at is null then
    raise exception 'Invalid gateway usage snapshot';
  end if;

  if p_observed_at > now() + interval '5 minutes'
     or p_observed_at < now() - interval '24 hours' then
    raise exception 'Gateway observation timestamp is outside the accepted window';
  end if;

  select * into v_device
    from public.sky_vpn_devices
    where id = p_device_id
    for update;

  if not found or v_device.status <> 'active' or v_device.entitlement_id is null
     or v_device.gateway_id is distinct from p_gateway_id then
    raise exception 'Device is not active on this gateway or has no linked entitlement';
  end if;

  if exists (
    select 1 from public.sky_vpn_usage_events e
    where e.gateway_event_id = p_event_id
  ) then
    return query select false, true, 0::bigint, 0::bigint,
      null::bigint, null::text, false;
    return;
  end if;

  select * into v_entitlement
    from public.sky_vpn_entitlements
    where id = v_device.entitlement_id
    for update;

  if not found then
    raise exception 'Device entitlement was not found';
  end if;
  if v_entitlement.status <> 'active' then
    raise exception 'Device entitlement is not active';
  end if;

  select * into v_cursor
    from public.sky_vpn_usage_cursors
    where device_id = p_device_id
    for update;

  if found then
    if p_sequence <= v_cursor.last_sequence then
      raise exception 'Stale or replayed gateway sequence';
    end if;
    if p_rx_total_bytes < v_cursor.rx_total_bytes
       or p_tx_total_bytes < v_cursor.tx_total_bytes then
      raise exception 'Gateway cumulative counters decreased; refusing unsafe accounting';
    end if;
    v_rx_delta := p_rx_total_bytes - v_cursor.rx_total_bytes;
    v_tx_delta := p_tx_total_bytes - v_cursor.tx_total_bytes;
  else
    v_rx_delta := p_rx_total_bytes;
    v_tx_delta := p_tx_total_bytes;
  end if;

  insert into public.sky_vpn_usage_events(
    entitlement_id, device_id, rx_bytes, tx_bytes, observed_at, source,
    gateway_event_id, counter_sequence,
    gateway_rx_total_bytes, gateway_tx_total_bytes
  ) values (
    v_entitlement.id, p_device_id, v_rx_delta, v_tx_delta, p_observed_at,
    'authenticated_gateway', p_event_id, p_sequence,
    p_rx_total_bytes, p_tx_total_bytes
  );

  insert into public.sky_vpn_usage_cursors(
    device_id, last_sequence, rx_total_bytes, tx_total_bytes,
    last_event_id, observed_at, updated_at
  ) values (
    p_device_id, p_sequence, p_rx_total_bytes, p_tx_total_bytes,
    p_event_id, p_observed_at, now()
  )
  on conflict (device_id) do update set
    last_sequence = excluded.last_sequence,
    rx_total_bytes = excluded.rx_total_bytes,
    tx_total_bytes = excluded.tx_total_bytes,
    last_event_id = excluded.last_event_id,
    observed_at = excluded.observed_at,
    updated_at = now();

  v_new_used := least(
    v_entitlement.quota_bytes::numeric,
    v_entitlement.used_bytes::numeric + v_rx_delta::numeric + v_tx_delta::numeric
  )::bigint;
  v_new_status := v_entitlement.status;

  if v_entitlement.status = 'active' and v_entitlement.expires_at <= now() then
    v_new_status := 'expired';
    v_revoke := true;
  elsif v_entitlement.status = 'active' and v_new_used >= v_entitlement.quota_bytes then
    v_new_status := 'exhausted';
    v_revoke := true;
  end if;

  update public.sky_vpn_entitlements
    set used_bytes = v_new_used, status = v_new_status
    where id = v_entitlement.id;

  if v_revoke then
    insert into public.sky_vpn_gateway_commands(
      gateway_id, device_id, command_type, reason
    ) values (
      v_device.gateway_id, p_device_id, 'revoke_peer',
      case when v_new_status = 'expired'
        then 'entitlement_expired' else 'quota_exhausted' end
    )
    on conflict (device_id, command_type)
      where status in ('pending','processing')
      do nothing;
  end if;

  return query select true, false, v_rx_delta, v_tx_delta,
    v_new_used, v_new_status, v_revoke;
end;
$$;

revoke all on function public.sky_vpn_record_gateway_usage(
  uuid, uuid, uuid, bigint, bigint, bigint, timestamptz
) from public, anon, authenticated;
grant execute on function public.sky_vpn_record_gateway_usage(
  uuid, uuid, uuid, bigint, bigint, bigint, timestamptz
) to service_role;

comment on function public.sky_vpn_record_gateway_usage(
  uuid, uuid, uuid, bigint, bigint, bigint, timestamptz
) is 'Trusted gateway-only cumulative WireGuard counter ingestion; caller must authenticate gateway identity before invocation.';
