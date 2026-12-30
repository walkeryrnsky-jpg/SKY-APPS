-- SKY VPN Stage 14: index gateway foreign-key lookups.
-- The gateway_id foreign key is used by command polling and device filtering.

create index if not exists sky_vpn_devices_gateway_id_idx
  on public.sky_vpn_devices(gateway_id);
