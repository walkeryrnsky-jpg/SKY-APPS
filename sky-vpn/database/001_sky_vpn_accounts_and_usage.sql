-- SKY VPN Stage 4: account, entitlement, gateway and usage schema.
-- All privileged writes must be performed by a trusted backend using service credentials.
-- Never place a service-role key in the browser or Android app.

create extension if not exists pgcrypto;

create table if not exists public.sky_vpn_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  phone_e164 text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.sky_vpn_gateways (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  region text not null,
  country_code text not null default 'ZM',
  endpoint_host text,
  endpoint_port integer check (endpoint_port between 1 and 65535),
  public_key text,
  status text not null default 'not_configured'
    check (status in ('not_configured','testing','healthy','degraded','offline')),
  last_health_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.sky_vpn_entitlements (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  package_amount_zmw integer not null check (package_amount_zmw between 1 and 100),
  quota_bytes bigint not null check (quota_bytes > 0),
  used_bytes bigint not null default 0 check (used_bytes >= 0),
  starts_at timestamptz not null,
  expires_at timestamptz not null,
  status text not null default 'test_pending'
    check (status in ('test_pending','active','exhausted','expired','revoked')),
  created_at timestamptz not null default now(),
  check (expires_at > starts_at),
  check (used_bytes <= quota_bytes)
);
create index if not exists sky_vpn_entitlements_user_status_idx
  on public.sky_vpn_entitlements(user_id, status, expires_at desc);

create table if not exists public.sky_vpn_devices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  gateway_id uuid references public.sky_vpn_gateways(id),
  device_label text not null default 'Android device',
  wireguard_public_key text not null unique,
  peer_ip inet unique,
  status text not null default 'pending'
    check (status in ('pending','active','revoked')),
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);
create index if not exists sky_vpn_devices_user_idx on public.sky_vpn_devices(user_id);

create table if not exists public.sky_vpn_usage_events (
  id bigint generated always as identity primary key,
  entitlement_id uuid not null references public.sky_vpn_entitlements(id) on delete cascade,
  device_id uuid references public.sky_vpn_devices(id),
  rx_bytes bigint not null default 0 check (rx_bytes >= 0),
  tx_bytes bigint not null default 0 check (tx_bytes >= 0),
  observed_at timestamptz not null,
  source text not null default 'gateway',
  unique (device_id, observed_at)
);
create index if not exists sky_vpn_usage_entitlement_time_idx
  on public.sky_vpn_usage_events(entitlement_id, observed_at desc);

alter table public.sky_vpn_profiles enable row level security;
alter table public.sky_vpn_gateways enable row level security;
alter table public.sky_vpn_entitlements enable row level security;
alter table public.sky_vpn_devices enable row level security;
alter table public.sky_vpn_usage_events enable row level security;

drop policy if exists "Users read own SKY VPN profile" on public.sky_vpn_profiles;
create policy "Users read own SKY VPN profile"
  on public.sky_vpn_profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users update own SKY VPN profile" on public.sky_vpn_profiles;
create policy "Users update own SKY VPN profile"
  on public.sky_vpn_profiles for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users read own SKY VPN entitlements" on public.sky_vpn_entitlements;
create policy "Users read own SKY VPN entitlements"
  on public.sky_vpn_entitlements for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users read own SKY VPN devices" on public.sky_vpn_devices;
create policy "Users read own SKY VPN devices"
  on public.sky_vpn_devices for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "Users read own SKY VPN usage" on public.sky_vpn_usage_events;
create policy "Users read own SKY VPN usage"
  on public.sky_vpn_usage_events for select to authenticated
  using (exists (
    select 1 from public.sky_vpn_entitlements e
    where e.id = entitlement_id and e.user_id = (select auth.uid())
  ));

revoke all on public.sky_vpn_profiles, public.sky_vpn_gateways,
  public.sky_vpn_entitlements, public.sky_vpn_devices,
  public.sky_vpn_usage_events from anon;
grant select, update on public.sky_vpn_profiles to authenticated;
grant select on public.sky_vpn_entitlements, public.sky_vpn_devices,
  public.sky_vpn_usage_events to authenticated;

-- Intentionally no authenticated/anon INSERT or UPDATE policies for entitlements,
-- devices, gateways or usage. A trusted server must validate payment/test grants,
-- provision WireGuard peers and ingest gateway counters.
